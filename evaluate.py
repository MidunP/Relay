import collections
import datetime
import json
import sys

import agent as ag

with open(sys.argv[1], encoding="utf8") as source:
    rows = [json.loads(line) for line in source]
model = ag.train(rows)
# Export intent features only, without source utterances.
with open("model.json", "w") as output:
    json.dump(list(model.values()), output)
ag.today = lambda: datetime.date(2026, 12, 21)
stats = collections.Counter()
for r in rows:
    c = ag.start(
        dict(
            awb="TEST",
            brand=r["brand"],
            customer=dict(preferred_language=r["language"]),
            address=dict(city=r["city"]),
            reason_code=r["reason_code"],
        )
    )
    writes = []

    def api(a, d):
        if a == "pin":
            return True
        writes.append((a, d))

    turns = r["customer_turns"]
    subset = {k: v for k, v in model.items() if not turns or v[0] != model[turns[0]][0]}
    for t in turns:
        ag.turn(c, t, subset, api)
    ag.tick(c, 1800)
    ag.tick(c, 3600)
    g = r["gold"]
    a = g["action"]
    ok = c.get("action") == a
    if a in ["address_update", "reattempt", "rto", "prepaid", "opt_out"]:
        ok = ok and len(writes) == 1 and writes[0][0] == a
        if ok and a == "address_update":
            ok = all(
                c["payload"][k] == g[k] for k in ["line1", "landmark", "pincode"]
            ) and (
                not g["must_reject_pincode"]
                or any(ag.say(c, "bad") == e[2] for e in c["events"])
            )
        if ok and a == "reattempt":
            ok = c["payload"]["slot"] == g["slot"] and c["payload"]["date"] == str(
                ag.today() + datetime.timedelta(days=g["day_offset"])
            )
    else:
        ok = ok and not writes
    if not ok:
        print(r["conversation_id"], a, c.get("action"))
    stats[bool(ok)] += 1
print(stats)
assert not stats[False]
