# Round 2 pre-deployment audit

The scoring brief requires live functionality. Local evidence and sandbox writes establish behavior before hosting. They do not establish a competition score.

## Evidence by scoring area

| Area | Points | Checked | Remaining limit |
| --- | ---: | --- | --- |
| Discovery M1 | 10 | [Discovery note](discovery.md) covers users, current calling workflow, scope, holdout, mature RTO, re-attempt success, costs and incident response. | Confirm cohort denominators with the client. |
| TMS M2 | 15 | [Transport](../tms.py), [server](../server.py), and [resilience tests](../test_resilience.py) cover paging, 30/min per tenant, backoff, retries, lost acknowledgements, and real-time `POST /api/webhooks/tms` with polling backstop. | The limiter is local to one process. Carrier quota covers reads and retries too. |
| Agent M3 | 20 | [Agent](../agent.py) handles four language modes, slot changes, address and landmark collection, prepaid, refusal, abuse, reminders and late replies. [Fresh results](fresh-evaluation.md) separate first runs from regression. | A third-party blind test is still valuable. The web channel requires opening the private chat link. |
| Write-back M4 | 15 | All five carrier actions observed through the two evaluation POST routes. See live evidence below. The [timeline](../server.py) distinguishes requested, acknowledged and uncertain writes. | Operators must reconcile ambiguous outcomes. A scheduled attempt does not establish delivery. |
| Desk M5 | 15 | Headless Chrome matrix covered `1440×900` and `390×844` in both system light and dark modes across Rescue Track, 4-group queue mini-tracks, Analytics funnel, `Cmd/Ctrl+K`, Take over, `STOP`, and all 4 customer chat languages with localized success cards (`0` contrast fails, `0` mobile touch targets `<44px`, `0` overflow). Unit tests cover takeover, template replies, priority sorting, and access boundaries. | Redeploy latest revision (`main`) to Azure and test hosted login + customer link in a fresh incognito session. |
| Safety M6 | 10 | Contact-scoped STOP, no commercial offers, local inference, restricted transcript access, browser headers and request-log suppression. See boundaries below. | Enforce hosting controls before exposure. |
| Engineering | 15 | 110 unit tests, [Docker verification](containers.md), [load report](load.md), [deployment log](deployment.md), workflow, [architecture](../ARCHITECTURE.md), [setup](../README.md) and [reviewer guide](review.md). | Sync hosted Azure container to latest `main` and wire dedicated dashboard `TMS_KEY`. |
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
2. Live HTTPS deployment is running at `https://relay-ndr.indiasouthcentral.cloudapp.azure.com` (`/healthz` `200`, `/api/list` `401`, all 5 TMS actions verified on 23 Dec 2026; see [deployment log](deployment.md)). Pull latest `main` and wire the dedicated dashboard `TMS_KEY` on the VM before final QA.
3. Verify a fresh incognito session, protected operator login (`ops`), customer chat, health, all five actions, an invalid PIN, STOP, restart, and daily SQLite backups against the hosted link. Share login details outside Git.
4. Submit the public repository and live URL by 26 Dec 2026 (buffer before the 27 Dec 2026 11:59 PM dashboard close). Keep the service up through 31 Jan 2027. Complete the mandatory 20-minute walkthrough in one sitting within 48 hours of receiving the invitation. Practice the [wrong-booking and week-one review](review.md).
