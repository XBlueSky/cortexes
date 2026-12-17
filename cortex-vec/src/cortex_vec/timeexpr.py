"""Explicit time phrases in a search query → a half-open date range.

"2026 年 8 月 sessions.db" should prefer pages from August 2026, and the words
"2026 年 8 月" should not be matched as text. Only unambiguous phrases are
parsed; vague ones ("最近", "前陣子", "recently") are left alone because a
wrong window is worse than none.
"""
import datetime
import re

_D = datetime.date
_NUM = r"(\d{1,3})"


def _month(y, m):
    start = _D(y, m, 1)
    end = _D(y + (m == 12), m % 12 + 1, 1)
    return start, end


def _shift_month(d, k):
    total = d.year * 12 + d.month - 1 + k
    return _D(total // 12, total % 12 + 1, 1)


def _week(today, k):
    start = today - datetime.timedelta(days=today.weekday()) + datetime.timedelta(weeks=k)
    return start, start + datetime.timedelta(weeks=1)


def _day(today, k):
    start = today + datetime.timedelta(days=k)
    return start, start + datetime.timedelta(days=1)


def _ago(today, n, unit):
    if unit == "month":
        start = _shift_month(today, -n)
        return start, _shift_month(start, 1)
    if unit == "week":
        return _week(today, -n)
    return _day(today, -n)


def _past(today, n, unit):
    days = n * (7 if unit == "week" else 1)
    return today - datetime.timedelta(days=days), today + datetime.timedelta(days=1)


def _bare_month(today, m):
    y = today.year if m <= today.month else today.year - 1
    return _month(y, m)


_UNIT = {"天": "day", "日": "day", "週": "week", "周": "week", "禮拜": "week",
         "星期": "week", "個月": "month", "月": "month",
         "day": "day", "days": "day", "week": "week", "weeks": "week",
         "month": "month", "months": "month"}

# (pattern, builder(match, today) -> (start, end) | None). Order matters: the
# year+month forms must win over the bare month and bare year forms.
_RULES = [
    (r"(?<![\w-])(\d{4})\s*年\s*(\d{1,2})\s*月(?:份)?",
     lambda m, t: _month(int(m[1]), int(m[2]))),
    (r"(?<![\w-])(\d{4})[/-](\d{1,2})(?![\w-])",
     lambda m, t: _month(int(m[1]), int(m[2]))),
    (r"(?<![\w-])(\d{4})\s*年(?!\s*\d)",
     lambda m, t: (_D(int(m[1]), 1, 1), _D(int(m[1]) + 1, 1, 1))),
    (r"(?<![\d年/-])(\d{1,2})\s*月(?:份)?(?![\d底初])",
     lambda m, t: _bare_month(t, int(m[1]))),
    (r"上個?月|last month", lambda m, t: _month(*_shift_month(t, -1).timetuple()[:2])),
    (r"這個?月|本月|this month", lambda m, t: _month(t.year, t.month)),
    (r"上(?:個)?(?:週|周|禮拜|星期)|last week", lambda m, t: _week(t, -1)),
    (r"(?:這|本)(?:個)?(?:週|周|禮拜|星期)|this week", lambda m, t: _week(t, 0)),
    (r"今年|this year", lambda m, t: (_D(t.year, 1, 1), _D(t.year + 1, 1, 1))),
    (r"去年|last year", lambda m, t: (_D(t.year - 1, 1, 1), _D(t.year, 1, 1))),
    (r"前天", lambda m, t: _day(t, -2)),
    (r"昨天|yesterday", lambda m, t: _day(t, -1)),
    (r"今天|today", lambda m, t: _day(t, 0)),
    (rf"{_NUM}\s*(天|日|週|周|個月)前", lambda m, t: _ago(t, int(m[1]), _UNIT[m[2]])),
    (rf"{_NUM}\s*(days?|weeks?|months?)\s+ago",
     lambda m, t: _ago(t, int(m[1]), _UNIT[m[2]])),
    (rf"(?:過去|最近)\s*{_NUM}\s*(天|日|週|周)", lambda m, t: _past(t, int(m[1]), _UNIT[m[2]])),
    (rf"(?:past|last)\s+{_NUM}\s+(days?|weeks?)", lambda m, t: _past(t, int(m[1]), _UNIT[m[2]])),
]
_COMPILED = [(re.compile(p, re.IGNORECASE), f) for p, f in _RULES]


def parse(query, today=None):
    """Return (query with the phrase removed, (start, end) or None).

    The first phrase that yields a valid range wins; an impossible date
    (month 13, `2026-42`) is treated as no match.
    """
    today = today or _D.today()
    for rx, build in _COMPILED:
        for m in rx.finditer(query):
            try:
                rng = build(m, today)
            except ValueError:
                continue
            if rng:
                clean = (query[:m.start()] + " " + query[m.end():]).strip()
                clean = re.sub(r"\s+", " ", clean)
                return (clean or query), rng
    return query, None
