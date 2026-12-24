"""Read model for the operator queue. Updated in the same transaction as chats."""

import json
import statistics

PAGE_SIZE = 50


def setup(db):
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS queue (
           id TEXT PRIMARY KEY, scope TEXT NOT NULL, state TEXT NOT NULL,
           searchable TEXT NOT NULL, contacted INTEGER NOT NULL, rescued INTEGER NOT NULL,
           minutes REAL, summary TEXT NOT NULL, reminder REAL, retry REAL
        )""")
        for column in ("state", "minutes"):
            db.execute(
                f"CREATE INDEX IF NOT EXISTS queue_{column} ON queue(scope,{column})"
            )
        for column in ("reminder", "retry"):
            db.execute(
                f"CREATE INDEX IF NOT EXISTS due_{column} ON queue({column}) WHERE {column} IS NOT NULL"
            )
        db.execute(
            "CREATE INDEX IF NOT EXISTS chat_token_idx ON chats(json_extract(data,'$.chat_token'),scope)"
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS contact_idx ON chats(json_extract(data,'$.contact'))"
        )
        # Backfill missing rows and pre-v2 summaries on upgrade.
        for (data,) in db.execute(
            "SELECT data FROM chats WHERE NOT EXISTS (SELECT 1 FROM queue WHERE queue.id=chats.id AND json_extract(summary,'$.attempt') IS NOT NULL) ORDER BY chats.rowid"
        ):
            update(db, json.loads(data))


def update(db, c):
    events = c["events"]
    started = events[0][0]
    resolved = c["state"] == "resolved"
    minutes = None
    if resolved:
        acknowledged = next(
            (
                ts
                for ts, who, text in events
                if who == "system" and text.startswith("Acknowledged")
            ),
            events[-1][0],
        )
        minutes = (acknowledged - started) / 60
    summary = {
        k: c[k]
        for k in ("id", "awb", "brand", "state", "reason", "action", "live", "lang")
        if k in c
    }
    summary["city"] = c.get("city") or ""
    summary["attempt"] = (c.get("incident") or {}).get("attempt") or 1
    summary["reminded"] = bool(c.get("reminded"))
    summary["voice_queued"] = bool(c.get("voice_queued"))
    summary["updated"] = events[-1][0]
    summary["opened"] = started
    reminder = (
        started + (3600 if c.get("reminded") else 1800)
        if c["state"] == "waiting"
        else None
    )
    values = (
        c["id"],
        c["scope"],
        c["state"],
        (c["brand"] + " " + c["awb"] + " " + (c.get("city") or "")).casefold(),
        any(e[1] == "agent" for e in events),
        resolved and c.get("action") in ("reattempt", "address_update"),
        minutes,
        json.dumps(summary),
        reminder,
        c.get("retry", {}).get("due"),
    )
    db.execute(
        """INSERT INTO queue VALUES(?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(id) DO UPDATE SET state=excluded.state,contacted=excluded.contacted,
        rescued=excluded.rescued,minutes=excluded.minutes,summary=excluded.summary,
        reminder=excluded.reminder,retry=excluded.retry,searchable=excluded.searchable""",
        values,
    )


BUCKET_SQL = {
    "needs": "state IN ('ops','review','human')",
    "waiting": "state='waiting'",
    "in_chat": "state IN ('active','payment_pending')",
    "rescued": "state='resolved' AND rescued=1",
    "closed": "(state IN ('blocked','closed') OR (state='resolved' AND rescued=0))",
}


def page(db, scope, term, state, number, sort="priority", bucket=""):
    row = db.execute(
        """SELECT
            count(*),
            total(contacted),
            total(rescued),
            count(minutes),
            coalesce(sum(CASE WHEN state IN ('ops','review','human') THEN 1 ELSE 0 END), 0),
            coalesce(sum(CASE WHEN state='waiting' THEN 1 ELSE 0 END), 0),
            coalesce(sum(CASE WHEN state IN ('active','payment_pending') THEN 1 ELSE 0 END), 0),
            coalesce(sum(CASE WHEN state='resolved' AND rescued=1 THEN 1 ELSE 0 END), 0),
            coalesce(sum(CASE WHEN state IN ('blocked','closed') OR (state='resolved' AND rescued=0) THEN 1 ELSE 0 END), 0)
        FROM queue WHERE scope=?""",
        (scope,),
    ).fetchone()
    count, contacts, rescued, resolved, b_needs, b_waiting, b_chat, b_rescued, b_closed = row
    buckets = dict(
        all=int(count),
        needs=int(b_needs),
        waiting=int(b_waiting),
        in_chat=int(b_chat),
        rescued=int(b_rescued),
        closed=int(b_closed),
    )
    median = None
    if resolved:
        # Fetch only the middle one or two values from an ordered index.
        middle = db.execute(
            "SELECT minutes FROM queue WHERE scope=? AND minutes IS NOT NULL ORDER BY minutes LIMIT ? OFFSET ?",
            (scope, 2 - resolved % 2, (resolved - 1) // 2),
        )
        median = round(statistics.mean(r[0] for r in middle), 1)
    metrics = dict(
        contacts=int(contacts), resolved=resolved, rescued=int(rescued), median=median
    )
    where = "scope=?"
    params = [scope]
    if bucket in BUCKET_SQL:
        where += " AND " + BUCKET_SQL[bucket]
    if state:
        where += " AND state=?"
        params.append(state)
    if term:
        where += " AND instr(searchable,?)>0"
        params.append(term)
    if bucket in BUCKET_SQL or state or term:
        count = db.execute(
            "SELECT count(*) FROM queue WHERE " + where, params
        ).fetchone()[0]
    pages = max(1, (count + PAGE_SIZE - 1) // PAGE_SIZE)
    number = min(max(1, number), pages)
    order = {
        "oldest": "rowid ASC",
        "recent": "json_extract(summary,'$.updated') DESC, rowid DESC",
    }.get(
        sort,
        "CASE state WHEN 'ops' THEN 0 WHEN 'review' THEN 0 WHEN 'human' THEN 1 "
        "WHEN 'waiting' THEN 2 WHEN 'active' THEN 3 WHEN 'payment_pending' THEN 4 "
        "ELSE 5 END ASC, "
        "CASE WHEN state='waiting' THEN json_extract(summary,'$.opened') END ASC, "
        "json_extract(summary,'$.updated') DESC, rowid ASC",
    )
    result = db.execute(
        "SELECT summary FROM queue WHERE " + where + " ORDER BY " + order + " LIMIT ? OFFSET ?",
        [*params, PAGE_SIZE, (number - 1) * PAGE_SIZE],
    )
    return dict(
        items=[json.loads(row[0]) for row in result],
        page=number,
        pages=pages,
        total=count,
        metrics=metrics,
        buckets=buckets,
    )
