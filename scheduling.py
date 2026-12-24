import datetime as dt
import re

DAYS = [
    (
        2,
        r"\b(?:day[ -]after[ -](?:tomorrow|tmrw|tmr|tmro)|overmorrow|parso[n]?|parsu|naalai marunaal)\b|परसों?|நாளை மறுநாள்|நாளை மறுதினம்|மறுநாள்",
    ),
    (
        1,
        r"\b(?:tomorrow|tmrw|tmr|tmro|tomrw|tomoro|tmrrw|kal|kall|naalai|naalaiku|naalaikku|nalai)\b|कल|நாளை",
    ),
    (0, r"\b(?:today|aaj|aj|indru)\b|आज|இன்று|இன்னைக்கு"),
    (3, r"in (?:3|three) days|3 din baad|(?:तीन|3) दिन बाद|(?:மூன்று|3) நாட்கள் கழித்து"),
]
SLOTS = [
    r"\b(?:morning|first thing|before noon|mrng|morn|subah|subha|subeh|savera|savere|kaalaila|kaalai|kalai)\b|सुबह|प्रातः|सवेरे|காலை",
    r"\b(?:afternoon|after lunch|lunch ke baad|post[ -]lunch|(?<!before )noon|dopehar|aftn|dopahar|dophar|dopher|dopaher|dupehar|madhiyam|mathiyam)\b|दोपहर|लंच के बाद|மதிய",
    r"\b(?:evening|eve|evng|sunset|sundown|dusk|saayangaalam|shaam|sham|shyam|maalai|malai|saayankaalam)\b|शाम|सायंकाल|மாலை|சாயங்கால",
]
WEEK = "monday tuesday wednesday thursday friday saturday sunday".split()
WEEK_NAMES = {alias: i for i, day in enumerate(WEEK) for alias in (day, day[:3])}
WEEK_NAMES.update(tues=1, thurs=3, thur=3)
LOCAL_DAYS = (
    ("सोमवार", "திங்கள்", "somvar", "somwar"),
    ("मंगलवार", "செவ்வாய்", "mangalvar", "mangalwar"),
    ("बुधवार", "புதன்", "budhvar", "budhwar"),
    ("गुरुवार", "गुरूवार", "வியாழ", "guruwar", "guruvar"),
    ("शुक्रवार", "வெள்ளி", "shukravar", "shukrawar"),
    ("शनिवार", "சனி", "shanivar", "shaniwar"),
    ("रविवार", "ஞாயிறு", "ravivar", "raviwar"),
)
MONTHS = "january february march april may june july august september october november december".split()
MONTH_NAMES = {
    alias: i for i, name in enumerate(MONTHS, 1) for alias in (name, name[:3])
}
MONTH_NAMES["sept"] = 9
NAME = r"(?:" + "|".join(MONTH_NAMES) + r")"
CALENDAR = re.compile(
    r"\b(?:(\d{1,2})(?:st|nd|rd|th)?[ -]+("
    + NAME
    + r")|("
    + NAME
    + r")[ -]+(\d{1,2})(?:st|nd|rd|th)?)\b(?:,?\s+(\d{4}))?"
)
ISO = r"\b\d{4}-\d{2}-\d{2}\b"
WORDS = re.compile(r"\b[a-z]+\b")


def typo_aliases():
    # Generate deletions, adjacent transpositions and doubled letters once.
    # Only time words are repaired. Consent and action words require exact signals.
    aliases = {}
    for word in ("tomorrow", "morning", "afternoon", "evening"):
        for i in range(len(word)):
            aliases[word[:i] + word[i + 1 :]] = word
            aliases[word[:i] + word[i] + word[i:]] = word
            if i:
                aliases[word[: i - 1] + word[i] + word[i - 1] + word[i + 1 :]] = word
    aliases.update(tommorow="tomorrow", tommorrow="tomorrow", morng="morning")
    return aliases


ALIASES = typo_aliases()


def schedule_tokens(s, now):
    days = set()
    for i, names in enumerate(LOCAL_DAYS):
        if any(name in s for name in names):
            days.add(now + dt.timedelta(days=(i - now.weekday()) % 7))
    for date in re.findall(ISO, s):
        try:
            days.add(dt.date.fromisoformat(date))
        except ValueError:
            days.add(None)
    for m in CALENDAR.finditer(s):
        month = MONTH_NAMES[m[2] or m[3]]
        year = int(m[5]) if m[5] else now.year + int(now.month == 12 and month == 1)
        try:
            days.add(dt.date(year, month, int(m[1] or m[4])))
        except ValueError:
            days.add(None)

    def canonical(m):
        word = m[0]
        if word in WEEK_NAMES:
            days.add(now + dt.timedelta(days=(WEEK_NAMES[word] - now.weekday()) % 7))
        return ALIASES.get(word, word)

    s = WORDS.sub(canonical, s)
    for offset, pattern in DAYS:
        s, hits = re.subn(pattern, " ", s)
        if hits:
            days.add(now + dt.timedelta(days=offset))
    return days, {i for i, p in enumerate(SLOTS) if re.search(p, s)}


# Only rewrite a complete correction, never a fragment of a longer request.
# Keep the day unless the customer explicitly supplies a replacement day.
_RELATIVE_DAY = "|".join(pattern for _, pattern in DAYS)
_SLOT = "|".join(SLOTS)
_CORRECTION = re.compile(
    rf"(?P<day>{_RELATIVE_DAY}) (?P<first>{_SLOT}),? "
    r"(?:actually|make that|i mean|nahi|nhi|नहीं|வேண்டாம்|இல்லை),? "
    rf"(?:(?P<new_day>{_RELATIVE_DAY}) )?(?P<second>{_SLOT})(?: please)?"
)
_CORRECTION_ALT = re.compile(
    rf"(?P<first>{_SLOT}),? (?:nahi|nhi|नहीं|not),? (?P<second>{_SLOT}) "
    rf"(?:me |mein |ko )?(?:bhej\w* |deliver |aa\w* )?(?P<day>{_RELATIVE_DAY})(?: (?:bhai|yaar|please))?"
)
_REJECTED_TIME = re.compile(
    r"\b(?:inconvenient|unsuitable|unworkable|no good|no go|does not suit|"
    r"won't suit|does not work|not feasible|clashes|can't make it|"
    r"mushkil|muskil|mana hai|possible nai|nahi chalega)\b"
    r"|मुश्किल|असुविधा|संभव नहीं|ठीक नहीं|சிரமம்|சிரமமாக|வசதியில்லை|சரிப்படாது|முடியல"
)


# A clock time can suggest a broad slot, never an exact courier appointment.
_CLOCK = re.compile(
    r"(?:(?:can|could) we (?:do|shift it to|move it to) |"
    r"(?:i'll|i will|i'm|i am) be (?:at )?home |"
    r"(?:please )?(?:deliver|come|send(?: it)?|try) )?"
    rf"(?P<day>{_RELATIVE_DAY}|{'|'.join(WEEK_NAMES)}) (?:at |after |around )?"
    r"(?P<hour>0?[1-9]|1[0-2])(?::(?P<minute>[0-5]\d))? *(?P<period>[ap]\.?m)\.?"
    r"(?: baje)?(?: ke baad)?"
    r"(?: (?:bhej|deliver|aa)\w*(?: do| dena| dijiye| jao)?)?(?: (?:bhai|yaar|please))?\??"
)


def clock_slot(text):
    match = _CLOCK.fullmatch(text)
    if not match:
        return text
    hour = int(match["hour"]) % 12 + (12 if match["period"].startswith("p") else 0)
    if not 7 <= hour <= 21:
        return text
    minutes = hour * 60 + int(match["minute"] or 0)
    slot = "morning" if minutes < 720 else "afternoon" if minutes <= 960 else "evening"
    return match["day"] + " " + slot


def corrected_slot(text, now):
    """Resolve explicit time-only corrections before classifying refusal words."""
    correction = _CORRECTION.fullmatch(text)
    if correction:
        day = correction["new_day"] or correction["day"]
        replacement = day + " " + correction["second"]
        tokens = schedule_tokens(replacement, now)
        if tokens != schedule_tokens(
            correction["day"] + " " + correction["first"], now
        ):
            return replacement
    alt = _CORRECTION_ALT.fullmatch(text)
    if alt:
        replacement = alt["day"] + " " + alt["second"]
        if schedule_tokens(replacement, now) != schedule_tokens(
            alt["day"] + " " + alt["first"], now
        ):
            return replacement
    return text


def preferred_delivery(text, now):
    """Use an explicit replacement only if it fully specifies the new slot."""
    preferred, separator, rejected = text.partition(" instead of ")
    if separator and rejected:
        left = schedule_tokens(preferred, now)
        right = schedule_tokens(rejected, now)
        if (
            len(left[0]) == len(left[1]) == len(right[0]) == 1
            and not right[1]
            and None not in right[0]
            and left[0].isdisjoint(right[0])
            and not re.search(r"\b(?:or|unless|maybe|not|except|if|and)\b", rejected)
        ):
            return preferred, left
    return text, schedule_tokens(text, now)


# A time mentioned in a constraint is not a request for delivery.
_UNAVAILABLE = re.compile(
    r"\b(?:working late|skip (?:it|this|that)|bad (?:idea|day)|on (?:a |my |the )?(?:flight|train)|at (?:the )?(?:dentist|doctor)|"
    r"(?:my|our|work) shift|shift (?:start|begin)\w*|locked|fully booked|"
    r"no ?body|no one|(?:exam|surgery|interview)s?|(?:my|an?|the) (?:test|operation)|"
    r"meeting|appointment|guarantee|by \d|nai (?:rah|ho)|office (?:ja|nikal)|"
    r"not free|won't be home|will be working)\w*\b"
    r"|ताला लग|परीक्षा|इम्तिहान|कोई नहीं होगा|தேர்வு|பூட்டி|யாரும் இருக்க மாட்ட|मेरी (?:ट्रेन|फ्लाइट)|बाहर रह|घर पर कोई नहीं|வெளியே இருப்ப|இருக்க மாட்ட|வேலை இருக்கு"
)


def proposal(c, s, now, tokens=None):
    days, slots = tokens if tokens is not None else schedule_tokens(s, now)
    s = re.sub(r"\bnahi (?:tha|thi|the)\b", "", s)
    s = re.sub(r"\bbefore i (?:go|head) out\b", "", s)
    ambiguous = (
        _REJECTED_TIME.search(s)
        or _UNAVAILABLE.search(s)
        or len(days) > 1
        or len(slots) > 1
        or re.search(
            r"\b(?:not|never|instead of|except|avoid|don't|dont|won't|wont|can't|cant|cannot|doesn't|doesnt|unavailable|miss|no longer|unlikely|bad time|too early|too late|impossible|travelling|traveling|out|away|busy|on vacation|absent|next|nahi|nhi|mat|or|at \d+|between|before \d+|after \d+)\b|नहीं|मत |வேண்டாம்|வராதீர்கள்|முடியாது|இல்லை|போகிறேன்|வரவேண்டாம்|\b\d{1,2}[:./]\d{1,2}|\b\d+\s*(?:am|pm)\b",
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
        c["date"] = str(next(iter(days)))
    if slots:
        c["slot"] = next(iter(slots))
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
