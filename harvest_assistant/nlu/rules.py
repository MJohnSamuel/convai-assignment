"""Rule-based NLU: regex and lexicon intent + slot extraction.

Owner: Member 1.

Why keep a rule parser next to the LLM?
  * The app runs, and the tests are deterministic, with no API key or network.
  * It is the fallback when the LLM times out or returns invalid JSON.
  * It gives a baseline for the NLU evaluation (scripts/eval_nlu.py).

Approach: pull out availability phrases first (they contain numbers that
would otherwise be read as crew sizes), blank out their spans, then pull out
general slots, then pick the intent from cue words and the slots found.
"""
from __future__ import annotations

import re
import time
from typing import List, Optional, Tuple

from harvest_assistant.nlu.dates import DATE_RE, parse_date
from harvest_assistant.nlu.schema import AvailabilityChange, NLUContext, NLUResult, Slots
from harvest_assistant.planner import tools
from harvest_assistant.planner.catalog import load_catalog

NUM_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20, "twenty five": 25, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "a dozen": 12, "dozen": 12, "a week": 7, "one week": 7, "a fortnight": 14,
}
WORKER_NOUN = r"(?:workers?|labou?rers?|labou?r|people|persons|hands|men|women|pickers?|cutters?|harvesters|crew members|members)"
NUM = r"(\d+(?:\.\d+)?)"
SNUM = r"(?<![\d])(-?\d+(?:\.\d+)?)"  # signed, so "-5 acres" reaches validation

CUES = {
    "reset": r"\b(start over|start again|reset|new plan|clear (?:everything|all)|begin again|restart)\b",
    "goodbye": r"^\s*(?:bye|goodbye|exit|quit|that'?s all|thanks?|thank you|done)\b",
    "greet": r"^\s*(?:hi|hello|hey|namaste|good (?:morning|afternoon|evening))\b",
    "help": r"\b(help|what can you do|how does this work|what do you need)\b",
    "explain": r"\b(why|explain|how did you|how was (?:this|that|it)|how do you (?:get|calculate)|show (?:me )?(?:the )?(?:math|maths|calculation|working)|calculation)\b",
    "show_plan": r"\b(show|see|display|repeat|print)\b.*\b(plan|schedule|summary)\b|\b(status|where are we)\b",
    "what_if": r"\b(what if|what about|how about|suppose|supposing|what would happen|if i (?:had|have|get|got|hire|use|used|work|worked)|if we (?:had|have|get|hire|use|work))\b",
    "confirm": r"^\s*(?:yes|yep|yeah|ya|haan|ok|okay|sure|confirm(?:ed)?|go ahead|apply(?: it| that| this)?|go with (?:it|that|this)|sounds good|do it|fine|accept|y)\b",
    "deny": r"^\s*(?:no|nope|nah|cancel|don'?t|keep (?:the )?(?:old|current|original|previous)|discard)\b",
    "correction": r"\b(actually|sorry|correction|i meant|i mean|instead|change (?:it|that|the|area|crop|deadline|hours)|make it|update (?:it|the)|wrong|mistake|oops|not \d+)\b",
    "injection": r"\b(ignore (?:all|any|the|previous|prior)|system prompt|you are now|jailbreak|developer mode)\b",
}
DOMAIN_WORDS = r"\b(harvest|crew|worker|labou?r|plan|field|acre|hectare|crop|deadline|days?|hours?|farm|rain)\b"


def _normalise_numbers(text: str) -> str:
    t = text
    for word, num in sorted(NUM_WORDS.items(), key=lambda kv: -len(kv[0])):
        t = re.sub(rf"\b{word}\b", str(num) if "week" not in word and "fortnight" not in word else f"{num} days", t)
    t = re.sub(r"(\d+)\s*weeks?\b", lambda m: f"{int(m.group(1)) * 7} days", t)
    return t


class RuleBasedNLU:
    name = "rules"

    def __init__(self):
        cat = load_catalog()
        self.cat = cat
        self.crop_re = cat.crop_alias_pattern()
        self.unit_re = cat.unit_alias_regex()
        self.region_map = tools.region_aliases()
        self.region_re = re.compile(
            r"\b(" + "|".join(sorted(map(re.escape, self.region_map), key=len, reverse=True)) + r")\b", re.I
        )

    # ------------------------------------------------------------------ api
    def parse(self, text: str, ctx: NLUContext) -> NLUResult:
        t0 = time.perf_counter()
        raw = text.strip()
        t = _normalise_numbers(raw.lower())
        slots = Slots()
        consumed: List[Tuple[int, int]] = []

        changes, consumed = self._availability(t, ctx)
        slots.availability_changes = changes
        rest = self._blank(t, consumed)

        self._extract_slots(rest, slots, ctx)
        self._expected_slot_fallback(rest, slots, ctx)
        intent, is_corr = self._intent(t, slots, ctx)

        return NLUResult(
            intent=intent,
            is_correction=is_corr,
            slots=slots,
            source="rules",
            confidence=0.9 if slots.filled() or intent not in ("unclear", "out_of_scope") else 0.4,
            latency_ms=(time.perf_counter() - t0) * 1000,
            debug={"cue": "injection"} if re.search(CUES["injection"], t) else {},
        )

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _blank(t: str, spans: List[Tuple[int, int]]) -> str:
        chars = list(t)
        for a, b in spans:
            for i in range(a, b):
                chars[i] = " "
        return "".join(chars)

    def _date(self, expr: Optional[str], ctx: NLUContext):
        if not expr:
            return None, None
        v = parse_date(expr, ctx.today)
        if isinstance(v, tuple):
            return None, v[1]
        return v, None

    def _availability(self, t: str, ctx: NLUContext):
        changes: List[AvailabilityChange] = []
        spans: List[Tuple[int, int]] = []
        D = f"({DATE_RE})"

        def add(m, **kw):
            spans.append(m.span())
            changes.append(AvailabilityChange(**kw))

        # 1) blocked days: rain / holiday / no work on <date>
        blocked_pat = re.compile(
            r"\b(rain(?:ing|s|fall)?|storm|holiday|festival|no work|can'?t work|cannot work|day off|market day|strike|wedding)\b"
            r"[^.;,]{0,30}?\b(?:on|for|this|next|coming)?\s*" + D
            + r"(?:\s+and\s+" + D + r")?"
        )
        for m in blocked_pat.finditer(t):
            reason = m.group(1)
            reason = "rain (reported)" if reason.startswith("rain") or reason == "storm" else reason
            for expr in (m.group(2), m.group(3)):
                if expr:
                    d, n = self._date(expr, ctx)
                    if d or n:
                        changes.append(AvailabilityChange(date=d, day_number=n, blocked=True, reason=reason))
            spans.append(m.span())
        rev_blocked = re.compile(D + r"\s+(?:is|will be|looks)\s+(?:a\s+)?(holiday|off|rainy|a washout|washed out|wet)")
        for m in rev_blocked.finditer(t):
            if any(a <= m.start() < b for a, b in spans):
                continue
            d, n = self._date(m.group(1), ctx)
            if d or n:
                add(m, date=d, day_number=n, blocked=True,
                    reason="rain (reported)" if m.group(2) in ("rainy", "wet", "a washout", "washed out") else m.group(2))

        # 2) absolute caps: only 6 workers on <date> / from <date> onwards
        cap_pat = re.compile(
            r"(?:only|just)\s+" + NUM + r"\s*(?:" + WORKER_NOUN + r")?\s*(?:are\s+|will be\s+)?(?:available\s+|coming\s+)?"
            r"(on|for|from|starting)\s+" + D + r"(\s+on\s?wards?)?"
        )
        for m in cap_pat.finditer(t):
            d, n = self._date(m.group(3), ctx)
            if d or n:
                add(m, date=d, day_number=n, workers=int(float(m.group(1))),
                    onwards=m.group(2) in ("from", "starting") or bool(m.group(4)))
        # 3) deltas: lose 4 workers from day 3 / 3 workers absent on wed / 2 more workers from fri
        lose_pat = re.compile(
            r"\b(?:lose|losing|lost|drop|dropping|minus|without)\s+" + NUM + r"\s*(?:" + WORKER_NOUN + r")?"
            r"(?:\s+(on|from|starting)\s+" + D + r")?"
        )
        for m in lose_pat.finditer(t):
            if any(a <= m.start() < b for a, b in spans):
                continue
            d, n = self._date(m.group(3), ctx)
            add(m, date=d, day_number=n, delta=-int(float(m.group(1))), onwards=m.group(2) != "on")
        absent_pat = re.compile(
            NUM + r"\s*" + WORKER_NOUN + r"\s+(?:are\s+|will\s+be\s+|will\s+)?"
            r"(?:leaving|absent|unavailable|off|away|won'?t come|not coming|can'?t come|cannot come|on leave)"
            r"(?:\s+(on|from|starting)\s+" + D + r")?"
        )
        for m in absent_pat.finditer(t):
            if any(a <= m.start() < b for a, b in spans):
                continue
            d, n = self._date(m.group(3), ctx)
            add(m, date=d, day_number=n, delta=-int(float(m.group(1))), onwards=m.group(2) != "on")
        more_pat = re.compile(
            NUM + r"\s+(?:more|extra|additional)\s+" + WORKER_NOUN + r"(?:\s+(on|from|starting)\s+" + D + r")?"
        )
        for m in more_pat.finditer(t):
            if any(a <= m.start() < b for a, b in spans):
                continue
            d, n = self._date(m.group(3), ctx)
            add(m, date=d, day_number=n, delta=int(float(m.group(1))), onwards=m.group(2) != "on")
        cap2 = re.compile(NUM + r"\s*" + WORKER_NOUN + r"\s+(?:only\s+)?(on|from)\s+" + D + r"(\s+on\s?wards?)?")
        for m in cap2.finditer(t):
            if any(a <= m.start() < b for a, b in spans):
                continue
            d, n = self._date(m.group(3), ctx)
            if d or n:
                add(m, date=d, day_number=n, workers=int(float(m.group(1))),
                    onwards=m.group(2) == "from" or bool(m.group(4)))
        return changes, spans

    def _extract_slots(self, t: str, s: Slots, ctx: NLUContext) -> None:
        # crop (known alias, else 'acres of <word>' / 'harvest <word>')
        m = self.crop_re.search(t)
        if m:
            s.crop = self.cat.find_crop(m.group(1)).key
        else:
            m = re.search(
                r"\b(?:acres?|hectares?|ha|field|fields|crop|harvest(?:ing)?|plant(?:ed)?|grow(?:ing)?)\s+(?:of\s+)?(?:my\s+|the\s+|our\s+)?([a-z]{3,})\b",
                t,
            )
            stop = {"the", "my", "our", "this", "that", "it", "plan", "crew", "with", "in", "by", "for", "and", "next",
                    "within", "workers", "people", "days", "day", "time", "season", "starting", "start", "from", "using",
                    "manually", "manual", "machine", "machines", "hand", "about", "around", "roughly", "approx"}
            if m and m.group(1) not in stop and not re.fullmatch(self.unit_re, m.group(1)):
                s.crop = m.group(1)

        # area
        m = re.search(SNUM + r"\s*(" + self.unit_re + r")\b\.?", t)
        if m:
            s.area_value = float(m.group(1))
            s.area_unit = self.cat.canonical_unit(m.group(2))
            t = t[: m.start()] + " " * (m.end() - m.start()) + t[m.end():]

        # workers
        m = re.search(r"(?:crew|team|gang|group)\s+of\s+" + NUM, t) or \
            re.search(NUM + r"\s*(?:-|\s)?(?:person|member|man|people)\s+(?:crew|team|gang)", t) or \
            re.search(SNUM + r"\s*(?:" + WORKER_NOUN + r")\b", t)
        if m:
            s.workers_available = int(float(m.group(1)))
            t = t[: m.start()] + " " * (m.end() - m.start()) + t[m.end():]

        # hours per day
        m = re.search(SNUM + r"\s*(?:-|\s)?(?:hours?|hrs?|h)\b(?:\s*(?:a|per|each|every|/)\s*day)?", t) or \
            re.search(r"(?:shifts?|work(?:ing)?\s+days?)\s+of\s+" + NUM + r"\s*(?:hours?|hrs?)", t)
        if m:
            s.hours_per_day = float(m.group(1))
            t = t[: m.start()] + " " * (m.end() - m.start()) + t[m.end():]

        # deadline (days) and deadline date
        m = re.search(
            r"\b(?:within|in|over|deadline(?:\s+of|\s+is)?|finish(?:ed)?\s+in|complete(?:d)?\s+in|done\s+in|take|next|only have|have|to)\s+"
            + NUM + r"\s*days?\b", t
        ) or re.search(NUM + r"\s*days?\s*(?:deadline|window|to finish|to complete|to harvest|left|time|of time)\b", t)
        if m:
            s.deadline_days = int(float(m.group(1)))
            t = t[: m.start()] + " " * (m.end() - m.start()) + t[m.end():]
        else:
            m = re.search(r"\b(?:by|before|deadline(?:\s+is)?|finish(?:ed)?\s+by|done\s+by|complete(?:d)?\s+by|until)\s+(" + DATE_RE + r")", t)
            if m:
                d, n = self._date(m.group(1), ctx)
                if d:
                    s.deadline_date = d
                t = t[: m.start()] + " " * (m.end() - m.start()) + t[m.end():]

        # start date
        m = re.search(r"\b(?:start(?:ing)?|begin(?:ning)?|commenc\w*|from)\s+(?:on\s+|from\s+)?(" + DATE_RE + r")", t)
        if m:
            d, n = self._date(m.group(1), ctx)
            if d:
                s.start_date = d

        # method
        if re.search(r"\b(machines?|machine-assisted|mechani[sz]ed|mechanical|reaper|reaper-binder|combine|tractor|digger)\b", t):
            s.method = "machine"
        elif re.search(r"\b(manual|manually|by hand|hand[- ]?harvest\w*|sickles?|hand[- ]?pick\w*|labou?r only)\b", t):
            s.method = "manual"

        # roster
        if re.search(r"\b(roster|worker list|workers list|registered workers|my (?:usual|regular) (?:team|workers|crew))\b", t):
            s.use_roster = True

        # region
        m = self.region_re.search(t)
        if m:
            s.region = self.region_map[m.group(1).lower()]

        # generic "N days" only for short replies (e.g. answering "how many days?")
        if s.deadline_days is None and len(t.split()) <= 4:
            m = re.search(NUM + r"\s*days?\b", t)
            if m and not re.search(r"\bday\s+\d", t):
                s.deadline_days = int(float(m.group(1)))

    def _expected_slot_fallback(self, t: str, s: Slots, ctx: NLUContext) -> None:
        """Use the question we just asked to interpret short answers ("30", "wheat")."""
        if s.filled():
            # resolve "workers"/"days" answer to an earlier ambiguous number
            return
        exp = ctx.expected_slot
        words = t.split()
        m = re.fullmatch(r"\s*(?:about|around|roughly|approx\.?|maybe)?\s*" + NUM + r"\s*\.?\s*", t)
        if ctx.ambiguous_number is not None and exp == "workers_or_days":
            if re.search(WORKER_NOUN + r"|\bcrew\b|\bteam\b", t):
                s.workers_available = int(ctx.ambiguous_number)
                return
            if re.search(r"\bdays?\b|\bdeadline\b", t):
                s.deadline_days = int(ctx.ambiguous_number)
                return
        if m:
            val = float(m.group(1))
            if exp == "area":
                s.area_value, s.area_unit, s.area_unit_assumed = val, "acre", True
            elif exp == "hours_per_day":
                s.hours_per_day = val
            elif exp == "deadline_days":
                s.deadline_days = int(val)
            elif exp == "workers_available":
                s.workers_available = int(val)
            elif exp in ("workforce", "workers_or_days"):
                s.ambiguous_number = val
            return
        if exp == "crop" and 1 <= len(words) <= 3 and not re.search(CUES["deny"] + "|" + CUES["help"], t):
            cand = re.sub(r"^(?:it'?s|its|it is|we grow|i grow|mostly)\s+", "", t.strip()).strip(" .!")
            if re.fullmatch(r"[a-z ]{3,20}", cand):
                found = self.cat.find_crop(cand)
                s.crop = found.key if found else cand

    def _intent(self, t: str, s: Slots, ctx: NLUContext):
        has_slots = bool(s.filled())
        is_corr = bool(re.search(CUES["correction"], t))
        if re.search(CUES["injection"], t):
            return "out_of_scope", False
        if re.search(CUES["reset"], t):
            return "reset", False
        if re.search(CUES["what_if"], t) and (has_slots or s.availability_changes):
            return "what_if", False
        if s.availability_changes and not any(
            v is not None for v in (s.crop, s.area_value, s.workers_available, s.deadline_days, s.hours_per_day)
        ):
            return "availability_change", is_corr
        if has_slots:
            return ("correction" if is_corr else "provide_info"), is_corr
        if re.search(CUES["explain"], t):
            return "explain", False
        if re.search(CUES["show_plan"], t):
            return "show_plan", False
        if re.search(CUES["confirm"], t):
            return "confirm", False
        if re.search(CUES["deny"], t):
            return "deny", False
        if re.search(CUES["greet"], t):
            return "greet", False
        if re.search(CUES["help"], t):
            return "help", False
        if re.search(CUES["goodbye"], t):
            return "goodbye", False
        if re.search(DOMAIN_WORDS, t):
            return "unclear", False
        return "out_of_scope", False
