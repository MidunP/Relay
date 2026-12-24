# Architecture

```text
TMS webhook + open pages ──► receiver / poller ─┐
evaluator + AWB ───────────► tenant lookup ─────┴─► SQLite conversation ◄── timer / recovery
                                                         ▲   │
customer chat / voice IVR / desk / evaluator ──────► agent.turn() (5 stages)
                                                         │
                  safety/opt-out → language/policy → confirm → intent → proposal
                                                         │
                                       per-key rate gate → TMS → timeline → desk
```

## Module boundaries

| Module | Responsibility |
| --- | --- |
| `server.py` | HTTP boundary, Basic Auth, per-response CSP script nonces, TMS webhook receiver (`/api/webhooks/tms`), voice IVR routes (`/api/voice/*`), SQLite store, poller, reminder timer, retry recovery worker, sanitized error logs |
| `tms.py` | Single-process per-key rate gate (`2.05s` spacing for 30 req/min), `Retry-After` + exponential jittered 5xx retries, cursor pagination, webhook registration (`POST /v1/webhooks`) |
| `voice.py` | Localized 4-language outbound voice IVR fallback for non-responders: policy-filtered DTMF menu, XML-escaped Twilio TwiML generator, Twilio REST dialer, and interactive simulated IVR mode |
| `agent.py` | Five-stage turn pipeline (`_detect_language`, `_wants_repeat`, `_classify_intent`, `_semantic_fallback`, `_build_proposal`) and `IntentIndex` trigram search |
| `signals.py` | Input normalization, `STOP` opt-out, human-escalation cues, explicit full-message confirmation, conflict/negation and price-promise guards |
| `scheduling.py` | IST relative dates (today to +3 days, excluding Sundays), slot windows, clock-to-window mapping, explicit slot corrections |
| `addressing.py` | Same-city address/landmark/PIN extraction, carrier serviceability lookup, pilot city-vs-PIN conflict check |
| `semantic.py` | Optional offline multilingual encoder (`paraphrase-multilingual-mpnet-base-v2`), thresholded suggestions only — never executes writes |
| `policies.py` | Startup-validated per-brand tone, allowed languages, and allowed actions (`brands.json`); `STOP` always overrides policy |
| `queue_store.py` | Indexed operator queue read model updated in the same SQLite transaction as `chats`, supporting priority/recency/arrival sorting |
| `attempts.py` | Safe ordering and archiving of repeated NDR attempts on the same AWB without trusting page order |

## SQLite data model

| Table | Key & purpose |
| --- | --- |
| `chats` | `id` PK, `unique(scope, awb)`. Current conversation JSON (lifecycle, proposal, confirmed payload, retry metadata, timestamped events). Customer names and raw phone numbers are dropped at intake. |
| `previous_attempts` | `id` PK, indexed by `(scope, awb)`. Archived timelines from earlier delivery attempts without keys, contact digests, or active chat tokens. |
| `queue` | `id` PK, indexed by `(scope, state)`, `(scope, minutes)`, `reminder`, `retry`. Lightweight summary rows and deadlines for fast desk paging and background workers. |
| `optouts` | `contact` PK. Tenant-scoped HMAC-SHA256 digest of normalized Indian mobile numbers for cross-AWB `STOP` suppression. |

## Reliability, consent & recovery

- **Idempotent write-back:** Every confirmed action persists its intent, payload, and retry deadline in SQLite *before* calling the TMS, reusing the deterministic key `{conversation_id}-{route}` on every retry.
- **Retry schedule:** Background worker checks every 15s and runs up to 3 recovery rounds (`60s`, `120s`, `240s`), skipping permanent `4xx` rejections and expired booking dates. Uncertain outcomes surface in the desk for manual reconciliation against `GET /v1/shipments/{awb}`.
- **Contact-scoped STOP:** A `STOP` message persists the local opt-out digest, suppresses all other active conversations for that contact in one transaction before the remote TMS call, and takes precedence over brand policy and operator takeover.
- **Repeated attempts:** A newer NDR attempt on the same AWB archives the prior timeline into `previous_attempts`, rotates the conversation ID and customer chat token, and flags desk review if a prior write or recipient contact was unresolved.
- **Security boundaries:** Customer links (`/chat/{token}`) use a 32-char random capability token separate from internal IDs and omit system events. Operator/chat pages set `Content-Security-Policy` (per-response script nonce), `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `8 KB` JSON body limits.

## Trade-offs & scaling limits

- **Single-process SQLite lock:** One process owns the DB connection, conversation locks, and per-key rate limiter. Rewriting full JSON rows is simple and atomic at pilot scale (2,000 NDRs; `1.31–5.23 ms` indexed reads), but multi-worker production needs Postgres, transactional event tables, a durable outbox, and shared Redis rate limiting.
- **In-memory evaluator keys:** Tenant keys supplied to `/api/eval/conversations` stay in RAM only (never written to SQLite), so an interrupted eval retry needs another start call after a process restart.
- **Local inference over hosted LLMs:** Character-trigram search (`22.4 µs` median) + deterministic rules + optional offline encoder avoids sending PII to third-party APIs and keeps compute well under ₹1/rescue, at the cost of narrower handling of highly colloquial unseen phrasing.
- **Template operator replies & web channel:** Approved desk templates prevent off-policy commercial promises but limit free-form nuance; web capability links need expiry and channel delivery receipts before production WhatsApp rollout.

See [docs/reliability.md](docs/reliability.md), [docs/generalization.md](docs/generalization.md), and [docs/semantic.md](docs/semantic.md) for detailed fault, latency, and routing measurements.
