"""Collect same-city address fields without combining incompatible revisions."""

import re

PIN_LABEL = r"(?:\bpin(?:\s*code)?\b|\bpostal code\b|पिन(?:कोड)?|பின்கோடு)"
PIN = re.compile(r"(?<!\d)(?:\d{3}[ -]\d{3}|\d{5,})(?!\d)")
LANDMARK = r"(?:near(?: to)?|landmark|beside|opposite|next to|behind)"
HINT = re.compile(
    r"\b(?:address|landmark|near|beside|opposite|pin(?:code)?|flat|house|plot)\b|\b\d{5,6}\b|के पास|அருகில்|ke paas|पता|முகவரி"
)
PREFIX = re.compile(
    r"^(?:(?:my |the |new |correct |full )?address(?: is)?[: -]+|it is |पता[: -]+|முகவரி[: -]+)",
    re.I,
)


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
    line = strip_intro(text)
    if pins:
        pin = re.sub(r"\D", "", pins[0])
        bad = not re.fullmatch(r"[1-9]\d{5}", pin)
        line = PIN.sub("", line)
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
    after = re.match(r"^(?:(.*),\s*)?([^,]+?)\s+(?:ke paas|के पास|அருகில்)$", line, re.I)
    match = before or after
    if match:
        street = (match[1] or "").strip(" ,")
        landmark = match[2].strip(" ,.")
    elif re.search(r"\d", line) and not (bad and labeled):
        street = line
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
    if not all(
        fields.get(k) for k in ("line1", "landmark", "pincode")
    ) or not re.search(r"\d", fields["line1"]):
        return None, "address_update"
    if not (street or landmark or pin):
        return None, "address_update"
    return fields.copy(), None
