# Relay — Dellivery NDR Rescue

Relay helps Dellivery rescue failed cash-on-delivery shipments before they turn into costly returns (RTO). It reaches customers on a WhatsApp-style mobile web chat in English, Hinglish, Hindi, and Tamil, confirms a concrete delivery update, and writes the acknowledged outcome back to the TMS while keeping the Gurugram ops desk in full control.

- **Live Deployment (HTTPS):** https://relay-ndr.indiasouthcentral.cloudapp.azure.com
- **Health Check:** https://relay-ndr.indiasouthcentral.cloudapp.azure.com/healthz (`{"status": "ok"}`)

[Ops Rescue Desk (Light)](previews/rescue-desk.png) · [Ops Rescue Desk (Dark)](previews/rescue-desk-dark.png) · [WhatsApp-Style Customer Chat](previews/customer-chat.png)

---

## Run Locally

Requires Python 3.11+. No external packages or API keys are needed to run the core server.

```bash
python server.py
```

Open `http://127.0.0.1:8080`. On a fresh database, Relay seeds 50 realistic shipments across six scenarios so you can immediately try the queue, analytics tab, and simulator:

1. Pick an active shipment (e.g., **Wakefit**) and click **Customer chat ↗** to open the WhatsApp-style customer chat in another tab.
2. Reply with something like `kal shaam` or use the built-in **Choose delivery slot** picker, check the proposed date, and confirm with `haan` / `Yes`.
3. Try an **Address issue** shipment using the structured **Update delivery address** sheet (invalid PINs are rejected before writing).
4. Try **Take over** on a `Needs review` shipment, send an approved desk reply, and test immediate `STOP` opt-out.
5. Open the **Analytics** tab to inspect binned trends, status/reason breakdowns, and the ₹10 cost-per-rescue threshold calculator.

---

## Configuration

Copy `.env.example` or set environment variables directly before starting the server (no `.env` loader is bundled):

| Variable | Default | Purpose |
| --- | --- | --- |
| `PORT` | `8080` | HTTP listen port |
| `DB` | `relay.db` | SQLite database path (`/data/relay.db` in Docker) |
| `TMS_KEY` | *(blank)* | Dellivery TMS sandbox Bearer key. Leave blank for local simulation |
| `OPS_PASSWORD` | *(blank)* | Enables HTTP Basic Auth (`username: ops`) and binds `0.0.0.0` |
| `ENABLE_EVAL` | `0` | Set to `1` to enable the `/api/eval/*` competition hooks |
| `BRAND_CONFIG` | `brands.json` | Path to per-brand tone, language, and action policy config |
| `RELAY_ENCODER_PATH` | *(blank)* | Optional local directory for the offline multilingual sentence encoder (`/model` in Docker) |

---

## Test Logins & Evaluator Access

- **Local Demo (`http://127.0.0.1:8080`):** No login required when `OPS_PASSWORD` is unset.
- **Hosted Ops Desk (`https://relay-ndr.indiasouthcentral.cloudapp.azure.com`):** Protected by HTTP Basic Auth (`username: ops`, password kept privately in `.env` on the VM and shared via the reviewer channel outside Git). Unauthenticated requests return `401`.
- **Evaluator Hooks (`ENABLE_EVAL=1`):** Both required JSON POST routes are live over HTTPS and isolate each evaluator tenant by its own `tms_api_key`:
  ```text
  POST /api/eval/conversations                 {"awb": "...", "tms_api_key": "..."}
  POST /api/eval/conversations/{id}/messages   {"text": "Tomorrow morning"}
  ```
  The first route returns `conversation_id` and opening `messages`. The second waits for any TMS write-back and returns `messages` (`[]` on `STOP` and any message after opt-out).
- **Private Customer Chat (`/chat/{token}`):** Every conversation gets a 32-char random capability token separate from its internal ID. Keep customer links private.

---

## Feature Status

| Area | Status | Notes & Limits |
| --- | --- | --- |
| **Live Hosting** | Working | Running on Azure behind Caddy automatic HTTPS (`response_header_timeout 180s`, 8 KB body limit, no access/body logging, persistent `/data` SQLite volume) |
| **TMS Integration** | Working | Cursor pagination, 30 req/min per-key pacing, `Retry-After` + exponential backoff on 5xx, persisted `Idempotency-Key` recovery across restarts |
| **Customer Chat UI** | Working | Mobile-first WhatsApp-style chat (`chat.html`), verified header, delivery ticks, IST past-slot guard in date picker, structured Address Update sheet, localized notices, clear review-state banner |
| **Ops Rescue Desk** | Working | Priority/recency sorted queue, 44 px live KPI ribbon, full-page Analytics tab with binned bars and ₹10 cost calculator, clearly separated simulator vs. operator takeover, timeline inspector |
| **Multilingual Agent** | Working | English, Hinglish, Hindi, and Tamil; explicit confirmation before every write; PIN serviceability check; one 30 min reminder + 60 min escalation; late-reply handling; immediate contact-scoped `STOP`; no discount/refund promises |
| **Brand Policies** | Working | Per-brand greeting tone, allowed languages, and allowed actions in `brands.json` (`STOP` always overrides policy) |
| **Local AI** | Working | Character-trigram nearest-neighbour classifier + optional offline multilingual encoder (`paraphrase-multilingual-mpnet-base-v2`). Zero third-party LLM calls at runtime |
| **Out of Scope** | Excluded | Outbound WhatsApp Business API delivery, voice calls, payment gateway processing, and unattended edits to confirmed bookings |

---

## Brand Configuration

Edit `brands.json` (or point `BRAND_CONFIG` at a custom JSON file) and restart:
- **Tone:** `neutral`, `warm`, or `formal`
- **Languages:** any subset of `en`, `hinglish`, `hi`, `ta` (first entry is the handoff fallback)
- **Actions:** any subset of `reattempt`, `address_update`, `prepaid`, `rto`

Disallowed actions escalate cleanly to desk review. `STOP` always takes priority.

---

## Testing & Live Verification

Run the full local suite:

```bash
python -m unittest -v
python challenge.py
python audit.py
python benchmark.py
python load_check.py --clients 32 --chats 96
node --check desk.js
python evaluate.py /path/to/sample_conversations.jsonl
```

Local regression results: **99/99 unit tests**, **64/64** challenge scripts, **100%** wording/variant audit, and **300/300** pilot sample replay (with exact first-turn matches excluded during lookup).

### Live Azure HTTPS Checks (23 Dec)

Verified end-to-end against `https://relay-ndr.indiasouthcentral.cloudapp.azure.com` using disposable TMS sandbox tenants:

| Check | Result |
| --- | --- |
| `GET /healthz` | `200 {"status": "ok"}` over valid TLS |
| `GET /api/list` (no auth) | `401` Basic Auth challenge; HTTP port 80 redirects `308` → HTTPS |
| `REATTEMPT_SCHEDULED` | Proposed `2026-12-24 evening` → confirmed → recorded in TMS timeline |
| `ADDRESS_UPDATED` | Rejected `99999`, verified serviceable PIN `500090` → confirmed → `ADDRESS_UPDATED` in TMS timeline |
| `PAYMENT_LINK_SENT` | Confirmed prepaid switch → `PREPAID_PENDING` |
| `RTO_CONFIRMED` | Confirmed customer refusal → `RTO_CONFIRMED` in TMS timeline |
| `CUSTOMER_OPTED_OUT` | `STOP` and follow-up returned `[]` replies; `CUSTOMER_OPTED_OUT` in TMS timeline |

---

## AI Usage Log

- **Where AI tools helped:** I used AI coding tools during the build window to speed up initial scaffolding (Python stdlib server, TMS retry/idempotency layer, test harnesses), run automated browser audits across viewports, and iterate on edge-case regex/date parsing and CSS refactors.
- **What I reviewed, changed, and fixed:** I audited the full codebase and UI in headless Chrome across 30+ viewports and live customer flows, caught real UX and logic bugs (time picker allowing already-passed same-day slots, raw ISO strings leaking into customer chat bubbles, silent `ops` review state, English-only notices on Hindi/Tamil chats, low contrast on disabled buttons, bloated CSS burying the queue behind a 242 px banner, and clock-prefix/family-refusal misses), and reworked both `chat.html` and the Ops Rescue Desk from scratch.
- **Where I intentionally avoided AI:** At runtime, no customer phone numbers, addresses, or messages are sent to any hosted LLM API. All inference stays deterministic/local (trigram search + optional offline multilingual encoder) to respect Dellivery's legal and cost constraints.

---

## Documentation

- [Architecture & Data Model](ARCHITECTURE.md)
- [Discovery & Pilot Metrics](docs/discovery.md)
- [Three-Minute Reviewer Guide](docs/review.md)
- [Reliability & Recovery Tests](docs/reliability.md)
- [Offline Multilingual AI Notes](docs/semantic.md)
- [Generalization & Performance](docs/generalization.md)
- [Cold Evaluation Notes](docs/fresh-evaluation.md)
- [Load & Container Checks](docs/load.md) · [Containers](docs/containers.md)
