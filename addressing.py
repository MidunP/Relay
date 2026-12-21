"""Collect same-city address fields without combining incompatible revisions."""

import re

PIN_LABEL = r"(?:\bpin(?:\s*code)?\b|\bpostal code\b|पिन(?:कोड)?|பின்கோடு)"
PIN = re.compile(r"(?<!\d)(?:\d{3}[ -]\d{3}|\d{5,})(?!\d)")
LANDMARK = r"(?:near(?: to)?|landmark(?: is)?|beside|opposite(?: to)?|opp\.?|next to|behind|close to|in front of|लैंडमार्क|निशानी|அடையாளம்)"
# Bare chat replies are ambiguous. Require a place cue unless the user
# explicitly supplies a landmark marker such as "near" or "opposite".
PLACE = re.compile(
    r"\b(?:school|college|mall|store|shop|hospital|clinic|pharmacy|chemist|gate|tower|bank|"
    r"metro|station|stop|temple|mandir|church|mosque|masjid|park|market|library|"
    r"cafe|hotel|restaurant|bakery|pump|bridge|junction|office|cinema|salon|dukaan)\b|"
    r"स्कूल|मंदिर|मस्जिद|दुकान|बैंक|अस्पताल|मेट्रो|पार्क|பள்ளி|கோவில்|கோயில்|வங்கி|கடை|மருத்துவமனை",
    re.I,
)
HINT = re.compile(
    r"\b(?:address|landmark|near|beside|opposite|pin(?:code)?|flat|house|plot)\b|\b\d{5,6}\b|के पास|அருகில்|ke paas|पता|முகவரி|लैंडमार्क|निशानी|அடையாளம்"
)
PREFIX = re.compile(
    r"^(?:(?:my |the |new |correct |full |delivery )?address(?: is)?[: -]+|it is |पता[: -]+|முகவரி[: -]+)",
    re.I,
)


# Only known conflicts in the supplied pilot cities. This never establishes
# serviceability, which is checked separately by the carrier.
PILOT_PREFIXES = {
    "hyderabad": "500",
    "delhi": "110",
    "new delhi": "110",
    "bengaluru": "560",
    "bangalore": "560",
    "pune": "411",
    "lucknow": "226",
    "patna": "800",
    "mumbai": "400",
    "chennai": "600",
    "coimbatore": "641",
    "jaipur": "302",
}
KNOWN_PREFIXES = frozenset(PILOT_PREFIXES.values())


def city_conflict(city, pin):
    expected = PILOT_PREFIXES.get((city or "").strip().casefold())
    return expected is not None and pin[:3] in KNOWN_PREFIXES and pin[:3] != expected


def strip_intro(text):
    # Keep apartment and street abbreviations such as "St. John Road".
    parts = re.split(r"[।.]\s+", text, maxsplit=1)
    if (
        len(parts) > 1
        and not re.search(r"\d", parts[0])
        and re.search(r"address|wrong|missing|गलत|தவறு|galat|moved", parts[0], re.I)
    ):
        text = parts[1]
    return PREFIX.sub("", text).strip(" ,.")


def collect(fields, text, api):
    """Return (fields to propose, prompt key). Never send a partial update."""
    pins = PIN.findall(text)
    labeled = bool(re.search(PIN_LABEL, text, re.I))
    if len(pins) > 1:
        fields.pop("pincode", None)
        return None, "bad"
    pin = None
    bad = False
    line = strip_intro(text).replace(";", ",")
    if len(line) > 350:
        fields.clear()
        return None, "address_update"
    if pins:
        pin = re.sub(r"\D", "", pins[0])
        bad = not re.fullmatch(r"[1-9]\d{5}", pin)
        line = PIN.sub("", line)
        # A PIN at the beginning can leave a leading comma before the address.
        line = re.sub(
            r"^(?:pin(?:\s*code)?|postal code)\s*[:=-]?\s*[,;]\s*", "", line, flags=re.I
        )
    elif labeled:
        bad = True
    line = re.sub(PIN_LABEL + r"(?:\s+is)?\s*[:=-]?", "", line, flags=re.I)
    line = re.sub(r"\s*,\s*,", ",", line).strip(" ,.-")
    if re.search(
        r"(?:wrong|incorrect|galat|bad) (?:landmark|address)|(?:landmark|address) (?:is )?(?:wrong|incorrect|galat)",
        line,
        re.I,
    ):
        if "landmark" in line.lower():
            fields.pop("landmark", None)
        else:
            fields.clear()
        return None, "address_update"
    street = landmark = None
    before = re.match(rf"^(?:(.+?)[, ]+)?{LANDMARK}[: -]+(.+)$", line, re.I)
    after = re.match(
        r"^(?:(.*),\s*)?([^,]+?)\s+(?:ke paas|ke pass|के पास|के सामने|அருகில்|அருகே|எதிரில்)$",
        line,
        re.I,
    )
    match = before or after
    if match:
        street = (match[1] or "").strip(" ,")
        landmark = match[2].strip(" ,.")
    elif re.search(r"\d", line) and not (bad and labeled):
        street = line
    elif (
        fields.get("line1")
        and fields.get("pincode")
        and not fields.get("landmark")
        and not pin
        and not bad
    ):
        if (
            PLACE.search(line)
            and re.fullmatch(r"[^?!,]{2,70}", line)
            and not re.search(
                r"\b(?:no|none|not|nothing|wrong|unknown|help|which|where|why|how|when|what|don.t|unsure|change|address|cancel)\b",
                line,
                re.I,
            )
        ):
            landmark = line
    if street:
        if fields.get("line1") and fields["line1"].casefold() != street.casefold():
            fields.clear()
        fields["line1"] = street
    if landmark:
        fields["landmark"] = landmark
    if bad:
        fields.pop("pincode", None)
        return None, "bad"
    if pin:
        fields.pop("pincode", None)
        if not api("pin", pin):
            return None, "bad"
        fields["pincode"] = pin
    if fields.get("line1") and re.search(r"\d", fields["line1"]):
        if fields.get("landmark") and not fields.get("pincode"):
            return None, "need_pin"
        if fields.get("pincode") and not fields.get("landmark"):
            return None, "need_landmark"
    if not all(
        fields.get(k) for k in ("line1", "landmark", "pincode")
    ) or not re.search(r"\d", fields["line1"]):
        return None, "address_update"
    if not (street or landmark or pin):
        return None, "address_update"
    return fields.copy(), None
