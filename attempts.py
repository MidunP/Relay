"""Identify a new failed attempt without trusting page order or arrival time."""

import datetime as dt


def identity(event):
    number = event.get("attempt_no")
    if (
        not isinstance(number, (int, str))
        or not str(number).isdigit()
        or len(str(number)) > 6
    ):
        number = 0
    try:
        when = dt.datetime.fromisoformat(event.get("attempted_at", ""))
        timestamp = when.timestamp() if when.tzinfo else None
    except (TypeError, ValueError, OverflowError, OSError):
        timestamp = None
    return dict(
        ndr_id=str(event.get("ndr_id") or ""), attempt=int(number), attempted=timestamp
    )


def rank(event):
    meta = identity(event)
    return meta["attempt"], meta["attempted"] or 0


def newer(previous, incoming):
    if previous["ndr_id"] and previous["ndr_id"] == incoming["ndr_id"]:
        return False
    a, b = previous["attempt"], incoming["attempt"]
    x, y = previous["attempted"], incoming["attempted"]
    if x and y and y < x:
        return False
    if a and b:
        return b > a
    return bool(x and y and y > x and previous["ndr_id"] and incoming["ndr_id"])
