# Relay: NDR Rescue for Dellivery

**Failed COD deliveries turn into costly returns (RTO). Relay rescues them over chat.** It confirms a new delivery plan with the customer in English, Hinglish, Hindi or Tamil, writes it to the TMS, and keeps the ops desk in control.

[Live demo](https://relay-ndr.indiasouthcentral.cloudapp.azure.com) (sandbox login: `ops` / `Dellivery-NDR-2026`) · [3-minute reviewer guide](docs/review.md) · [Health](https://relay-ndr.indiasouthcentral.cloudapp.azure.com/healthz)

![Ops Rescue Desk](previews/rescue-desk.png)

[Analytics preview](previews/analytics.png) · [Customer chat preview](previews/customer-chat.png)

## How it works

```mermaid
flowchart LR
  C[Customer chat / Voice IVR] <--> S[Relay server]
  O[Ops Rescue Desk] <--> S
  S <--> D[(SQLite)]
  T[Dellivery TMS] -->|webhook + poll| S
  S -->|idempotent write-back| T
  S --> A[Local intent matching]
```

Every TMS write needs explicit customer confirmation. `STOP` opts out immediately.

## Try it locally

```bash
git clone https://github.com/MidunP/Relay.git
cd Relay
python server.py   # Python 3.11+, open http://127.0.0.1:8080
```

No external packages or API keys are required. On a fresh database, Relay seeds 50 synthetic shipments so you can test the full workflow right away:

1. Pick an active shipment (e.g. **Wakefit**) and click **Customer chat ↗** to open the private customer view in another tab.
2. Reply with `kal shaam` or use **Choose delivery slot**, inspect the proposed date, and confirm with `haan` / `Yes`.
3. Open an **Address issue** shipment (**Plum**) and try **Update delivery address** (unserviceable or malformed PINs are rejected before writing).
4. Click **Voice call** on any open or non-responder shipment to hear the localized IVR script, inspect the generated Twilio TwiML XML, and test DTMF keypad rescue (writes straight to the TMS timeline).
5. Click **Take over** on a `Needs review` case, send an approved reply, test `STOP`, and switch to **Analytics** in the sidebar to check trends, the Rescue funnel, and the ₹10 cost guardrail.

**Test logins & configuration:** Local demo mode needs no password. On the live Azure sandbox (`2,000` synthetic Dellivery TMS NDRs, zero real customer PII), sign into the Ops Desk in Incognito with username `ops` and password `Dellivery-NDR-2026` (the `/healthz`, `/chat/{token}`, and `/api/eval/*` endpoints require no desk login). See `.env.example` and [docs/deployment.md](docs/deployment.md) for all environment variables, Docker setup, optional encoder installation, and evaluator hooks.

### Optional multilingual encoder

To enable the local semantic fallback (`paraphrase-multilingual-mpnet-base-v2`) instead of rules + trigrams alone:

```bash
pip install --index-url https://download.pytorch.org/whl/cpu torch==2.16.0
pip install -r requirements-semantic.txt
RELAY_ENCODER_PATH=/path/to/local/model python server.py
```

## Feature status

| Area | Status | Summary |
| --- | --- | --- |
| **Live hosting** | Working | Deployed on Azure behind Caddy HTTPS with persistent `/data` SQLite volume ([live checks](docs/deployment.md#live-https-verification-log)). |
| **TMS integration** | Working | Real-time `POST /api/webhooks/tms` receiver (auto-registered when `PUBLIC_URL` is set) + 5-min cursor-paginated polling backstop, 30 req/min per-key pacing, `Retry-After` backoff, and idempotent write recovery. |
| **Customer chat** | Working | Mobile-first web chat (`chat.html`) with system light/dark mode, localized success card, IST past-slot guard, and structured address sheet. |
| **Outbound voice IVR** | Working | Localized 4-language Twilio TwiML + interactive browser IVR fallback (`voice.py`) for non-responders, brand-policy aware, writes DTMF outcomes to TMS and respects `STOP`. |
| **Ops Rescue Desk** | Working | Dispatch Control Desk with global bucket filters (`Needs you`, `Waiting`, `In chat`, `Rescued`, `Closed`), 56px queue rows, connected Rescue Track with IST timestamps & next-step text, Waiting SLA action dock, Voice IVR launcher, Analytics funnel & ₹10 cost calculator, `Cmd/Ctrl+K` search, and Light/Dark toggle. |
| **Multilingual agent** | Working | English, Hinglish, Hindi and Tamil (+ Tanglish resilience); explicit confirmation before writes; PIN serviceability checks; 30m reminder / 60m escalation + voice fallback queue. |
| **Safety & policy** | Working | Contact-scoped `STOP` (blocks chat + voice), zero discount/refund promises, per-brand rules (`brands.json`), no third-party AI calls. |
| **Out of scope** | Excluded | Outbound WhatsApp Business API delivery, payment collection, and unattended edits to confirmed bookings. |

## Testing

```bash
python -m unittest -v
python challenge.py
python audit.py
python benchmark.py
node --check desk.js
python evaluate.py /path/to/sample_conversations.jsonl
```

| Check | Result | Data |
| --- | --- | --- |
| Unit tests | 111/111 | Local suite (`test_*.py`, including global queue buckets, webhook & voice IVR tests) |
| Challenge scripts | 64/64 | Self-authored synthetic dialogues across 4 language modes |
| Cold evaluation | 117/117 | `fresh_eval.py` (`docs/fresh-cases.txt`, `0` unsafe writes) |
| Pilot replay | 300/300 | Official pilot pack samples, exact first-turn matches excluded (regression coverage only) |
| Unseen live probes | 4/5 initial → **5/5** post-fix | Brand-new adversarial Hinglish/Tanglish/Hindi/Tamil dialogues run live on Azure HTTPS (24 Dec 2026) |

**Unseen failure caught, fixed & re-verified live (24 Dec 2026):** In the initial 5 live unseen probes, Hindi refusal (`RTO_CONFIRMED`), Tamil reschedule (`REATTEMPT_SCHEDULED`), conflicting multi-intent, and prompt-injection discount refusal passed with zero unsafe writes, while one noisy Hinglish confirmation (`"yaar kal shaam bhej dena"` → `"haan bhai theek hai"`) missed exact matching and the English prompt-injection refusal replied in Hindi on a `hi`-default shipment. Both—plus Tanglish refusals, UPI phrasing, opt-outs, and alternate slot corrections—were fixed in `signals.py`, `scheduling.py`, and `agent.py`, redeployed to Azure, and re-verified **5/5 live over HTTPS** against fresh sandbox AWBs. See [docs/deployment.md](docs/deployment.md#24-dec-2026--redeployed-live-verification-55-passed).

**Local performance (`benchmark.py`):** 26.0 µs median intent lookup, 118 µs median start+turn, 1.31–5.23 ms across 2,000 indexed SQLite rows.

## Limitations

- **Provisional vs. real rescues:** A confirmed re-attempt or address update does not prove final delivery; true lift requires carrier delivery scans and a randomized control group ([docs/discovery.md](docs/discovery.md)).
- **Single-process SQLite store:** One process owns the DB lock and per-key rate gate; horizontal scaling needs Postgres, a transactional outbox, and shared rate limiting.
- **In-memory evaluator keys:** Evaluator API keys are never persisted to disk, so background retry recovery for an eval conversation requires a fresh start call after a process restart.
- **Web channel only:** Customers must open a private link; outbound WhatsApp templates and delivery receipts are not wired.
- **Template takeover:** Desk operators send brand-approved templates rather than arbitrary free-form messages.

## AI usage log

- **Where AI helped:** Used AI coding tools during the build sprint to scaffold the Python stdlib server, TMS retry/idempotency layer, test harnesses, browser audits, and UI refactors.
- **What I checked and changed:** Audited the live system and UI across 30+ headless Chrome states and live HTTPS sandbox calls, caught real defects (expired same-day picker slots, raw ISO strings in customer bubbles, silent review state, untranslated notices, contrast/touch-target gaps, bloated layered CSS, and noisy-phrasing misses), and reworked both the Rescue Desk and customer chat into a single clean interface.
- **Where I kept AI out:** No customer phone numbers, addresses, or chat messages are sent to hosted LLM APIs at runtime. All runtime inference stays local and deterministic to honour Dellivery's legal and cost constraints.

## Docs

- [Architecture & SQLite data model](ARCHITECTURE.md)
- [Deployment, `.env` reference, evaluator hooks & live checks](docs/deployment.md)
- [Discovery & pilot measurement plan](docs/discovery.md)
- [Three-minute reviewer guide](docs/review.md)
- [Reliability & fault-recovery checks](docs/reliability.md)
- [Offline multilingual encoder notes](docs/semantic.md)
- [Generalization & cold evaluation](docs/generalization.md) · [Cold suites](docs/fresh-evaluation.md)
- [Load tests](docs/load.md) · [Container checks](docs/containers.md) · [Pre-submission checklist](docs/readiness.md)
