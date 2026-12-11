"""NLU router: rules, llm or hybrid (LLM first, rules fallback and gap-filling).

Owner: Member 1.

Hybrid policy (a cascade with fallback, as in Session 3):
  * Try the LLM. On any failure (no key, timeout, rate limit, invalid output)
    fall back to the rule parser and mark the source ``rules-fallback``.
  * When the LLM succeeds, fill in only the slots it left empty with
    high-precision rule matches (numbers with explicit units). The LLM never
    overrides a rule match and vice versa: LLM values win.
"""
from __future__ import annotations

import logging
from typing import Optional

from harvest_assistant import config
from harvest_assistant.nlu.llm import GroqNLU, LLMUnavailable
from harvest_assistant.nlu.rules import RuleBasedNLU
from harvest_assistant.nlu.schema import NLUContext, NLUResult

log = logging.getLogger(__name__)

_GAP_FILL = ("crop", "area_value", "area_unit", "method", "hours_per_day", "deadline_days",
             "deadline_date", "start_date", "workers_available", "use_roster", "region")


class HybridNLU:
    def __init__(self, mode: Optional[str] = None, llm: Optional[GroqNLU] = None):
        self.mode = (mode or config.NLU_MODE).lower()
        self.rules = RuleBasedNLU()
        self.llm = llm
        if self.mode in ("llm", "hybrid") and self.llm is None:
            try:
                self.llm = GroqNLU()
            except LLMUnavailable as e:
                log.warning("LLM unavailable (%s); using rules only.", e)
                self.llm = None

    @property
    def name(self) -> str:
        return self.mode if self.llm else "rules"

    def parse(self, text: str, ctx: NLUContext) -> NLUResult:
        rule_res = self.rules.parse(text, ctx)
        if self.mode == "rules" or self.llm is None:
            return rule_res
        try:
            llm_res = self.llm.parse(text, ctx)
        except LLMUnavailable as e:
            rule_res.source = "rules-fallback"
            rule_res.error = str(e)[:200]
            return rule_res
        if self.mode == "llm":
            return llm_res
        return self.merge(llm_res, rule_res)

    @staticmethod
    def merge(llm_res: NLUResult, rule_res: NLUResult) -> NLUResult:
        filled = []
        for k in _GAP_FILL:
            if getattr(llm_res.slots, k) in (None, False) and getattr(rule_res.slots, k) not in (None, False):
                setattr(llm_res.slots, k, getattr(rule_res.slots, k))
                filled.append(k)
        if not llm_res.slots.availability_changes and rule_res.slots.availability_changes:
            llm_res.slots.availability_changes = rule_res.slots.availability_changes
            filled.append("availability_changes")
        # rules are more reliable for safety-critical intents
        if rule_res.intent in ("reset",) or (rule_res.intent == "out_of_scope" and "injection" in text_hint(rule_res)):
            llm_res.intent = rule_res.intent
        if llm_res.intent in ("unclear", "out_of_scope") and rule_res.slots.filled():
            llm_res.intent = rule_res.intent
        if filled:
            llm_res.source = "hybrid"
            llm_res.debug["gap_filled_by_rules"] = filled
        return llm_res


def text_hint(res: NLUResult) -> str:
    return str(res.debug.get("cue", ""))


def build_nlu(mode: Optional[str] = None) -> HybridNLU:
    return HybridNLU(mode=mode)
