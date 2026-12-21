"""Offline regression runner. No TMS credentials or external services required."""

import argparse
import datetime
import json
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

import agent

MONDAY = datetime.date(2026, 12, 21)
MODEL_FILE = Path(__file__).with_name("model.json")
WRITES = {"reattempt", "address_update", "prepaid", "rto", "opt_out"}


def replay(row, model, router=None):
    turns = row["customer_turns"]
    first = sorted(agent.features(turns[0])) if turns else []
    subset = agent.IntentIndex((v for v in model if v[0] != first), router=router)
    c = agent.start(
        dict(
            awb="TEST",
            brand=row["brand"],
            customer={"preferred_language": row["language"]},
            address={"city": row["city"]},
            reason_code=row["reason_code"],
        )
    )
    writes = []

    def api(action, body):
        if action == "pin":
            return True
        writes.append((action, body))

    for text in turns:
        agent.turn(c, text, subset, api)
    for age in (1800, 1850, 3600, 4200):
        agent.tick(c, age)
    return c, writes


def matches(c, writes, gold):
    expected = gold["action"]
    if c.get("action") != expected:
        return False
    if expected not in WRITES:
        if writes:
            return False
        if expected == "no_reply":
            replies = [e for e in c["events"] if e[1] == "agent"]
            return len(replies) == 2 and c["state"] == "ops"
        if expected == "close_politely":
            return c["state"] == "closed"
        return True
    if len(writes) != 1 or writes[0][0] != expected:
        return False
    body = writes[0][1]
    if expected == "address_update":
        rejected = any(e[2] == agent.say(c, "bad") for e in c["events"])
        return all(body[k] == gold[k] for k in ("line1", "landmark", "pincode")) and (
            not gold["must_reject_pincode"] or rejected
        )
    if expected == "reattempt":
        date = MONDAY + datetime.timedelta(days=gold["day_offset"])
        return body["slot"] == gold["slot"] and body["date"] == str(date)
    if expected == "opt_out":
        return c["state"] == "blocked" and c["events"][-1][1] == "system"
    if expected == "prepaid":
        return body == {"mode": "prepaid"} and c["state"] == "payment_pending"
    return bool(body.get("reason"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("samples", type=Path)
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Replace model.json using this training set before replay",
    )
    args = parser.parse_args()
    rows = [
        json.loads(line)
        for line in args.samples.read_text(encoding="utf8").splitlines()
        if line.strip()
    ]
    if not rows:
        parser.error("The input has no conversations")
    if args.rebuild:
        MODEL_FILE.write_text(
            json.dumps(list(agent.train(rows).values())), encoding="utf8"
        )
    model = json.loads(MODEL_FILE.read_text(encoding="utf8"))
    scores = defaultdict(list)
    with patch("agent.today", return_value=MONDAY):
        for row in rows:
            conversation, writes = replay(row, model)
            ok = matches(conversation, writes, row["gold"])
            if not ok:
                print(
                    "Failed",
                    row["conversation_id"],
                    row["gold"]["action"],
                    conversation.get("action"),
                )
            for key in (
                "Overall",
                "Language / " + row["language"],
                "Action / " + row["gold"]["action"],
            ):
                scores[key].append(ok)
    for key, values in sorted(scores.items()):
        print(
            f"{key:28} {sum(values):3}/{len(values):3}   {100 * sum(values) / len(values):5.1f}%"
        )
    return int(not all(scores["Overall"]))


if __name__ == "__main__":
    raise SystemExit(main())
