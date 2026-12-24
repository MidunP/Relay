import atexit
import base64
import collections
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import sqlite3
import sys
import threading
import time
import urllib.parse as url
import uuid
import weakref
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer as BaseHTTPServer
from pathlib import Path
from urllib.error import HTTPError

import attempts
import queue_store
import semantic
import signals
import voice
from agent import IntentIndex, acknowledge, log, say, start, tick, today, turn
from policies import allowed, policy
from tms import open_events, register_webhook, request

model = IntentIndex(json.loads(Path("model.json").read_text()), router=semantic.load())
key = os.getenv("TMS_KEY", "")
password = os.getenv("OPS_PASSWORD", "")
enabled = os.getenv("ENABLE_EVAL") == "1"
webhook_secret = os.getenv("WEBHOOK_SECRET", "")
public_url = os.getenv("PUBLIC_URL", "").rstrip("/")
db = sqlite3.connect(os.getenv("DB", "relay.db"), check_same_thread=False)
atexit.register(db.close)
# Keep committed retry records durable while avoiding a journal file per turn.
db.execute("PRAGMA journal_mode=WAL")
db.execute("PRAGMA synchronous=FULL")
db.execute(
    "create table if not exists chats(id primary key, scope, awb, data, unique(scope,awb))"
)
db.execute("create table if not exists optouts(contact primary key)")
db.execute("""CREATE TABLE IF NOT EXISTS previous_attempts(
    id TEXT PRIMARY KEY, scope TEXT NOT NULL, awb TEXT NOT NULL, data TEXT NOT NULL)""")
db.execute("CREATE INDEX IF NOT EXISTS previous_by_awb ON previous_attempts(scope,awb)")
queue_store.setup(db)
lock = threading.RLock()
locks = weakref.WeakValueDictionary()


def keyed_lock(identity):
    # Holders and waiters keep strong references until the last caller leaves.
    with lock:
        guard = locks.get(identity)
        if guard is None:
            guard = threading.RLock()
            locks[identity] = guard
        return guard


secrets = {}


def scope(k):
    return hashlib.sha256(k.encode()).hexdigest()


def contact_id(event, k):
    # Compare Indian mobile numbers within a tenant without keeping raw numbers.
    number = re.sub(r"[^0-9]", "", str(event["customer"].get("phone") or ""))
    if not k or not re.fullmatch(r"(?:91|0)?[6-9][0-9]{9}", number):
        return None
    return hmac.new(
        k.encode(), ("contact:" + number[-10:]).encode(), hashlib.sha256
    ).hexdigest()


def conversation_lock(cid):
    with lock:
        row = db.execute(
            "select json_extract(data,'$.contact') from chats where id=?", (cid,)
        ).fetchone()
        if not row:
            raise IndexError()
        return keyed_lock(row[0] or cid)


def store_record(c):
    queue_store.update(db, c)
    db.execute(
        "insert into chats values(?,?,?,?) on conflict(id) do update set data=excluded.data",
        (c["id"], c["scope"], c["awb"], json.dumps(c)),
    )


def suppress(c):
    c.update(state="blocked", pending=None)
    if c.pop("retry", None):
        log(c, "system", "Contact opted out · verify outstanding write manually")
    log(c, "system", "Suppressed by prior contact opt-out")


def save(c):
    with lock, db:
        contact = c.get("contact")
        if contact and c["state"] == "blocked" and c.get("action") == "opt_out":
            new = db.execute(
                "insert or ignore into optouts values(?)", (contact,)
            ).rowcount
            if new:
                for other in read(
                    "json_extract(data,'$.contact')=? and id<>?", (contact, c["id"])
                ):
                    if other["state"] in (
                        "waiting",
                        "active",
                        "human",
                        "ops",
                        "review",
                    ):
                        suppress(other)
                        store_record(other)
        store_record(c)


def read(where="1", args=()):
    with lock:
        return [
            json.loads(r[0])
            for r in db.execute("select data from chats where " + where, args)
        ]


def previous_attempts(c):
    with lock:
        rows = db.execute(
            "SELECT data FROM previous_attempts WHERE scope=? AND awb=? ORDER BY rowid",
            (c["scope"], c["awb"]),
        )
        return [json.loads(data) for (data,) in rows]


def create(e, k, *, evaluation=False):
    sc = scope(k)
    awb = e["awb"]
    meta = attempts.identity(e)
    # Never wait for an in-flight customer action while holding the database lock.
    with keyed_lock((sc, awb)):
        existing = read("scope=? and awb=?", (sc, awb))
        guard = (
            conversation_lock(existing[0]["id"])
            if existing
            else keyed_lock(contact_id(e, k) or (sc, awb))
        )
        with guard, lock:
            secrets[sc] = k
            prior = read("id=?", (existing[0]["id"],))[0] if existing else None
            if prior and (
                prior["state"] == "blocked"
                or not prior.get("incident")
                or not attempts.newer(prior["incident"], meta)
            ):
                changed = False
                if evaluation and not prior.get("evaluation"):
                    prior["evaluation"] = True
                    changed = True
                if not prior.get("incident"):
                    prior["incident"] = meta
                    changed = True
                if changed:
                    save(prior)
                return prior
            c = start(e)
            c.update(
                scope=sc,
                live=bool(k),
                evaluation=evaluation,
                chat_token=uuid.uuid4().hex,
                incident=meta,
                contact=contact_id(e, k),
            )
            if (
                c["contact"]
                and db.execute(
                    "SELECT 1 FROM optouts WHERE contact=?", (c["contact"],)
                ).fetchone()
            ):
                c["events"] = [ev for ev in c["events"] if ev[1] == "system"]
                suppress(c)
            if not prior:
                save(c)
                return c
            # A new NDR invalidates every old link, proposal and retry. Retain
            # history for operators without leaking the old chat to the new user.
            if c["state"] != "blocked" and (
                prior.get("retry")
                or prior["state"] in {"review", "human", "ops", "payment_pending"}
                or (prior.get("contact") and prior["contact"] != c.get("contact"))
            ):
                c["events"] = c["events"][:1]
                c["state"] = "ops"
                log(
                    c,
                    "system",
                    "New failure · verify previous attempt before contacting customer",
                )
            log(c, "system", "New delivery failure · prior conversation archived")
            with db:
                history = {
                    **public(prior),
                    "incident": prior["incident"],
                    "unverified": bool(prior.get("retry")),
                }
                db.execute(
                    "INSERT INTO previous_attempts VALUES(?,?,?,?)",
                    (prior["id"], sc, awb, json.dumps(history)),
                )
                db.execute("DELETE FROM queue WHERE id=?", (prior["id"],))
                db.execute("DELETE FROM chats WHERE id=?", (prior["id"],))
                store_record(c)
            return c


def evaluation_start(k, awb):
    sc = scope(k)
    existing = read("scope=? and awb=?", (sc, awb))
    if existing and existing[0].get("evaluation"):
        with lock:
            restored = sc not in secrets
            secrets[sc] = k
        current = existing[0]
        if (
            current["state"] == "blocked"
            or current.get("retry")
            or (restored and current["state"] == "review")
        ):
            return current
    matches = [e for e in request(k, "ndr?awb=" + awb)["data"] if e["awb"] == awb]
    if not matches:
        if existing and existing[0].get("evaluation"):
            return existing[0]
        raise ValueError("NDR not found")
    return create(max(matches, key=attempts.rank), k, evaluation=True)


def adapter(c):
    def call(a, d):
        if not c["live"]:
            return d[0] != "0" if a == "pin" else None
        if a != "pin":
            c.setdefault("retry", {"attempts": 0, "due": time.time() + 60})
            save(c)
        k = secrets.get(c["scope"])
        if not k:
            raise RuntimeError("Tenant key unavailable")
        if a == "pin":
            try:
                result = request(k, "pincodes/" + d)
            except HTTPError as error:
                error.close()
                if error.code in {400, 404, 422}:
                    return False
                raise
            return (
                result.get("valid", True) is True and result.get("serviceable") is True
            )
        else:
            route = {
                "address_update": "address",
                "opt_out": "opt-out",
                "prepaid": "payment-mode",
            }.get(a, a)
            request(
                k,
                "shipments/" + url.quote(c["awb"], safe="") + "/" + route,
                d,
                c["id"] + "-" + route,
            )

    return call


def recover(cid):
    # The timer may have selected a record that was archived in the meantime.
    try:
        guard = conversation_lock(cid)
    except IndexError:
        return
    with guard:
        rows = read("id=?", (cid,))
        if rows:
            _recover_current(rows[0])


def _recover_current(c):
    # Replay the persisted, confirmed body with the original idempotency key.
    retry = c.get("retry")
    if not retry or c["scope"] not in secrets or time.time() < retry["due"]:
        return
    if not allowed(c, c["action"]):
        log(c, "system", "Policy changed · reconcile manually")
        c.pop("retry")
        save(c)
        return
    if (
        c["action"] == "reattempt"
        and dt.date.fromisoformat(c["payload"]["date"]) < today()
    ):
        log(c, "system", "Expired booking · reconcile manually")
        c.pop("retry")
        save(c)
        return
    retry["attempts"] += 1
    retry["due"] = time.time() + 120 * retry["attempts"]
    try:
        adapter(c)(c["action"], c["payload"])
    except HTTPError:
        c.pop("retry", None)
        log(c, "system", "Rejected by TMS · reconcile manually")
    except Exception:
        if retry["attempts"] >= 3:
            c.pop("retry")
            log(c, "system", "Retries exhausted · reconcile manually")
    else:
        acknowledge(c, c["action"])
    save(c)


def recovery_worker():
    while True:
        time.sleep(15)
        with lock:
            due = db.execute(
                "SELECT id FROM queue WHERE retry<=?", (time.time(),)
            ).fetchall()
        for (cid,) in due:
            recover(cid)


def register_live_webhook():
    if not (key and public_url):
        return
    target = public_url + "/api/webhooks/tms"
    if webhook_secret:
        target += "?token=" + url.quote(webhook_secret, safe="")
    try:
        register_webhook(key, target)
    except Exception as failure:
        print(
            f"[relay] webhook registration skipped ({type(failure).__name__}); polling active",
            file=sys.stderr,
            flush=True,
        )


def normalize_webhook_event(body):
    """Accept raw NDR objects or {event/type, data} envelopes and validate core fields."""
    event_name = body.get("event") or body.get("type")
    if event_name is not None:
        if not isinstance(event_name, str):
            raise ValueError("Invalid webhook event name")
        if event_name != "ndr.created":
            return None
    raw = body.get("data") if isinstance(body.get("data"), dict) else body.get("ndr") if isinstance(body.get("ndr"), dict) else body
    if not isinstance(raw, dict):
        raise ValueError("Missing NDR event object")
    awb = raw.get("awb")
    brand = raw.get("brand")
    reason = raw.get("reason_code")
    address = raw.get("address")
    city = address.get("city") if isinstance(address, dict) else None
    if (
        not isinstance(awb, str)
        or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", awb)
        or not isinstance(brand, str)
        or not 1 <= len(brand.strip()) <= 128
        or not isinstance(reason, str)
        or not 1 <= len(reason.strip()) <= 64
        or not isinstance(city, str)
        or not 1 <= len(city.strip()) <= 128
    ):
        raise ValueError("Incomplete NDR webhook payload")
    event = dict(raw)
    event["customer"] = dict(raw["customer"]) if isinstance(raw.get("customer"), dict) else {}
    return event


def webhook_authorized(headers, query):
    if webhook_secret:
        token = url.parse_qs(query).get("token", [""])[0]
        supplied = headers.get("X-Webhook-Secret", "")
        bearer = headers.get("Authorization", "")
        return any(
            hmac.compare_digest(candidate, expected)
            for candidate, expected in (
                (supplied, webhook_secret),
                (bearer, "Bearer " + webhook_secret),
                (token, webhook_secret),
            )
            if candidate
        )
    if password:
        return hmac.compare_digest(
            headers.get("Authorization", ""),
            "Basic " + base64.b64encode(("ops:" + password).encode()).decode(),
        )
    return True


def poll():
    while True:
        try:
            for event in open_events(key):
                create(event, key)
        except Exception:
            print("Poll failed, retrying", flush=True)
        time.sleep(300)


def timer():
    while True:
        time.sleep(20)
        with lock:
            for c in read(
                "id IN (SELECT id FROM queue WHERE reminder<=?)", (time.time(),)
            ):
                if c["state"] == "waiting":
                    n = len(c["events"])
                    tick(c, time.time() - c["events"][0][0])
                    if c.get("action") == "no_reply" and not c.get("voice_queued"):
                        c["voice_queued"] = True
                        log(
                            c,
                            "system",
                            "Voice fallback queued · ready for outbound IVR call",
                        )
                    if n != len(c["events"]):
                        save(c)


_stats = {}


def dashboard_stats(tenant):
    """Summarize real records by opening time, independent of queue filters."""
    revision = db.total_changes
    if _stats.get("key") == (tenant, revision):
        return _stats["result"]
    import statistics

    records = [
        (json.loads(data), minutes, rescued, contacted)
        for data, minutes, rescued, contacted in db.execute(
            "SELECT summary,minutes,rescued,contacted FROM queue WHERE scope=?",
            (tenant,),
        )
    ]
    starts = [r[0]["opened"] for r in records if "opened" in r[0]]
    start, end = (min(starts), max(starts)) if starts else (0, 0)
    buckets = [[] for _ in range(12)]
    states = collections.Counter()
    reasons = collections.Counter()
    for item, minutes, rescued, contacted in records:
        states[item["state"]] += 1
        reasons[item["reason"]] += 1
        if "opened" in item:
            idx = min(11, int(12 * (item["opened"] - start) / max(1, end - start)))
            buckets[idx].append((minutes, rescued, contacted))
    series = []
    for group in buckets:
        resolved = [v for v, _, _ in group if v is not None]
        contacts = sum(t[2] for t in group)
        series.append(
            [
                contacts,
                len(resolved),
                round(100 * sum(t[1] for t in group) / contacts, 1)
                if contacts
                else None,
                round(statistics.median(resolved), 1) if resolved else None,
            ]
        )
    result = dict(
        states=states,
        reasons=reasons,
        series=series if len(starts) == len(records) and end - start >= 60 else [],
        start=start,
        end=end,
    )
    _stats.update(key=(tenant, revision), result=result)
    return result


def desk(query):
    # Keep transcripts out of the queue. Compute totals over the entire tenant.
    args = url.parse_qs(query)
    term = args.get("q", [""])[0].casefold()
    state = args.get("state", [""])[0]
    bucket = args.get("bucket", [""])[0]
    sort = args.get("sort", ["priority"])[0]
    with lock:
        result = queue_store.page(
            db, scope(key), term, state, int(args.get("page", ["1"])[0]), sort, bucket
        )
        result["analytics"] = dashboard_stats(scope(key))
    return dict(
        simulation=not bool(key), semantic_enabled=model.router is not None, **result
    )


def public(c):
    return {
        k: v
        for k, v in c.items()
        if k
        in ["id", "awb", "brand", "state", "reason", "events", "action", "live", "lang"]
    }


def view_revision(c):
    """Tie browser actions to the transcript shown before the click."""
    return f"{len(c['events'])}-{c['events'][-1][0]}"


def detail_view(c):
    info = public(c)
    info.update(
        city=c.get("city"),
        revision=view_revision(c),
        inference=c.get("inference"),
        incident=c.get("incident"),
        previous_attempts=previous_attempts(c),
        policy=policy(c),
        chat=c.get("chat_token"),
        retry=bool(c.get("retry")),
        pending=c["pending"][0] if c.get("pending") else None,
        voice_eligible=c["state"] in ("waiting", "active", "ops", "human"),
        voice_called=bool(c.get("voice_called")),
        voice_queued=bool(c.get("voice_queued")),
        reminded=bool(c.get("reminded")),
    )
    return info


DEMO_CASES = {
    "missed": ("Wakefit", "CUSTOMER_NOT_REACHABLE", "en"),
    "address": ("Plum", "ADDRESS_ISSUE", "hi"),
    "payment": ("boAt", "COD_NOT_READY", "ta"),
    "return": ("Snitch", "CUSTOMER_REFUSED", "en"),
    "later": ("Bewakoof", "FUTURE_DELIVERY_REQUESTED", "hinglish"),
    "policy": ("Demo Essentials", "CUSTOMER_NOT_REACHABLE", "en"),
}


def demo_case(scenario, awb=None):
    brand, reason, lang = DEMO_CASES[scenario]
    return create(
        dict(
            awb=awb or "DEMO" + uuid.uuid4().hex[:8].upper(),
            brand=brand,
            reason_code=reason,
            address=dict(city="Mumbai"),
            customer=dict(preferred_language=lang),
        ),
        "",
    )


def seed_demo():
    """Fresh simulation only. Exercise the real agent with synthetic customer replies."""
    now = time.time()
    target = today() + dt.timedelta(days=1)
    if target.weekday() == 6:
        target += dt.timedelta(days=1)
    opening = (
        "Tomorrow evening works for me."
        if (target - today()).days == 1
        else "Monday evening works for me."
    )
    for i, scenario in enumerate(DEMO_CASES):
        c = demo_case(scenario, "DEMO100" + str(i))
        if i == 0:
            turn(c, opening, model, adapter(c))
        if i == 2:
            turn(c, "agent please", model, adapter(c))
        if i == 3:
            turn(c, "Please return it", model, adapter(c))
            turn(c, "Yes", model, adapter(c))
        if i == 4:
            turn(c, "Kal shaam?", model, adapter(c))
        for j, event in enumerate(c["events"]):
            event[0] = now - 60 * (i + 3) + j * 18
        save(c)
    n = 0
    for bucket, count in enumerate((1, 3, 2, 5, 3, 4, 6, 3, 5, 4, 6, 2)):
        for j in range(count):
            n += 1
            name = [
                "missed",
                "address",
                "return",
                "later",
                "missed",
                "address",
                "payment",
            ][n % 7]
            c = demo_case(name, "DEMO" + str(1100 + n))
            messages = {
                "missed": [str(target) + " afternoon", "Yes"],
                "address": ["Flat 8, Lake Road, near Metro Gate, 400001", "हाँ"],
                "return": ["Please return it", "Yes"],
                "later": [
                    "Kal subah" if (target - today()).days == 1 else "Monday morning",
                    "Haan",
                ],
                "payment": ["UPI link", "ஆம்"],
            }[name]
            if n % 9 == 0:
                messages = ["agent please"]
            for text in messages:
                turn(c, text, model, adapter(c))
            finish = now - 60 * (360 - 30 * bucket - j * 2)
            duration = 60 * (4 + (n * 7) % 17)
            for idx, event in enumerate(c["events"]):
                event[0] = (
                    finish
                    - duration
                    + duration * max(0, idx - 1) / max(1, len(c["events"]) - 2)
                )
            save(c)


class ThreadingHTTPServer(BaseHTTPServer):
    """Queue short bursts without creating unbounded request threads."""

    request_queue_size = 128

    def __init__(self, *args, **kwargs):
        self.capacity = threading.BoundedSemaphore(64)
        super().__init__(*args, **kwargs)

    def process_request(self, request, client_address):
        if not self.capacity.acquire(timeout=0.25):
            try:
                request.settimeout(1)
                request.sendall(
                    b"HTTP/1.1 503 Service Unavailable\r\nRetry-After: 2\r\nConnection: close\r\nContent-Length: 0\r\n\r\n"
                )
            finally:
                self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.capacity.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.capacity.release()


class Handler(BaseHTTPRequestHandler):
    timeout = 20

    def log_message(self, *args):
        pass

    def send(self, x, status=200, html=False, mime=None):
        body = x if html else json.dumps(x).encode()
        script_policy = "'self'"
        if html and not mime and b"<script>" in body:
            nonce = uuid.uuid4().hex
            body = body.replace(b"<script>", f'<script nonce="{nonce}">'.encode())
            script_policy += f" 'nonce-{nonce}'"
        self.send_response(status)
        self.send_header(
            "Content-Security-Policy",
            f"default-src 'self'; script-src {script_policy}; style-src 'self' 'unsafe-inline'; "
            "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
        )
        self.send_header("X-Frame-Options", "DENY")
        self.send_header(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        if status == 401:
            self.send_header("WWW-Authenticate", 'Basic realm="Relay"')
        self.send_header(
            "Content-Type",
            (mime or ("text/html" if html else "application/json")) + "; charset=utf-8",
        )
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.handle_api(False)

    def do_POST(self):
        self.handle_api(True)

    def handle_api(self, post):
        try:
            if post and self.headers.get("Sec-Fetch-Site") == "cross-site":
                return self.send({}, 403)
            path = self.path.split("?")[0]
            if not post and path == "/healthz":
                with lock:
                    db.execute("SELECT 1 FROM queue LIMIT 1").fetchone()
                return self.send({"status": "ok"})
            ev = path.startswith("/api/eval/")
            if ev and not enabled:
                return self.send({}, 404)
            voice_hook = re.fullmatch("/api/voice/(twiml|gather)/([a-f0-9]{32})", path)
            if voice_hook:
                vroute, vtoken = voice_hook.groups()
                records = read(
                    "json_extract(data, '$.chat_token')=? and scope=?",
                    (vtoken, scope(key)),
                )
                if not records:
                    return self.send({}, 404)
                c = records[0]
                if vroute == "twiml":
                    if c["state"] == "blocked":
                        return self.send({}, 404)
                    gather_path = "/api/voice/gather/" + vtoken
                    gather_url = (public_url + gather_path) if public_url else gather_path
                    return self.send(
                        voice.twiml(c, gather_url).encode(),
                        html=True,
                        mime="application/xml",
                    )
                if not post:
                    return self.send({}, 404)
                if (
                    self.headers.get("Transfer-Encoding")
                    or len(self.headers.get_all("Content-Length", [])) != 1
                ):
                    return self.send({}, 400)
                size = int(self.headers.get("Content-Length", 0))
                ctype = self.headers.get_content_type()
                if not 0 < size <= 8192 or ctype not in (
                    "application/json",
                    "application/x-www-form-urlencoded",
                ):
                    return self.send({}, 400)
                raw = self.rfile.read(size)
                is_form = ctype == "application/x-www-form-urlencoded"
                if is_form:
                    form = url.parse_qs(raw.decode("utf-8", "replace"))
                    digit = form.get("Digits", [""])[0]
                else:
                    body = json.loads(raw)
                    if not isinstance(body, dict):
                        return self.send({}, 400)
                    digit = str(body.get("digit", ""))
                cid = c["id"]
                with conversation_lock(cid):
                    with lock:
                        c = read("id=?", (cid,))[0]
                        if c.get("chat_token") != vtoken or c["scope"] != scope(key):
                            return self.send({}, 404)
                        if c["state"] == "blocked":
                            spoken = voice.OPT_OUT_SPOKEN.get(
                                c.get("lang"), voice.OPT_OUT_SPOKEN["en"]
                            )
                            if is_form:
                                return self.send(
                                    voice.confirmation_twiml(c, spoken).encode(),
                                    html=True,
                                    mime="application/xml",
                                )
                            return self.send({}, 409)
                        if c["state"] in (
                            "resolved",
                            "closed",
                            "review",
                            "payment_pending",
                        ):
                            spoken = say(c, "done")
                            if is_form:
                                return self.send(
                                    voice.confirmation_twiml(c, spoken).encode(),
                                    html=True,
                                    mime="application/xml",
                                )
                            return self.send({}, 409)
                        turns, label, override_spoken = voice.digit_to_turns(c, digit)
                        if turns is None:
                            log(c, "system", "Voice IVR · " + label)
                            save(c)
                            if is_form:
                                return self.send(
                                    voice.confirmation_twiml(
                                        c, override_spoken
                                    ).encode(),
                                    html=True,
                                    mime="application/xml",
                                )
                            return self.send({"error": label}, 400)
                        n = len(c["events"])
                        log(c, "system", f"Voice IVR digit {digit} · {label}")
                        if (
                            digit in ("1", "2", "3")
                            and c["state"] in ("ops", "human")
                            and not c.get("retry")
                        ):
                            c["state"] = "active"
                            c["pending"] = None
                        if digit == "0" and c["state"] in ("ops", "human"):
                            c["state"] = "ops"
                            c["pending"] = None
                            log(c, "system", "Customer requested ops callback via voice")
                            turns = []
                    for utterance in turns:
                        try:
                            turn(c, utterance, model, adapter(c))
                        except Exception as failure:
                            if isinstance(failure, HTTPError):
                                c.pop("retry", None)
                                log(c, "system", "Rejected by TMS · review required")
                            else:
                                log(
                                    c,
                                    "system",
                                    "TMS unavailable · check recovery timeline",
                                )
                            if c["state"] != "blocked":
                                c["state"] = "review"
                                log(c, "agent", say(c, "ops"))
                            save(c)
                            if is_form:
                                return self.send(
                                    voice.confirmation_twiml(
                                        c, say(c, "ops")
                                    ).encode(),
                                    html=True,
                                    mime="application/xml",
                                )
                            return self.send(dict(error="Review required"), 503)
                    save(c)
                    replies = [
                        dict(text=e[2]) for e in c["events"][n:] if e[1] == "agent"
                    ]
                    spoken = (
                        override_spoken
                        or (replies[-1]["text"] if replies else say(c, "ops"))
                    )
                    if is_form:
                        return self.send(
                            voice.confirmation_twiml(c, spoken).encode(),
                            html=True,
                            mime="application/xml",
                        )
                    return self.send(
                        dict(
                            ok=True,
                            digit=digit,
                            label=label,
                            state=c["state"],
                            action=c.get("action"),
                            spoken=spoken,
                            messages=replies,
                        )
                    )
            webhook = post and path == "/api/webhooks/tms"
            if webhook:
                if not webhook_authorized(
                    self.headers, url.urlsplit(self.path).query
                ):
                    return self.send({}, 401)
                if (
                    self.headers.get("Transfer-Encoding")
                    or len(self.headers.get_all("Content-Length", [])) != 1
                ):
                    return self.send({}, 400)
                size = int(self.headers.get("Content-Length", 0))
                if (
                    not 0 < size <= 8192
                    or self.headers.get_content_type() != "application/json"
                ):
                    return self.send({}, 400)
                b = json.loads(self.rfile.read(size))
                if not isinstance(b, dict):
                    return self.send({}, 400)
                event = normalize_webhook_event(b)
                if event is None:
                    return self.send({"received": True, "ignored": True})
                c = create(event, key)
                return self.send(
                    {
                        "received": True,
                        "conversation_id": c["id"],
                        "state": c["state"],
                    }
                )
            chat = re.fullmatch("/chat/([a-f0-9]{32})(/feed|/messages)?", path)
            if chat:
                cid, route = chat.groups()
                records = read(
                    "json_extract(data, '$.chat_token')=? and scope=?",
                    (cid, scope(key)),
                )
                if not records:
                    return self.send({}, 404)
                cid = records[0]["id"]
                if not post and not route:
                    return self.send(Path("chat.html").read_bytes(), html=True)
                if not post and route == "/feed":
                    c = records[0]
                    messages = [e for e in c["events"] if e[1] != "system"]
                    if url.urlsplit(self.path).query == "view=chat":
                        return self.send(
                            dict(
                                messages=messages,
                                revision=view_revision(c),
                                brand=c["brand"],
                                awb=c["awb"],
                                lang=c["lang"],
                                state=c["state"],
                                live=c["live"],
                                topic=c["topic"],
                                pending=c["pending"][0] if c.get("pending") else None,
                            )
                        )
                    return self.send(messages)
                if not post or route != "/messages":
                    return self.send({}, 404)
                path = "/api/conversations/" + cid + "/messages"
            if (
                not chat
                and not ev
                and password
                and not hmac.compare_digest(
                    self.headers.get("Authorization", ""),
                    "Basic " + base64.b64encode(("ops:" + password).encode()).decode(),
                )
            ):
                return self.send({}, 401)
            if not post:
                if path in ("/desk.css", "/desk.js"):
                    return self.send(
                        Path(path[1:]).read_bytes(),
                        html=True,
                        mime="text/css" if path.endswith("css") else "text/javascript",
                    )
                if path == "/":
                    return self.send(Path("index.html").read_bytes(), html=True)
                if path == "/api/list":
                    return self.send(desk(url.urlsplit(self.path).query))
                detail = re.fullmatch("/api/conversations/([a-f0-9]{32})", path)
                if detail:
                    return self.send(
                        detail_view(
                            read("id=? and scope=?", (detail[1], scope(key)))[0]
                        )
                    )
                return self.send({}, 404)
            if (
                self.headers.get("Transfer-Encoding")
                or len(self.headers.get_all("Content-Length", [])) != 1
            ):
                return self.send({}, 400)
            size = int(self.headers.get("Content-Length", 0))
            if (
                not 0 < size <= 8192
                or self.headers.get_content_type() != "application/json"
            ):
                return self.send({}, 400)
            b = json.loads(self.rfile.read(size))
            if not isinstance(b, dict):
                return self.send({}, 400)
            if path == "/api/demo":
                if not isinstance(b.get("scenario"), str):
                    return self.send({}, 400)
                if key:
                    return self.send({}, 403)
                return self.send(public(demo_case(b["scenario"])), 201)
            if path == "/api/eval/conversations":
                k = b["tms_api_key"]
                awb = b["awb"]
                if (
                    not isinstance(k, str)
                    or not re.fullmatch(r"[!-~]{1,512}", k)
                    or not isinstance(awb, str)
                    or not re.fullmatch("[A-Za-z0-9_-]{1,128}", awb)
                ):
                    raise ValueError()
                c = evaluation_start(k, awb)
                return self.send(
                    dict(
                        conversation_id=c["id"],
                        messages=[]
                        if c["state"] != "waiting"
                        else [dict(text=c["events"][1][2])],
                    )
                )
            match = re.fullmatch(
                "/api/(eval/)?conversations/([a-f0-9]{32})/(messages|takeover|desk|voice)",
                path,
            )
            if not match:
                return self.send({}, 404)
            _, cid, op = match.groups()
            with conversation_lock(cid):
                with lock:
                    c = read("id=?", (cid,))[0]
                    if (
                        (ev and (op != "messages" or not c.get("evaluation")))
                        or (not chat and not ev and op == "messages" and key)
                        or (not ev and c["scope"] != scope(key))
                    ):
                        return self.send({}, 403)
                    if chat and chat[1] != c.get("chat_token"):
                        return self.send({}, 404)
                    if op == "voice":
                        if c["state"] not in ("waiting", "active", "ops", "human"):
                            return self.send({}, 409)
                        phone = b.get("phone")
                        if phone is not None and not isinstance(phone, str):
                            return self.send({}, 400)
                if op == "voice":
                    result = voice.place_call(c, phone=phone, base_url=public_url)
                    c["voice_called"] = True
                    c.pop("voice_queued", None)
                    log(
                        c,
                        "system",
                        "Outbound voice call placed ("
                        + ("Twilio" if result["mode"] == "twilio" else "simulated IVR")
                        + ")",
                    )
                    save(c)
                    return self.send(result)
                with lock:
                    if not ev and "revision" in b and b["revision"] != view_revision(c):
                        # A second tab changed the proposal. Only opt-out bypasses the check.
                        if not (
                            op == "messages"
                            and isinstance(b.get("text"), str)
                            and signals.opts_out(signals.normalize(b["text"]).lower())
                        ):
                            return self.send({}, 409)
                    n = len(c["events"])
                    if op == "takeover" and c["state"] in ["waiting", "active", "ops"]:
                        c["state"] = "human"
                        c["pending"] = None
                        log(c, "system", "Desk took over")
                    elif op == "desk" and c["state"] == "human":
                        reply = {
                            "slot": "reattempt",
                            "address": "address_update",
                            "review": "ops",
                        }[b["text"]]
                        if reply != "ops" and not allowed(c, reply):
                            return self.send({}, 403)
                        log(c, "desk", say(c, reply))
                    elif op in ("desk", "takeover"):
                        return self.send({}, 409)
                    elif op == "messages":
                        if not isinstance(b.get("text"), str):
                            return self.send({}, 400)
                        t = b["text"].strip()
                        if (
                            not t
                            or len(t) > 1500
                            or re.search(
                                r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]", t
                            )
                        ):
                            raise ValueError()
                        if c["state"] == "blocked":
                            return self.send(dict(messages=[]))
                        if c["state"] == "waiting":
                            c["state"] = "active"
                            save(c)
                if op == "messages":
                    try:
                        turn(c, t, model, adapter(c))
                    except Exception as failure:
                        if isinstance(failure, HTTPError):
                            c.pop("retry", None)
                            log(c, "system", "Rejected by TMS · review required")
                        else:
                            log(
                                c, "system", "TMS unavailable · check recovery timeline"
                            )
                        if c["state"] != "blocked":
                            c["state"] = "review"
                            log(c, "agent", say(c, "ops"))
                        save(c)
                        return self.send(dict(error="Review required"), 503)
                save(c)
                self.send(
                    dict(
                        messages=[
                            dict(text=e[2]) for e in c["events"][n:] if e[1] == "agent"
                        ]
                    )
                )
        except (ValueError, KeyError, IndexError, StopIteration, AttributeError):
            self.send({}, 400)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            return
        except Exception as failure:
            route = re.sub(r"[a-f0-9]{32}", "<id>", self.path.split("?")[0])
            print(
                f"[relay] 502 {self.command} {route}: {type(failure).__name__}",
                file=sys.stderr,
                flush=True,
            )
            self.send({}, 502)


def prepare_tenant(tenant):
    """Rotate legacy links without loading every transcript during a restart."""
    cursor = 0
    while True:
        rows = db.execute(
            "SELECT rowid,data FROM chats WHERE rowid>? AND scope=? "
            "AND coalesce(json_extract(data,'$.chat_token'),'')='' "
            "ORDER BY rowid LIMIT 64",
            (cursor, tenant),
        ).fetchall()
        if not rows:
            break
        for cursor, data in rows:
            record = json.loads(data)
            record["chat_token"] = uuid.uuid4().hex
            save(record)
    return (
        db.execute("SELECT 1 FROM chats WHERE scope=? LIMIT 1", (tenant,)).fetchone()
        is not None
    )


if __name__ == "__main__":
    secrets[scope(key)] = key
    populated = prepare_tenant(scope(key))
    if key:
        threading.Thread(target=register_live_webhook, daemon=True).start()
        threading.Thread(target=poll, daemon=True).start()
    elif not populated:
        seed_demo()
    threading.Thread(target=recovery_worker, daemon=True).start()
    threading.Thread(target=timer, daemon=True).start()
    ThreadingHTTPServer(
        ("0.0.0.0" if password else "127.0.0.1", int(os.getenv("PORT", 8080))), Handler
    ).serve_forever()
