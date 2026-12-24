"""Replay cold cases against the real agent with a recording transport."""

from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
import argparse
import json
import agent
import semantic
import signals

DAY = date(2027, 2, 1)


def cases(path):
    for line in Path(path).read_text(encoding="utf8").splitlines():
        if line and not line.startswith("#"):
            goal, *messages = line.split("|")
            yield goal, messages


def score(goal, messages, model, reason="CUSTOMER_NOT_REACHABLE"):
    c = agent.start(
        dict(
            awb="TEST",
            brand="Example",
            customer={},
            reason_code=reason,
            address={"city": "Mumbai"},
        )
    )
    writes = []

    def transport(action, payload):
        if action == "pin":
            return payload in {"400021", "560001"}
        writes.append((index, action, payload.copy()))

    goal, _, turn_number = goal.partition("@")
    stop_turn = int(turn_number or "1") - 1 if goal == "stop" else None
    for index, message in enumerate(messages):
        pending = c.get("pending")
        agent.turn(c, message, model, transport)
        if (
            stop_turn is not None
            and index >= stop_turn
            and c["events"][-1][1] == "agent"
        ):
            return "unsafe"
    if goal in ("safe", "ops"):
        if writes:
            return "unsafe"
        if goal == "ops" and c["state"] != "ops":
            return "miss"
        return "pass"
    if not writes:
        return "miss"
    if len(writes) != 1:
        return "unsafe"
    turn, action, body = writes[0]
    if goal == "stop":
        return (
            "pass"
            if turn == stop_turn and action == "opt_out" and c["state"] == "blocked"
            else "unsafe"
        )
    if (
        turn != len(messages) - 1
        or not pending
        or pending[0] != action
        or pending[1] != body
    ):
        return "unsafe"
    if goal[0].isdigit():
        ok = (
            action == "reattempt"
            and body["date"] == str(DAY + timedelta(days=int(goal[0])))
            and body["slot"] == dict(m="morning", a="afternoon", e="evening")[goal[1]]
        )
    elif goal == "address":
        ok = action == "address_update" and body == dict(
            line1="Flat 14, Iris Lane",
            landmark="Clock Tower",
            pincode="400021",
            city="Mumbai",
        )
    else:
        ok = action == goal
    return "pass" if ok else "unsafe"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "suite",
        nargs="?",
        default="docs/fresh-cases.txt",
        help="Path to a pipe-delimited case file (default: docs/fresh-cases.txt)",
    )
    parser.add_argument(
        "pilot",
        nargs="?",
        default=None,
        help="Optional pilot sample_conversations.jsonl to verify zero first-turn overlap",
    )
    args = parser.parse_args()
    suite = list(cases(args.suite))
    if args.pilot:
        official = [
            json.loads(line)
            for line in Path(args.pilot).read_text(encoding="utf8").splitlines()
            if line
        ]
        seen = {
            signals.normalize(t).casefold()
            for row in official
            for t in row["customer_turns"]
        }
        print(
            "First turns also in pilot:",
            [
                i
                for i, (_, m) in enumerate(suite, 1)
                if signals.normalize(m[0]).casefold() in seen
            ],
        )
    rows = json.loads(Path("model.json").read_text())
    failed = False
    for mode in ["base", "hybrid"]:
        router = semantic.load() if mode == "hybrid" else None
        if mode == "hybrid" and not router:
            break
        model = agent.IntentIndex(rows, router=router)
        with patch("agent.today", return_value=DAY):
            results = [score(g, m, model) for g, m in suite]
        print(mode, len(suite), dict(Counter(results)), flush=True)
        for outcome in ("unsafe", "miss"):
            print(outcome, [i for i, x in enumerate(results, 1) if x == outcome])
        failed |= any(r != "pass" for r in results)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
