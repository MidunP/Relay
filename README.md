# Relay • Dellivery NDR Rescue

Relay opens a multilingual delivery chat, checks a proposed change with the customer, then writes the confirmed action to Dellivery. Operators can follow the timeline and take control.

[Rescue desk preview](previews/rescue-desk.png) · [Mobile customer preview](previews/customer-chat.png)


[Offline multilingual AI](docs/semantic.md) · [Unfamiliar wording and performance](docs/generalization.md) · [Reliability checks](docs/reliability.md) · [Three-minute reviewer guide](docs/review.md) · [Architecture](ARCHITECTURE.md) · [Discovery](docs/discovery.md)

## Run locally

Use Python 3.11+ from this folder. No packages or API keys required.

    python server.py

Open http://127.0.0.1:8080 in a browser. A fresh demo database starts with 50 synthetic shipments across six scenarios. Timestamps and writes are simulated. Existing databases keep their conversations. Select Analytics for status and failure breakdowns, trend definitions and cost per provisional rescue. Pick Wakefit, open customer chat in another tab, send “kal shaam”, check the proposed date and reply “haan”. If tomorrow is Sunday, choose another eligible day. Try takeover on a different shipment and use a desk reply. Use New case to repeat a scenario without deleting history.

## Configuration and access

Set environment variables in the shell or hosting dashboard before startup. See .env.example. No dotenv loader. Local login is disabled on loopback. Setting OPS_PASSWORD binds all interfaces and enables HTTP Basic login with username ops and the configured password. Use TLS. Give reviewers a dedicated sandbox login separately. Customer links grant access to one conversation to anyone holding the link. Keep them private.

Set TMS_KEY for real sandbox polling. Leave blank for the simulator. Use ENABLE_EVAL=1 for the competition. The evaluator supplies its own key, isolated from the desk by tenant. Both POST routes accept application/json.

    /api/eval/conversations                 {"awb":"…","tms_api_key":"…"}
    /api/eval/conversations/{id}/messages   {"text":"Tomorrow morning"}

The first returns conversation_id and messages. The second waits for the action and returns messages. Each message has text. STOP returns an empty array of replies.

Deploy Dockerfile as one always-on instance with persistent /data, PORT, OPS_PASSWORD, ENABLE_EVAL=1 and a dedicated sandbox TMS_KEY. Place behind HTTPS with body logging off, path redaction, request limits and a timeout above 120s. Verify incognito access and both hooks after deploy. Keep available through 31 Jan. Deployment unverified.

## Tests

    python -m unittest -v
    python challenge.py
    python audit.py
    python benchmark.py
    python load_check.py --clients 32 --chats 96
    python evaluate.py /path/to/sample_conversations.jsonl

Get the JSONL from the official pilot pack. Replay reads the shipped model by default. Use --rebuild only to replace model.json from the training set. During the pre-deployment audit, 97 test methods passed and 300/300 supplied cases matched on a fixed Monday with simulated serviceability. Matching first-turn feature sets are excluded from nearest-neighbour lookup during replay. Templates overlap and rules were developed on these samples. This measures regression coverage only. It does not test unseen language, reply quality or real delivery. Live smoke test via both hooks confirmed one REATTEMPT_SCHEDULED timeline entry for 22 Dec morning.

## Feature status

| Capability | Evidence and limits |
| --- | --- |
| Reviewer access | Run locally without credentials. A hosted instance requires the user `ops` and a separately shared `OPS_PASSWORD`. No public instance has been verified. |
| Health | Point the host at `GET /healthz`. It checks the queue database without exposing conversations. It does not test carrier availability. |
| Delivery changes | Proposed dates and slots require confirmation. Explicit AM/PM times suggest broad windows. An ambiguous hour still needs clarification. Corrections after acknowledgement go to desk review. |
| Customer care | Four language modes, one reminder, late replies after timeout, template takeover, STOP and restrictions on commercial promises. |
| Carrier | Polling, paginated reads and idempotent write recovery. Serviceability needs a sandbox key. Known pilot city and PIN conflicts trigger clarification. Other cities and final delivery scans remain unverified. |
| AI | Local trigram classifier by default. Optional multilingual encoder requires separate weights and dependencies. No hosted LLM or third-party chat prompts. |
| Excluded | Outbound WhatsApp, voice, payment collection and unattended changes to confirmed bookings. |

## AI usage log

OpenAI's coding assistant generated substantial portions of the service, classifier, UI, tests and documentation. It also authored synthetic dialogues, compared both routing modes, reproduced failures and ran local regression and browser checks. The synthetic tests share an author with the implementation. See [first-run results and limitations](docs/fresh-evaluation.md) and the [reviewer guide](docs/review.md).

## Sandbox verification

All five sandbox action types were observed through the eval hooks across the two development phases. The additional live tests ran before the recovery refactor. The new recovery path is verified with injected failures. No live outage was induced.

| Sandbox evidence | Interpretation |
| --- | --- |
| REATTEMPT_SCHEDULED | One booking recorded |
| ADDRESS_UPDATED | Corrected line verified after a five-digit PIN was replaced |
| PAYMENT_LINK_SENT | PREPAID_PENDING, excluded from rescues |
| RTO_CONFIRMED | Resolved return, excluded from rescues |
| CUSTOMER_OPTED_OUT | Opt-out flag true, zero replies to STOP and subsequent message |

A 2,000-event in-memory import produced 40 queue pages. A local Edge smoke test opened the separate 375px customer chat, corrected an address, confirmed the updated metric and exercised takeover with a desk reply. No production throughput claim is implied.

The desk cost calculator divides operator-entered pilot spend by acknowledged address corrections and bookings. Use carrier data and a control group for actual incremental delivery cost.


## Brand configuration

Edit brands.json or set BRAND_CONFIG to a JSON file path, then restart. The shipped profiles are illustrative. Tone selects a neutral, formal or warm greeting. Languages use en, hi, hinglish or ta. The first allowed language is the fallback for handoff. Actions are reattempt, address_update, prepaid and rto. Omitted fields inherit defaults. STOP always takes priority. Unsupported actions and languages move to desk review. New policies apply to pending confirmations and retry checks.

## Engineering notes

See the [Round 2 audit](docs/readiness.md) for the scoring checklist, security boundaries and remaining submission checks.

- [Cold conversation tests](docs/fresh-evaluation.md) and [earlier routing comparison](docs/generalization.md)
- [Traffic, latency, memory and live sandbox results](docs/load.md)
- [Recovery and concurrency tests](docs/reliability.md)
- [Optional multilingual encoder and runtime](docs/semantic.md)

The container needs a volume writable by UID 10001 at /data. See [local container checks and resource limits](docs/containers.md) for both image targets.
