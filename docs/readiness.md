# Round 2 pre-deployment audit

The scoring brief requires live functionality. Local evidence and sandbox writes establish behavior before hosting. They do not establish a competition score.

## Evidence by scoring area

| Area | Points | Checked | Remaining limit |
| --- | ---: | --- | --- |
| Discovery M1 | 10 | [Discovery note](discovery.md) covers users, current calling workflow, scope, holdout, mature RTO, re-attempt success, costs and incident response. | Confirm cohort denominators with the client. |
| TMS M2 | 15 | [Transport](../tms.py), [server](../server.py), and [resilience tests](../test_resilience.py) cover paging, 30/min per tenant, backoff, retries, lost acknowledgements, and real-time `POST /api/webhooks/tms` with polling backstop. | The limiter is local to one process. Carrier quota covers reads and retries too. |
| Agent M3 | 20 | [Agent](../agent.py) handles four language modes, slot changes, address and landmark collection, prepaid, refusal, abuse, reminders and late replies. [Fresh results](fresh-evaluation.md) separate first runs from regression. | A third-party blind test is still valuable. The web channel requires opening the private chat link. |
| Write-back M4 | 15 | All five carrier actions observed through the two evaluation POST routes. See live evidence below. The [timeline](../server.py) distinguishes requested, acknowledged and uncertain writes. | Operators must reconcile ambiguous outcomes. A scheduled attempt does not establish delivery. |
| Desk M5 | 15 | Headless Chrome matrix covered `1440×900`, `1920×1080`, `1200×800`, and `390×844` in Light (default) and Dark modes across global bucket filtering (`Needs you`, `Waiting`, `In chat`, `Rescued`, `Closed`), 56px dispatch rows, connected Rescue Track with IST times & next-step text, Waiting SLA action dock, Voice IVR dialog, Analytics funnel, `Cmd/Ctrl+K`, `↑`/`↓`/`Enter`/`Esc`, Take over, `STOP`, and all 4 customer chat languages (`0` contrast fails, `0` mobile targets `<44px`, `0` overflow). Live Azure desk verified at `2,000` sandbox NDRs with documented reviewer login (`ops`). | Monitor live uptime through 31 Jan 2027. |
| Safety M6 | 10 | Contact-scoped STOP (blocks chat + voice), no commercial offers, local inference, restricted transcript access, browser headers and request-log suppression. See boundaries below. | Enforce hosting controls before exposure. |
| Engineering | 15 | 111 unit tests, green GitHub Actions CI, [Docker verification](containers.md), [load report](load.md), [deployment log](deployment.md), [architecture](../ARCHITECTURE.md), [setup](../README.md), [reviewer guide](review.md), and daily online SQLite backups (`4.6 MB` verified). | Keep Azure budget alert active through 31 Jan 2027. |
| G1 and G2 | Optional | 300/300 supplied replays on a fixed date, provisional rescue cost from operator spend, per-brand tone, language and action controls. | The supplied data overlaps development. Real incremental savings require a control group. |
| Bonus | Up to 30 | All 3 bonus features implemented and tested: outbound voice call IVR for non-responders ([voice.py](../voice.py), Twilio TwiML + browser simulator), carrier PIN serviceability check, and native Hindi/Tamil script replies. | Live carrier dialing requires optional Twilio credentials; simulated IVR runs end-to-end with real TMS write-backs without external accounts. |

## Live evidence

A local HTTP server used disposable sandbox tenants. No live customer channel was connected. The exact evaluator routes were enabled with ENABLE_EVAL=1. Four concurrent booking confirmations plus a discarded successful response produced two identical attempts, one booking on the requested date and slot, and one reply. Payment, confirmed return and opt-out each produced one matching timeline event. STOP and the subsequent message produced no reply.

The first address test supplied a PIN that the carrier classified as unserviceable. No address update occurred. A separate run verified both PIN classifications, retained the street and landmark and recorded a single address update after correction and confirmation. This exposed an overly broad follow-up prompt. The revised agent requests only the missing PIN or landmark. The prompt revision was verified locally.

## Access and data boundaries

- Customer links and evaluation IDs grant access by possession. Share privately. The desk requires the ops login when OPS_PASSWORD is set. The evaluator routes are intentionally callable without desk credentials when enabled. Use a dedicated sandbox tenant and disable evaluation outside the judging window.
- Operator and chat pages disallow framing. The inline chat script uses a response-specific nonce. Cross-site browser POSTs are refused. JSON size and message length are bounded. The customer feed excludes internal events.
- Carrier credentials remain in process memory for active tenant work. The transport uses fingerprints for scheduling, expires idle schedule entries and marks Authorization as non-forwardable on redirects. No raw carrier key is written to SQLite.
- No hosted LLM receives messages. The optional local encoder skips common identifiers. That filter is heuristic. Raw customer text and address corrections remain in the private operational database. Application request logging is disabled. Configure TLS, encrypted persistent storage, retention and deletion, redacted proxy paths, no request-body capture and rate limits for public routes. Avoid real customer data in this pilot.
- A redacted offline Gitleaks scan covered all 24 reachable commits before this audit commit. It reported no matches. Pattern scanning cannot prove absence of every credential.

## Submission gates

1. The repository is public (`https://github.com/MidunP/Relay`, created 21 Dec 2026) with dated commits across 21, 23, and 24 Dec 2026. Keep genuine dated updates through submission.
2. Live HTTPS deployment is running at `https://relay-ndr.indiasouthcentral.cloudapp.azure.com` (`/healthz` `200`, `simulation: False`, `semantic_enabled: True`, `2,000` live sandbox NDRs, daily `4.6 MB` SQLite backups, 5/5 post-redeploy live probes passed on 24 Dec 2026; see [deployment log](deployment.md)).
3. Sandbox reviewer login (`ops` / `Dellivery-NDR-2026`) is documented in `README.md` for incognito evaluation (synthetic sandbox data only). Run one quick incognito browser walkthrough before submitting.
4. Submit the public repository and live URL by 26 Dec 2026 (buffer before the 27 Dec 2026 11:59 PM dashboard close). Keep the service up through 31 Jan 2027. Complete the mandatory 20-minute walkthrough in one sitting within 48 hours of receiving the invitation. Practice the [wrong-booking and week-one review](review.md).
