# Relay: NDR Rescue for Dellivery

**Failed COD deliveries turn into costly returns (RTO). Relay rescues them over chat.** It confirms a new delivery plan with the customer in English, Hinglish, Hindi or Tamil, writes it to the TMS, and keeps the ops desk in control.

[Live demo](https://relay-ndr.indiasouthcentral.cloudapp.azure.com) (ops login required) · [3-minute reviewer guide](docs/review.md) · [Health](https://relay-ndr.indiasouthcentral.cloudapp.azure.com/healthz)

![Ops Rescue Desk](previews/rescue-desk.png)

[Analytics preview](previews/analytics.png) · [Customer chat preview](previews/customer-chat.png)

## How it works

```mermaid
flowchart LR
  C[Customer chat] <--> S[Relay server]
  O[Ops Rescue Desk] <--> S
  S <--> D[(SQLite)]
  S <--> T[Dellivery TMS]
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
4. Click **Take over** on a `Needs review` case, send an approved reply, test `STOP`, and switch to **Analytics** in the sidebar to check trends and the ₹10 cost guardrail.

**Configuration & access:** See `.env.example` and [docs/deployment.md](docs/deployment.md) for all environment variables, Docker setup, optional encoder installation, and evaluator hooks (`/api/eval/conversations`). Local demo mode needs no password. The hosted desk uses HTTP Basic Auth (`username: ops`; password kept privately in `.env` on the host and shared through the reviewer channel outside Git).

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
| **TMS integration** | Working | Cursor pagination, 30 req/min per-key pacing, `Retry-After` backoff, and idempotent write recovery. |
| **Customer chat** | Working | Mobile-first web chat (`chat.html`) with system light/dark mode, localized success card, IST past-slot guard, and structured address sheet. |
| **Ops Rescue Desk** | Working | Activity-driven Rescue Track, 4-group queue with mini-tracks, Analytics funnel & ₹10 cost calculator, `Cmd/Ctrl+K` search, system light/dark mode. |
| **Multilingual agent** | Working | English, Hinglish, Hindi and Tamil; explicit confirmation before writes; PIN checks; 30m reminder / 60m escalation. |
| **Safety & policy** | Working | Contact-scoped `STOP`, zero discount/refund promises, per-brand rules (`brands.json`), no third-party AI calls. |
| **Out of scope** | Excluded | Outbound WhatsApp Business API delivery, voice calls, payment collection, and unattended edits to confirmed bookings. |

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
| Unit tests | 100/100 | Local suite (`test_*.py`) |
| Challenge scripts | 64/64 | Self-authored synthetic dialogues across 4 language modes |
| Pilot replay | 300/300 | Official pilot pack samples, exact first-turn matches excluded (regression coverage only) |
| Unseen live probes | 4/5 *(pre-fix)* | 5 brand-new adversarial dialogues run live on Azure HTTPS on 24 Dec 2026, not used for tuning |

**Unseen failure caught & fixed (24 Dec 2026):** In the 5 live unseen probes, Hindi refusal (`RTO_CONFIRMED`), Tamil reschedule (`REATTEMPT_SCHEDULED`), conflicting multi-intent, and prompt-injection discount refusal all passed with zero unsafe writes. One noisy Hinglish confirmation (`"yaar kal shaam bhej dena"` → `"haan bhai theek hai"`) missed exact confirmation matching, and the English prompt-injection refusal replied in Hindi on a `hi`-default shipment. Both were fixed locally in `signals.py` and `agent.py` with regression tests (`test_conversations.py`) ready for the next Azure container rebuild. See [docs/deployment.md](docs/deployment.md#24-dec-2026--unseen-adversarial-live-probes-45-passed).

**Local performance (`benchmark.py`):** 22.4 µs median intent lookup, 188 µs median turn, 1.35–5.99 ms across 2,000 indexed SQLite rows.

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
