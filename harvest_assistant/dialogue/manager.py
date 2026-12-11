"""Dialogue manager: the per-turn state loop and policy.

Owner: Member 2.

Per-turn loop (Session 3, slide 13): receive -> load state -> brief the NLU
(context) -> interpret -> validate and update the task state -> act (call the
planner tool) -> respond -> save. The SessionStore (Member 4) handles load and
save; this module is pure logic and easy to unit-test.

Policy highlights
  * Slot filling: asks one question at a time, in the order crop -> area -> workforce.
  * Context carry-over: short answers ("30", "wheat") are read against the
    slot we last asked about (``expected_slot``).
  * Corrections: a new value for a filled slot is applied, acknowledged
    ("area 20 -> 30 acres") and the plan is recalculated as a new version.
  * Availability changes: rain/holiday days and per-day worker changes turn
    into calendar overrides, and the plan is re-simulated.
  * What-if: a hypothetical runs on a copy of the state and is only applied
    after the user confirms.
  * Validation: every value is range-checked before it reaches the planner;
    errors are explained and the user is asked again.
"""
from __future__ import annotations

import copy
import datetime as dt
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from harvest_assistant import config
from harvest_assistant.dialogue import responses as R
from harvest_assistant.dialogue.state import PLAN_FIELDS, DialogueState
from harvest_assistant.nlu.schema import NLUContext, NLUResult, Slots
from harvest_assistant.planner import tools
from harvest_assistant.planner.catalog import AmbiguousUnitError, CatalogError, load_catalog
from harvest_assistant.planner.engine import PlanInputs, PlanResult, PlanningError, compute_plan, explain

log = logging.getLogger(__name__)


@dataclass
class TurnOutput:
    reply: str
    plan: Optional[PlanResult] = None
    nlu: Optional[NLUResult] = None
    events: List[str] = field(default_factory=list)


@dataclass
class UpdateReport:
    changes: List[str] = field(default_factory=list)   # human-readable acknowledgements
    errors: List[str] = field(default_factory=list)    # validation problems
    ask: Optional[Tuple[str, str]] = None              # (question text, expected_slot)
    notes: List[str] = field(default_factory=list)
    touched: bool = False                              # any plan field changed


class DialogueManager:
    def __init__(self, nlu):
        self.nlu = nlu
        self.cat = load_catalog()

    # ================================================================ entry
    def handle(self, state: DialogueState, text: str) -> TurnOutput:
        text = (text or "").strip()
        state.turn_count += 1
        if not text:
            return TurnOutput("I didn't receive any text. " + self._next_prompt(state), events=["empty_input"])
        if len(text) > config.MAX_INPUT_CHARS:
            return TurnOutput(
                f"That message is too long ({len(text)} characters). Please keep it under "
                f"{config.MAX_INPUT_CHARS} characters.",
                events=["input_too_long"],
            )
        ctx = self._context(state)
        nlu = self.nlu.parse(text, ctx)
        state.add_turn("user", text)
        out = self._dispatch(state, nlu)
        out.nlu = nlu
        state.add_turn("assistant", out.reply)
        return out

    # ============================================================ context
    def _context(self, state: DialogueState) -> NLUContext:
        last_bot = next((h["content"] for h in reversed(state.history) if h["role"] == "assistant"), None)
        return NLUContext(
            today=config.today(),
            start_date=state.start(),
            expected_slot=state.expected_slot,
            last_bot_message=last_bot,
            has_plan=state.last_plan is not None,
            pending_what_if=state.pending_what_if is not None,
            ambiguous_number=state.ambiguous_number,
            state_summary=state.summary(),
            history=state.history[-4:],
        )

    # =========================================================== dispatch
    def _dispatch(self, state: DialogueState, nlu: NLUResult) -> TurnOutput:
        intent = nlu.intent
        slots = nlu.slots
        has_slot_info = bool(slots.filled())

        if intent == "reset":
            sid = state.session_id
            state.__dict__.update(DialogueState(session_id=sid).__dict__)
            return TurnOutput("Starting a new plan. " + R.question("crop"), events=["reset"])

        if intent == "goodbye":
            state.status = "closed"
            if state.last_plan:
                lp = state.last_plan
                return TurnOutput(
                    f"Good luck with the harvest! Final plan v{state.plan_version}: {lp['crew']} workers, "
                    f"finishing {lp['finish_date']}. You can come back to this session at any time.",
                    events=["goodbye"],
                )
            return TurnOutput("Goodbye! Come back when you're ready to plan a harvest.", events=["goodbye"])

        if intent in ("greet", "help") and not has_slot_info:
            prefix = "Hello! " if intent == "greet" else ""
            follow = "" if state.last_plan else "\n\n" + self._next_prompt(state)
            return TurnOutput(prefix + R.HELP + follow, events=[intent])

        if intent == "out_of_scope" and not has_slot_info:
            return TurnOutput(
                "Sorry, I can only help with harvest crew planning: crew size, harvest duration, and "
                "replanning when area or availability changes. " + self._next_prompt(state),
                events=["out_of_scope"],
            )

        if intent == "explain" and not has_slot_info:
            return self._explain(state)

        if intent == "show_plan" and not has_slot_info:
            if state.last_plan:
                plan = self._compute(state)
                if isinstance(plan, PlanResult):
                    return TurnOutput(R.render_plan(plan, state.plan_version), plan=plan, events=["show_plan"])
            return TurnOutput("There's no plan yet. " + self._next_prompt(state), events=["show_plan_empty"])

        if intent == "confirm" and not has_slot_info:
            return self._confirm(state)

        if intent == "deny" and not has_slot_info:
            if state.pending_what_if:
                state.pending_what_if = None
                state.expected_slot = None
                return TurnOutput(f"OK, keeping plan v{state.plan_version} unchanged.", events=["what_if_discarded"])
            return TurnOutput("OK. " + self._next_prompt(state), events=["deny"])

        if intent == "what_if" and state.last_plan and (has_slot_info or slots.availability_changes):
            return self._what_if(state, nlu)

        if has_slot_info or slots.availability_changes:
            if state.pending_what_if:  # user moved on with new info instead of yes/no
                state.pending_what_if = None
            return self._update_and_plan(state, nlu)

        # unclear / anything else
        return TurnOutput("Sorry, I didn't understand that. " + self._next_prompt(state), events=["unclear"])

    # ======================================================= main flow
    def _update_and_plan(self, state: DialogueState, nlu: NLUResult, trigger: str = "") -> TurnOutput:
        rep = self.apply_updates(state, nlu.slots, nlu.is_correction)
        parts: List[str] = []
        if rep.changes:
            parts.append(" ".join(rep.changes))
        if rep.errors:
            parts.append(" ".join(rep.errors))
        if rep.ask:
            q, slot = rep.ask
            state.expected_slot = slot
            parts.append(q)
            return TurnOutput("\n\n".join(parts), events=["clarify:" + slot])

        missing = state.missing_slots()
        if missing:
            state.expected_slot = missing[0]
            parts.append(R.question(missing[0]))
            return TurnOutput("\n\n".join(parts), events=["ask:" + missing[0]])

        if rep.errors and not rep.touched and state.last_plan:
            state.expected_slot = None
            return TurnOutput("\n\n".join(parts) + f"\n\nYour plan v{state.plan_version} is unchanged.",
                              events=["validation_error"])

        if not rep.touched and state.last_plan:
            plan = self._compute(state)
            if isinstance(plan, PlanResult):
                return TurnOutput("\n\n".join(parts + [R.render_plan(plan, state.plan_version)]), plan=plan,
                                  events=["no_change"])

        result = self._replan(state, assumptions=rep.notes, trigger=nlu.intent)
        if isinstance(result, str):
            return TurnOutput("\n\n".join(parts + [result]), events=["plan_error"])
        plan, text = result
        return TurnOutput("\n\n".join(parts + [text]), plan=plan,
                          events=["plan_v%d" % state.plan_version])

    # =================================================== slot updates
    def apply_updates(self, state: DialogueState, s: Slots, is_correction: bool = False) -> UpdateReport:
        rep = UpdateReport()
        today = config.today()

        def changed(label: str, old, new, fmt=lambda v: f"{v}"):
            rep.touched = True
            if old is not None and old != new:
                rep.changes.append(f"Updated {label}: {fmt(old)} -> {fmt(new)}.")
            elif old is None:
                rep.changes.append(f"Noted {label}: {fmt(new)}.")

        # --- disambiguation of a bare number --------------------------------
        if s.ambiguous_number is not None:
            state.ambiguous_number = s.ambiguous_number
            rep.ask = (R.question("workers_or_days", n=s.ambiguous_number), "workers_or_days")
            return rep
        if state.expected_slot == "workers_or_days" and (s.workers_available or s.deadline_days):
            state.ambiguous_number = None

        # --- crop ------------------------------------------------------------
        if s.crop:
            crop = self.cat.find_crop(s.crop)
            if crop is None:
                rep.errors.append(
                    f"I don't have work rates for '{s.crop}'. Supported crops: {R.crop_list()}."
                )
                rep.ask = ("Which of these crops is it?", "crop")
            elif crop.key != state.crop:
                old = self.cat.get_crop(state.crop).display if state.crop else None
                state.crop = crop.key
                changed("crop", old, crop.display)
                if state.method == "machine" and not crop.supports("machine"):
                    state.method = "manual"
                    rep.notes.append(f"{crop.display} has no machine-assisted rate, so the plan uses manual harvesting.")
                if state.hours_per_day > crop.max_hours_per_day:
                    state.hours_per_day = crop.max_hours_per_day
                    rep.notes.append(f"Working hours capped at {crop.max_hours_per_day:g} h/day for {crop.display}.")

        # --- area ------------------------------------------------------------
        if s.area_value is not None:
            unit = s.area_unit or "acre"
            try:
                if s.area_value <= 0:
                    raise ValueError("The field area must be a positive number.")
                acres = round(self.cat.to_acres(s.area_value, unit), 2)
                if acres > 5000:
                    raise ValueError("That is more than 5,000 acres. Please check the area.")
                unit_name = self.cat.canonical_unit(unit) or unit
                text = f"{s.area_value:g} {unit_name}{'s' if s.area_value != 1 else ''}"
                if unit_name != "acre":
                    text += f" ({acres:g} acres)"
                if acres != state.area_acres:
                    old = state.area_text
                    state.area_acres, state.area_text = acres, text
                    changed("area", old, text + (" (unit assumed: acres)" if s.area_unit_assumed else ""))
            except AmbiguousUnitError as e:
                rep.ask = (
                    f"A {e.unit} varies by state ({e.hint}). "
                    f"How many **acres** is your {s.area_value:g} {e.unit} field in total?",
                    "area",
                )
            except (ValueError, CatalogError) as e:
                rep.errors.append(str(e))
                if not rep.ask:
                    rep.ask = (R.question("area"), "area")

        # --- method ----------------------------------------------------------
        if s.method and s.method != state.method:
            crop = self.cat.find_crop(state.crop) if state.crop else None
            if s.method == "machine" and crop and not crop.supports("machine"):
                rep.errors.append(f"{crop.display} has no machine-assisted work rate in the sample data, so I'll keep manual harvesting.")
            else:
                old = R.method_label(state.method) if (state.method_set or state.last_plan) else None
                state.method, state.method_set = s.method, True
                changed("method", old, R.method_label(s.method))
        elif s.method:
            state.method_set = True

        # --- hours -----------------------------------------------------------
        if s.hours_per_day is not None:
            crop = self.cat.find_crop(state.crop) if state.crop else None
            max_h = crop.max_hours_per_day if crop else 12
            if not (1 <= s.hours_per_day <= max_h):
                rep.errors.append(
                    f"Working hours must be between 1 and {max_h:g} per day"
                    + (f" for {crop.display}" if crop else "") + f" (you said {s.hours_per_day:g})."
                )
            elif s.hours_per_day != state.hours_per_day or not state.hours_set:
                old = state.hours_per_day if (state.hours_set or state.last_plan) else None
                state.hours_per_day, state.hours_set = s.hours_per_day, True
                changed("working hours", old, s.hours_per_day, lambda v: f"{v:g} h/day")

        # --- start date ------------------------------------------------------
        if s.start_date:
            if s.start_date < today:
                rep.errors.append(f"The start date {s.start_date:%d %b %Y} is in the past.")
            elif s.start_date > today + dt.timedelta(days=60):
                rep.errors.append("Please choose a start date within the next 60 days.")
            elif s.start_date.isoformat() != state.start_date:
                old = state.start_date if state.start_set else None
                state.start_date, state.start_set = s.start_date.isoformat(), True
                changed("start date", old, s.start_date.isoformat())

        # --- deadline ----------------------------------------------------------
        deadline = s.deadline_days
        if s.deadline_date and deadline is None:
            start = state.start() or today + dt.timedelta(days=1)
            deadline = (s.deadline_date - start).days + 1
            if deadline < 1:
                rep.errors.append(f"The deadline {s.deadline_date:%d %b} is before the harvest start ({start:%d %b}).")
                deadline = None
        if deadline is not None:
            if not (1 <= deadline <= config.MAX_PLAN_DAYS):
                rep.errors.append(f"The deadline must be between 1 and {config.MAX_PLAN_DAYS} days (you said {deadline}).")
            elif deadline != state.deadline_days:
                old = state.deadline_days
                state.deadline_days = deadline
                changed("deadline", old, deadline, lambda v: f"{v} days")

        # --- workforce -------------------------------------------------------
        if s.workers_available is not None:
            if not (1 <= s.workers_available <= 500):
                rep.errors.append(f"The number of workers must be between 1 and 500 (you said {s.workers_available}).")
            elif s.workers_available != state.workers_available or state.use_roster:
                old = state.workers_available
                state.workers_available, state.use_roster = s.workers_available, False
                changed("available workers", old, s.workers_available)
        if s.use_roster and not state.use_roster:
            state.use_roster, state.workers_available = True, None
            rep.touched = True
            rep.changes.append(f"Using your worker roster ({tools.roster_size()} people, availability by weekday).")

        # --- region ----------------------------------------------------------
        if s.region:
            reg = tools.find_region(s.region)
            if reg is None:
                rep.notes.append(f"No forecast is available for '{s.region}' (known: {R.regions_text()}); weather is not considered.")
            elif reg != state.region:
                old = state.region
                state.region = reg
                changed("region", old.title() if old else None, f"{reg.title()} (mock forecast applied)")

        # --- availability changes -------------------------------------------
        if s.availability_changes:
            self._apply_availability(state, s, rep)

        if state.expected_slot and not rep.ask:
            state.expected_slot = None
        return rep

    def _apply_availability(self, state: DialogueState, s: Slots, rep: UpdateReport) -> None:
        today = config.today()
        if not state.start_date:
            state.start_date = (today + dt.timedelta(days=1)).isoformat()
        start = state.start()
        horizon_end = start + dt.timedelta(days=config.MAX_PLAN_DAYS - 1)

        # changes to worker numbers need a baseline crew
        needs_base = any(ch.delta is not None or ch.workers is not None for ch in s.availability_changes if not ch.blocked)
        if needs_base and state.workers_available is None and not state.use_roster and state.last_plan:
            state.workers_available = int(state.last_plan["crew"])
            rep.notes.append(f"Using your planned crew of {state.workers_available} as the baseline for availability changes.")

        for ch in s.availability_changes:
            day = ch.date or (start + dt.timedelta(days=ch.day_number - 1) if ch.day_number else None)
            if ch.day_number is not None and ch.day_number < 1:
                rep.errors.append("Day numbers start at 1.")
                continue
            if day is not None and day < start:
                rep.errors.append(f"{day:%a %d %b} is before the harvest start ({start:%a %d %b}); I ignored that change.")
                continue
            if ch.blocked:
                if day is None:
                    rep.errors.append("Which day is affected? Please give a date or a day number.")
                    continue
                state.blocked_dates[day.isoformat()] = ch.reason or "blocked"
                rep.touched = True
                rep.changes.append(f"Marked {day:%a %d %b} as a non-working day ({ch.reason or 'blocked'}).")
                continue
            # worker number changes
            if ch.delta is not None and day is None:
                # no date: change the base crew size
                if state.workers_available is None:
                    rep.errors.append("I need your current number of workers before I can add or remove workers.")
                    rep.ask = ("How many workers do you have now?", "workers_available")
                    continue
                new = state.workers_available + ch.delta
                if new < 1:
                    rep.errors.append("That would leave no workers.")
                    continue
                old = state.workers_available
                state.workers_available = new
                rep.touched = True
                rep.changes.append(f"Updated available workers: {old} -> {new}.")
                continue
            first = day or start
            days = [first + dt.timedelta(days=i) for i in range(((horizon_end - first).days + 1) if ch.onwards else 1)]
            for d in days:
                iso = d.isoformat()
                if ch.workers is not None:
                    val = ch.workers
                else:
                    base = state.worker_overrides.get(iso)
                    if base is None:
                        base = state.workers_available
                    if base is None and state.use_roster:
                        base = tools.roster_availability(d, 1)[d]
                    if base is None:
                        rep.errors.append("I need your current number of workers before I can apply that change.")
                        rep.ask = ("How many workers do you have now?", "workers_available")
                        break
                    val = base + ch.delta
                if val < 0 or val > 500:
                    rep.errors.append("Worker numbers per day must be between 0 and 500.")
                    break
                state.worker_overrides[iso] = int(val)
            else:
                rep.touched = True
                span = f"from {first:%a %d %b} onwards" if ch.onwards else f"on {first:%a %d %b}"
                what = f"{ch.workers} workers" if ch.workers is not None else f"{ch.delta:+d} workers"
                rep.changes.append(f"Availability updated: {what} {span}.")

    # ========================================================= planning
    def _inputs(self, state: DialogueState, assumptions: Optional[List[str]] = None) -> PlanInputs:
        if not state.start_date:
            state.start_date = (config.today() + dt.timedelta(days=1)).isoformat()
            if assumptions is not None:
                assumptions.append(f"Start date assumed to be tomorrow ({state.start():%a %d %b}). Say 'start on <date>' to change it.")
        if assumptions is not None and not state.method_set:
            assumptions.append("Assumed manual harvesting. Ask 'what if we use a machine?' to compare.")
        if assumptions is not None and not state.hours_set:
            assumptions.append(f"Assumed {state.hours_per_day:g} working hours per day.")
        return PlanInputs(
            crop=state.crop,
            area_acres=state.area_acres,
            start_date=state.start(),
            method=state.method,
            hours_per_day=state.hours_per_day,
            deadline_days=state.deadline_days,
            workers_available=state.workers_available,
            use_roster=state.use_roster,
            region=state.region,
            worker_caps={dt.date.fromisoformat(k): v for k, v in state.worker_overrides.items()},
            blocked_dates={dt.date.fromisoformat(k): v for k, v in state.blocked_dates.items()},
        )

    def _compute(self, state: DialogueState, assumptions: Optional[List[str]] = None):
        try:
            return compute_plan(self._inputs(state, assumptions))
        except (PlanningError, CatalogError) as e:
            return f"I couldn't build a plan: {e}"

    def _replan(self, state: DialogueState, assumptions: List[str], trigger: str):
        first_plan = state.last_plan is None
        notes = list(assumptions)
        plan = self._compute(state, notes if first_plan else None)
        if isinstance(plan, str):
            return plan
        summary = plan.summary()
        diff = R.plan_diff(state.last_plan, summary)
        state.plan_version += 1
        state.revisions.append({
            "version": state.plan_version,
            "trigger": trigger,
            "crew": plan.crew,
            "finish": summary["finish_date"],
            "changes": diff,
        })
        state.last_plan = summary
        state.status = "planned"
        state.expected_slot = None
        text = R.render_plan(plan, state.plan_version, diff=diff, assumptions=notes)
        text += "\n\nYou can correct any value, report rain or worker changes, ask *what if...*, or say *explain*."
        return plan, text

    # ==================================================== other intents
    def _explain(self, state: DialogueState) -> TurnOutput:
        if not state.last_plan:
            return TurnOutput("There's no plan to explain yet. " + self._next_prompt(state), events=["explain_empty"])
        plan = self._compute(state)
        if isinstance(plan, str):
            return TurnOutput(plan, events=["plan_error"])
        lines = [f"**How plan v{state.plan_version} was calculated:**", ""] + [f"{i}. {l}" for i, l in enumerate(explain(plan), 1)]
        return TurnOutput("\n".join(lines), plan=plan, events=["explain"])

    def _confirm(self, state: DialogueState) -> TurnOutput:
        if state.pending_what_if:
            pending = state.pending_what_if
            for k, v in pending["fields"].items():
                setattr(state, k, copy.deepcopy(v))
            state.method_set = state.method_set or "method" in pending.get("changed", [])
            state.hours_set = state.hours_set or "hours_per_day" in pending.get("changed", [])
            state.pending_what_if = None
            result = self._replan(state, assumptions=[], trigger="what_if_applied")
            if isinstance(result, str):
                return TurnOutput(result, events=["plan_error"])
            plan, text = result
            return TurnOutput(f"Applied: {pending['label']}.\n\n" + text, plan=plan,
                              events=["what_if_applied", "plan_v%d" % state.plan_version])
        if state.last_plan:
            state.status = "confirmed"
            lp = state.last_plan
            return TurnOutput(
                f"Plan v{state.plan_version} confirmed: **{lp['crew']} workers**, finishing **{lp['finish_date']}**. "
                "I'll keep it here; tell me if anything changes (area, workers, weather).",
                events=["confirmed"],
            )
        return TurnOutput("Great. " + self._next_prompt(state), events=["confirm_no_context"])

    def _what_if(self, state: DialogueState, nlu: NLUResult) -> TurnOutput:
        trial = DialogueState.from_dict(copy.deepcopy(state.to_dict()))
        rep = self.apply_updates(trial, nlu.slots, False)
        if rep.ask or (rep.errors and not rep.touched):
            msg = " ".join(rep.errors) or rep.ask[0]
            return TurnOutput("I can't evaluate that scenario: " + msg, events=["what_if_invalid"])
        plan = self._compute(trial)
        if isinstance(plan, str):
            return TurnOutput(plan, events=["what_if_error"])
        changed_fields = [k for k in PLAN_FIELDS if getattr(trial, k) != getattr(state, k)]
        label = "; ".join(c.replace("Updated ", "").replace("Noted ", "").rstrip(".") for c in rep.changes) or "scenario"
        state.pending_what_if = {
            "fields": {k: copy.deepcopy(getattr(trial, k)) for k in changed_fields},
            "changed": changed_fields,
            "label": label,
        }
        state.expected_slot = "confirm"
        text = R.render_what_if(plan, state.last_plan, label)
        if rep.errors:
            text = " ".join(rep.errors) + "\n\n" + text
        return TurnOutput(text, plan=plan, events=["what_if"])

    def _next_prompt(self, state: DialogueState) -> str:
        if state.pending_what_if:
            return R.question("confirm")
        missing = state.missing_slots()
        if missing:
            state.expected_slot = missing[0]
            return R.question(missing[0])
        return "You can change the area, workers, deadline or hours, report rain or worker changes, or ask *explain*."
