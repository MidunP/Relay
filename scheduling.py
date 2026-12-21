import datetime as dt
import re

DAYS = [
    (2, r"day after tomorrow|parso[n]?|परसों?|நாளை மறுநாள்|மறுநாள்"),
    (1, r"\b(?:tomorrow|tmrw|tmr|kal|naalai)\b|कल|நாளை"),
    (0, r"today|aaj|आज|இன்று"),
    (3, r"in (?:3|three) days|3 din baad|तीन दिन बाद"),
]
SLOTS = [
    r"morning|subah|subha|सुबह|காலை|kaalai",
    r"afternoon|dopahar|dophar|दोपहर|மதியம்|madhiyam",
    r"evening|shaam|sham|शाम|மாலை|maalai",
]
WEEK = "monday tuesday wednesday thursday friday saturday sunday".split()
ISO = r"\b\d{4}-\d{2}-\d{2}\b"


def schedule_tokens(s, now):
    days = set()
    for date in re.findall(ISO, s):
        try:
            days.add(dt.date.fromisoformat(date))
        except ValueError:
            days.add(None)
    for i, word in enumerate(WEEK):
        if re.search(r"\b" + word + r"\b", s):
            days.add(now + dt.timedelta(days=(i - now.weekday()) % 7))
    for offset, pattern in DAYS:
        if re.search(pattern, s):
            days.add(now + dt.timedelta(days=offset))
            s = re.sub(pattern, " ", s)
    slots = {i for i, p in enumerate(SLOTS) if re.search(p, s)}
    return days, slots


def proposal(c, s, now):
    days, slots = schedule_tokens(s, now)
    s = re.sub(r"\bnahi (?:tha|thi|the)\b", "", s)
    ambiguous = (
        len(days) > 1
        or len(slots) > 1
        or re.search(
            r"\b(?:not|never|instead of|except|avoid|don't|next|nahi|mat|or)\b|नहीं|मत |வேண்டாம்|\b\d{1,2}[:./]\d{1,2}|\b\d+\s*(?:am|pm)\b",
            s,
        )
    )
    if ambiguous or any(
        day is None or day.weekday() == 6 or not 0 <= (day - now).days <= 3
        for day in days
    ):
        c.pop("slot", None)
        c.pop("date", None)
        return None
    if not days and not slots:
        return None
    if days:
        c["date"] = str(days.pop())
    if slots:
        c["slot"] = slots.pop()
    if "date" not in c or "slot" not in c:
        return None
    if dt.date.fromisoformat(c["date"]) < now:
        c.pop("date")
        return None
    i = c["slot"]
    label = dict(
        en="morning afternoon evening",
        hi="सुबह दोपहर शाम",
        ta="காலை மதியம் மாலை",
        hinglish="subah dopahar shaam",
    )[c["lang"]].split()[i]
    return dict(
        date=c["date"],
        slot=["morning", "afternoon", "evening"][i],
        note="Customer confirmed",
    ), c["date"] + " " + label
