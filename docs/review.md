# Reviewer guide

Run from the repository root with Python 3.11 or later. No API keys are needed for the local walkthrough. Use a dedicated competition tenant for real writes.

## Three-minute demo

1. Run `python server.py`, then open [the desk](http://127.0.0.1:8080). Check the mode in the upper-right corner. Choose **New demo case** for a fresh AWB. Clear the search field to return to all shipments.
2. Choose **Missed delivery**. Open the customer chat in another tab. Send “tomorrow morning” or “day after tomorrow morning” if tomorrow is Sunday. Check the proposed date, then send “evening”. The proposal should change without a write. Send “yes”. Activity should show one request and one simulated acknowledgement. The desk refreshes every five seconds.
3. Choose **Address issue**. Send “Flat 7, Lake Road, near City Bank, 40001”. The agent should ask for a valid six-digit PIN. Send “400001”, verify the complete address and confirm. In demo mode the PIN check only validates format and a nonzero first digit. Sandbox mode queries the TMS.
4. Choose **Restricted prepaid** and send “Pay online”. The policy panel excludes prepaid. Expect desk review. Take over, send a template and reply from the separate customer tab. Send STOP there. No further replies should appear.
5. Run `python -m unittest -v`. For regression scoring, extract the [official pilot pack](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832543967-dellivery_pack_v1.zip) outside this repository. Run `python evaluate.py /path/to/sample_conversations.jsonl`.

## Evidence by requirement

| Requirement | Where to look | What to verify |
| --- | --- | --- |
| M1 Discovery | [Discovery](discovery.md) | Baselines, denominators, proposed holdout and rollout limits |
| M2 Integration | [Transport](../tms.py), [server](../server.py) | Per-key gate, cursor traversal, Retry-After, stable write key |
| M3 Conversation | [Agent](../agent.py), [schedule](../scheduling.py) | Language, proposals, corrections, serviceability, reminder and escalation |
| M4 Timeline | server adapter, recover and desk Activity | Persist before sending, commit after acknowledgement, replay unchanged payload |
| M5 Operations | [Desk](../desk.js), [chat](../chat.html) | Search, filters, ownership, templates and provisional metrics |
| M6 Safety | agent turn and server Handler | STOP precedes takeover and policy checks. No external inference or application request logging |
| G1 Evaluation | [Replay](../evaluate.py), desk calculator | Per-action and language results, user-supplied spend |
| G2 Brand settings | [Config](../brands.json), [policy checks](../policies.py) | Tone, language fallback, allowed actions, opt-out exception |
| Bonus | agent phrases and server adapter | Hindi and Tamil script, sandbox PIN serviceability |

## What to inspect under failure

The lost-response test raises a timeout after recording the first request key. It checks that the retry retains that key. The recovery test reads a pending intent back from SQLite, replays it and verifies that a second recovery pass makes no call. These are simulated faults. For the live sandbox inspect GET /v1/shipments/{awb} with the same tenant credentials. Compare event counts before and after the test. A payment link is pending payment. An address change is not proof of delivery.

The evaluator routes require ENABLE_EVAL=1. Only use the sandbox over HTTPS when deployed. The evaluator tenant is distinct from the visible queue unless it uses the configured TMS_KEY. Keep the evaluator key out of source files and screen recordings. The desk simulation controls are disabled for a connected TMS.

For the additional conversation suite and optional live lost-response check, see [Reliability checks](reliability.md).
