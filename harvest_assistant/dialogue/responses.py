"""Response generation: deterministic Markdown templates.

Owner: Member 2.

Design choice: replies that contain numbers come from templates, not from the
LLM, so a crew size or date can never be hallucinated or reworded wrongly.
The text renders in Streamlit (Markdown) and reads cleanly in the CLI.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from harvest_assistant.planner import tools
from harvest_assistant.planner.catalog import load_catalog
from harvest_assistant.planner.engine import PlanResult

MAX_TABLE_ROWS = 14


def crop_list() -> str:
    return ", ".join(load_catalog().crop_names())


QUESTIONS = {
    "crop": "Which crop are you harvesting? I have sample work rates for: {crops}.",
    "area": "How big is the field? For example '30 acres' or '12 hectares'.",
    "workforce": (
        "Do you have a **deadline** (e.g. 'within 6 days') or a **fixed number of workers** "
        "(e.g. '15 workers')? You can also say 'use my roster'."
    ),
    "workers_or_days": "Is {n:g} the number of **workers** or the number of **days**?",
    "confirm": "Shall I apply this change to your plan? (yes / no)",
}

HELP = (
    "I plan **harvest crews**: how many workers you need and how long the harvest will take, "
    "based on sample work rates.\n\n"
    "Tell me the **crop**, the **field area**, and either a **deadline** or the **workers you have**. "
    "For example: *'30 acres of wheat in 5 days'* or *'I have 12 workers for 20 hectares of paddy'*.\n\n"
    "Once a plan exists you can correct any value (*'actually 25 acres'*), report changes "
    "(*'rain on Thursday'*, *'we lose 4 workers from day 3'*), ask *'what if we use a machine?'*, "
    "or ask me to *explain* the calculation. Say *'start over'* to reset."
)


def question(slot: str, **kw) -> str:
    if slot == "crop":
        return QUESTIONS["crop"].format(crops=crop_list())
    if slot == "workers_or_days":
        return QUESTIONS["workers_or_days"].format(n=kw.get("n", 0))
    return QUESTIONS.get(slot, "Could you tell me more?")


def _fmt_date(d) -> str:
    return d.strftime("%a %d %b %Y") if d else "-"


def method_label(m: str) -> str:
    return "machine-assisted" if m == "machine" else "manual"


def render_plan(p: PlanResult, version: int, diff: Optional[List[str]] = None,
                assumptions: Optional[List[str]] = None, title_prefix: str = "Harvest plan") -> str:
    b = p.crew_breakdown
    lines = [
        f"**{title_prefix} v{version}: {p.crop_display}, {round(p.area_acres, 2):g} acres "
        f"({method_label(p.method)}, {p.hours_per_day:g} h/day)**",
        "",
    ]
    crew_word = "Crew needed" if p.mode == "deadline" else "Crew"
    if p.mode == "workforce" and p.notes and "roster" in " ".join(p.notes):
        crew_word = "Crew (roster, peak day)"
    lines.append(
        f"- **{crew_word}:** {p.crew} workers ({b['harvesters']} harvesters/pickers + {b['support']} "
        f"carriers/bundlers" + (f"; {b['leads_included']} of them " + ("acts as crew lead" if b["leads_included"] == 1 else "act as crew leads") if b["leads_included"] else "") + ")"
    )
    if p.finish_date:
        lines.append(
            f"- **Timeline:** start {_fmt_date(p.start_date)} -> finish **{_fmt_date(p.finish_date)}** "
            f"({p.calendar_days} calendar days, {p.workable_days_used} working days)"
        )
    else:
        lines.append(f"- **Timeline:** does not finish within the 60-day planning horizon")
    lines.append(f"- **Workload:** {p.worker_days:.1f} worker-days at {p.rate:g} acres per worker per 8-hour day")
    if p.deadline_end:
        if p.feasible:
            lines.append(f"- **Deadline:** {_fmt_date(p.deadline_end)}: on track")
        else:
            late = (p.finish_date - p.deadline_end).days if p.finish_date else None
            lines.append(
                f"- **Deadline:** {_fmt_date(p.deadline_end)}: **missed**"
                + (f" by {late} day(s)" if late else "")
            )
            if p.required_crew_for_deadline:
                lines.append(f"- **Workers needed on each working day to meet the deadline:** {p.required_crew_for_deadline}")
    if p.options:
        lines += ["", "**Options:**"] + [f"{i}. {o}" for i, o in enumerate(p.options, 1)]
    if diff:
        lines += ["", "**What changed:** " + "; ".join(diff)]
    notes = list(p.notes) + list(assumptions or [])
    if notes:
        lines += ["", "**Notes:**"] + [f"- {n}" for n in notes]
    lines += ["", schedule_table(p)]
    return "\n".join(lines)


def schedule_table(p: PlanResult) -> str:
    rows = p.schedule_rows()
    out = ["| Date | Status | Workers | Acres done | Acres left |", "|---|---|---|---|---|"]
    for r in rows[:MAX_TABLE_ROWS]:
        out.append(f"| {r['date']} | {r['status']} | {r['workers']} | {r['acres_done']:g} | {r['acres_left']:g} |")
    if len(rows) > MAX_TABLE_ROWS:
        out.append(f"| ... | {len(rows) - MAX_TABLE_ROWS} more day(s) | | | |")
    return "\n".join(out)


def plan_diff(old: Optional[Dict], new: Dict) -> List[str]:
    if not old:
        return []
    out = []
    labels = {
        "crew": ("crew", lambda v: f"{v}"),
        "finish_date": ("finish", lambda v: v or "not within horizon"),
        "area_acres": ("area", lambda v: f"{round(v, 2):g} acres"),
        "hours_per_day": ("hours/day", lambda v: f"{v:g}"),
        "method": ("method", method_label),
        "crop": ("crop", lambda v: v),
    }
    for key, (label, fmt) in labels.items():
        if old.get(key) != new.get(key):
            out.append(f"{label} {fmt(old.get(key))} -> {fmt(new.get(key))}")
    if old.get("feasible") != new.get("feasible") and new.get("mode") == "both":
        out.append("deadline now " + ("met" if new.get("feasible") else "missed"))
    return out


def render_what_if(p: PlanResult, current: Dict, label: str) -> str:
    diff = plan_diff(current, p.summary())
    lines = [f"**What-if (not applied yet): {label}**", ""]
    lines.append(f"- Crew: {current.get('crew')} -> **{p.crew}**")
    lines.append(f"- Finish: {current.get('finish_date') or '-'} -> **{p.finish_date.isoformat() if p.finish_date else 'not within horizon'}**")
    if p.deadline_end:
        lines.append(f"- Deadline {p.deadline_end:%a %d %b}: " + ("met" if p.feasible else "missed"))
    if p.options:
        lines += ["", "Options in that scenario:"] + [f"{i}. {o}" for i, o in enumerate(p.options, 1)]
    if not diff:
        lines.append("- No change to crew or finish date.")
    lines += ["", question("confirm")]
    return "\n".join(lines)


def regions_text() -> str:
    return ", ".join(r.title() for r in tools.list_regions())
