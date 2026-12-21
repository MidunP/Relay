# Round 2 pre-deployment audit

The scoring brief requires live functionality. Local evidence and sandbox writes establish behavior before hosting. They do not establish a competition score.

## Evidence by scoring area

| Area | Points | Checked | Remaining limit |
| --- | ---: | --- | --- |
| Discovery M1 | 10 | [Discovery note](discovery.md) covers users, current calling workflow, scope, holdout, mature RTO, re-attempt success, costs and incident response. | Confirm cohort denominators with the client. |
| TMS M2 | 15 | [Transport](../tms.py) and [resilience tests](../test_resilience.py) cover paging, 30/min per tenant, backoff, retries and lost acknowledgements. | The limiter is local to one process. Carrier quota covers reads and retries too. |
| Agent M3 | 20 | [Agent](../agent.py) handles four language modes, slot changes, address and landmark collection, prepaid, refusal, abuse, reminders and late replies. [Fresh results](fresh-evaluation.md) separate first runs from regression. | A third-party blind test is still valuable. The web channel requires opening the private chat link. |
| Write-back M4 | 15 | All five carrier actions observed through the two evaluation POST routes. See live evidence below. The [timeline](../server.py) distinguishes requested, acknowledged and uncertain writes. | Operators must reconcile ambiguous outcomes. A scheduled attempt does not establish delivery. |
| Desk M5 | 15 | Headless Edge checks covered six viewport widths, metrics, cost calculator, filters, mobile navigation, proposal edits, confirmation and STOP. Unit tests cover takeover, template replies and access boundaries. | Test the hosted login and customer link separately in fresh browser sessions. |
| Safety M6 | 10 | Contact-scoped STOP, no commercial offers, local inference, restricted transcript access, browser headers and request-log suppression. See boundaries below. | Enforce hosting controls before exposure. |
| Engineering | 15 | 97 unit tests, [Docker verification](containers.md), [load report](load.md), workflow, [architecture](../ARCHITECTURE.md), [setup](../README.md) and [reviewer guide](review.md). | Public deployment and CI on the submitted revision remain unverified. |
| G1 and G2 | Optional | 300/300 supplied replays on a fixed date, provisional rescue cost from operator spend, per-brand tone, language and action controls. | The supplied data overlaps development. Real incremental savings require a control group. |
| Bonus | Up to 30 | Serviceability checked against the carrier. Hindi and Tamil replies use native scripts. | No outbound voice. Bonus credit is at evaluator discretion. |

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

1. The repository is public and GitHub reports creation on 21 December 2026. At audit time all observed commits were dated 21 December. The organizer asks for work across five days. Keep genuine dated changes and verification records. Do not backdate history.
2. Publish the reviewed revision and verify the public branch and CI results. Use one always-on replica, private operator credentials, persistent storage and the CPU encoder target with its pinned weights. Keep credentials outside Git.
3. Verify a fresh browser session, protected operator login, customer chat, health, all five actions, an invalid PIN, STOP, restart and lost-response recovery against the hosted link. Share login details through the competition's private channel.
4. Submit the public repository and live URL by 27 December at 11:59 PM. Keep the service up through 31 January. Complete the mandatory 20-minute walkthrough in one sitting within 48 hours of receiving the invitation. Practice the [wrong-booking and week-one review](review.md).
