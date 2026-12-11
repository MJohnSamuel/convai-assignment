"""Small, dependency-free date-expression parser for farm conversations.

Owner: Member 1. Handles: today / tomorrow / day after tomorrow, weekday
names, '10 Dec', 'Dec 10', '10/12' (dd/mm, Indian convention), ISO dates,
and harvest-relative 'day 3'.
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Optional, Tuple, Union

MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}
WEEKDAYS = {
    "monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "tues": 1, "wednesday": 2, "wed": 2,
    "thursday": 3, "thu": 3, "thur": 3, "thurs": 3, "friday": 4, "fri": 4,
    "saturday": 5, "sat": 5, "sunday": 6, "sun": 6,
}
_MON = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*"
_WD = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|mon|tues|tue|wed|thurs|thur|thu|fri|sat|sun)"

# One regex that matches any supported date expression (used inside bigger patterns).
DATE_RE = (
    r"(?:\d{4}-\d{2}-\d{2}"
    r"|\d{1,2}(?:st|nd|rd|th)?\s+" + _MON + r"(?:\s+\d{4})?"
    r"|" + _MON + r"\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?"
    r"|\d{1,2}/\d{1,2}(?:/\d{2,4})?"
    r"|day after tomorrow|tomorrow|today"
    r"|(?:next\s+|this\s+|coming\s+)?" + _WD + r"\b"
    r"|day\s+\d{1,2})"
)

DateValue = Union[dt.date, Tuple[str, int]]  # date, or ("day", n)


def _fix_year(d: dt.date, today: dt.date, explicit_year: bool) -> dt.date:
    if not explicit_year and d < today - dt.timedelta(days=30):
        return d.replace(year=d.year + 1)
    return d


def parse_date(expr: str, today: dt.date) -> Optional[DateValue]:
    """Parse one date expression. Returns a date, ('day', n), or None."""
    e = expr.strip().lower()
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", e):
            return dt.date.fromisoformat(e)
        if e == "today":
            return today
        if e == "tomorrow":
            return today + dt.timedelta(days=1)
        if e == "day after tomorrow":
            return today + dt.timedelta(days=2)
        m = re.fullmatch(r"day\s+(\d{1,2})", e)
        if m:
            return ("day", int(m.group(1)))
        m = re.fullmatch(r"(next\s+|this\s+|coming\s+)?(" + _WD + r")", e)
        if m:
            target = WEEKDAYS[m.group(2)]
            delta = (target - today.weekday()) % 7
            if m.group(1) and m.group(1).strip() == "next" and delta == 0:
                delta = 7
            return today + dt.timedelta(days=delta)
        m = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?\s+(" + _MON + r")(?:\s+(\d{4}))?", e)
        if m:
            d = dt.date(int(m.group(3) or today.year), MONTHS[m.group(2)[:3] if m.group(2)[:4] != "sept" else "sep"], int(m.group(1)))
            return _fix_year(d, today, bool(m.group(3)))
        m = re.fullmatch(r"(" + _MON + r")\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?", e)
        if m:
            d = dt.date(int(m.group(3) or today.year), MONTHS[m.group(1)[:3]], int(m.group(2)))
            return _fix_year(d, today, bool(m.group(3)))
        m = re.fullmatch(r"(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?", e)
        if m:
            year = m.group(3)
            y = int(year) + (2000 if year and len(year) == 2 else 0) if year else today.year
            d = dt.date(y, int(m.group(2)), int(m.group(1)))
            return _fix_year(d, today, bool(year))
    except ValueError:  # e.g. 31/02
        return None
    return None


def resolve(value: Optional[DateValue], start: Optional[dt.date]) -> Optional[dt.date]:
    """Turn ('day', n) into a calendar date relative to the harvest start."""
    if value is None:
        return None
    if isinstance(value, tuple):
        if start is None:
            return None
        return start + dt.timedelta(days=value[1] - 1)
    return value
