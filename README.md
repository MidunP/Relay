# Relay • Dellivery NDR Rescue

Relay opens a WhatsApp-style multilingual delivery chat, confirms concrete delivery changes with the customer, and writes the acknowledged outcome back to Dellivery's TMS. Operators monitor conversations, review timelines, and take over from the Rescue Desk.

**Live deployment (Azure HTTPS):** https://relay-ndr.indiasouthcentral.cloudapp.azure.com  
**Health check:** https://relay-ndr.indiasouthcentral.cloudapp.azure.com/healthz (`{"status": "ok"}`)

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

Deploy Dockerfile as one always-on instance with persistent `/data`, `PORT`, `OPS_PASSWORD`, `ENABLE_EVAL=1`, and a dedicated sandbox `TMS_KEY`. The live Azure instance runs behind Caddy automatic HTTPS (`response_header_timeout 180s`, request body capped at 8 KB, access/error body logging disabled) with persistent volume `relay-records` and the local multilingual encoder mounted read-only at `/model`.

## Test logins and evaluator access

- **Local demo:** `python server.py` runs on `http://127.0.0.1:8080` with no login required and 50 seeded shipments.
- **Hosted ops dashboard (`https://relay-ndr.indiasouthcentral.cloudapp.azure.com`):** Protected with HTTP Basic Auth (`username: ops`, password stored privately on the host in `.env` and shared with reviewers outside Git). Unauthenticated requests return `401`.
- **Evaluator hooks (`ENABLE_EVAL=1`):** `POST /api/eval/conversations` and `POST /api/eval/conversations/{id}/messages` are live over HTTPS and accept the evaluator's own `tms_api_key` isolated by tenant fingerprint.
- **Customer chat (`/chat/{token}`):** Each conversation generates a private 32-char capability token with WhatsApp-style mobile chat, slot picker (blocking past IST windows), and structured address update sheet.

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
| Live hosting | Deployed on Azure behind Caddy HTTPS (`https://relay-ndr.indiasouthcentral.cloudapp.azure.com`). `GET /healthz` returns `200 {"status": "ok"}`; unauthenticated `/api/list` returns `401`; HTTP port 80 redirects `308` to HTTPS. |
| Reviewer access | Run locally without credentials. Hosted dashboard requires username `ops` and `OPS_PASSWORD`. Evaluator hooks (`ENABLE_EVAL=1`) are live and verified over HTTPS. |
| Health | `GET /healthz` verifies the SQLite queue store without exposing conversation data. |
| Customer chat | WhatsApp-style mobile web chat (`chat.html`) with verified header, delivery ticks, localized EN/Hinglish/Hindi/Tamil notices, IST-aware delivery slot picker (blocks past slots), structured address update sheet, and clear review-state banner. |
| Delivery changes | Proposed dates and slots require confirmation. Explicit AM/PM times suggest broad windows. Corrections after acknowledgement route to desk review. |
| Customer care | Four language modes, one reminder at 30 min, desk escalation at 60 min, late replies after timeout, template takeover, immediate STOP opt-out, and restrictions on commercial promises. |
| Carrier | Polling, paginated reads, 30 req/min per-key gate, `Retry-After` handling, and idempotent write recovery. Live HTTPS eval tests verified all 5 TMS actions on 23 Dec. Live dashboard `TMS_KEY` wiring is the next step. |
| AI | Local character-trigram classifier plus offline multilingual sentence encoder (`paraphrase-multilingual-mpnet-base-v2`, mounted at `/model`). No hosted LLM or third-party customer prompts. |
| Excluded | Outbound WhatsApp Business API delivery, voice calls, payment collection, and unattended edits to already-confirmed bookings. |

## AI usage log

- **21 Dec (Initial build & hardening — Codex):** Used OpenAI Codex to scaffold the Python stdlib service, TMS transport, rule/trigram classifier, optional offline multilingual encoder, ops desk, tests, and docs. Reviewed, ran 97 unit tests, and tested against the TMS sandbox.
- **22–23 Dec (Audit, Azure HTTPS deploy & Customer Chat rework — Antigravity + manual review):** Audited the codebase and UI across 30 headless Chrome viewports/states, caught UX/a11y defects, deployed the hybrid container behind Caddy HTTPS on Azure, verified all 5 TMS write-back actions over live HTTPS, and reworked `chat.html` into a WhatsApp-style mobile chat with zero contrast/target/heading failures.
- **24 Dec (Ops Rescue Desk rework, full-page Analytics & edge-case fixes — Antigravity + manual review):** Rebuilt `index.html`, `desk.css`, and `desk.js` from scratch — replacing 1,903 lines of layered CSS with a clean ~590-line design system aligned with `chat.html`, collapsing the 242px KPI banner into a 44px ribbon (+79% chat transcript height, 9–11 visible rows), converting `Analytics` into a full-page tab with binned bars and a ₹10 finance-threshold cost readout, adding priority/recency queue sorting in `queue_store.py`, clearly separating Demo Simulator vs. Operator Takeover, and fixing clock-prefix (`after 6pm`) and family-refusal edge cases with regression tests (`99/99` passing).
- **Where AI was intentionally not used at runtime:** No customer phone numbers, addresses, or chat messages are ever sent to third-party LLM APIs. All runtime inference stays local/deterministic to honour Dellivery's legal constraint.

## Live HTTPS sandbox verification (23 Dec)

All five TMS write-back actions were verified end-to-end against `https://relay-ndr.indiasouthcentral.cloudapp.azure.com/api/eval/conversations` using disposable sandbox tenants:

| Live HTTPS check | Verified result |
| --- | --- |
| `GET /healthz` | `200 {"status": "ok"}` over valid TLS |
| `GET /api/list` (no auth) | `401` Basic Auth challenge |
| `REATTEMPT_SCHEDULED` | Proposed `2026-12-24 evening` → confirmed → recorded in TMS timeline |
| `ADDRESS_UPDATED` | Rejected `99999`, accepted serviceable PIN `500090` → confirmed → `ADDRESS_UPDATED` in TMS timeline |
| `PAYMENT_LINK_SENT` | Proposed prepaid link → confirmed → `Payment link requested. Payment is pending.` |
| `RTO_CONFIRMED` | Customer refused order → confirmed → `RTO_CONFIRMED` recorded |
| `CUSTOMER_OPTED_OUT` | `STOP` and follow-up message returned `[]` replies; `CUSTOMER_OPTED_OUT` in TMS timeline |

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
