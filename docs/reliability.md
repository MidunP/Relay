# Reliability checks

## Run without credentials

From the repository root, run the following commands on Python 3.11 or later.

    python -m unittest -v
    python evaluate.py /path/to/sample_conversations.jsonl

The first command runs 111 unit test methods, including parameterized cases. The second uses the supplied file and the checked-in classifier. It does not rebuild the model. Both run without contacting the TMS.

## Evidence and limits

| Check | Observed result | What it establishes |
| --- | --- | --- |
| Official pack | 300 of 300 matched | Fixed Monday, simulated serviceability and overlapping templates. Measures regression only. |
| Additional conversation cases | 37 of 90 initially passed, then 90 of 90 | These examples were written before the fixes and used during development. They are now regression tests. |
| Calendar combinations | 336 of 336 | Seven start dates spanning New Year, four language modes, four offsets and three slots. Sunday is rejected and duplicate consent cannot create another write. |
| Process interruption | Passed | A subprocess exits after recording a simulated remote receipt. A second process reopens the temporary SQLite database and recovers using the same request body and key. |
| Transport budget | Passed | A virtual clock checks 91 calls spaced across rolling 60-second windows. Another key has its own budget. |
| Live sandbox | Two separate runs, one booking each | Four concurrent confirmations per run. The first successful response was deliberately discarded locally. Two attempts per run, identical key and body, one TMS booking and one reply. |

The calendar and conversation cases are subtests, not independent estimates of accuracy. No hidden evaluator prompts or scores were available.

## Optional live fault test

This command creates a real booking in the competition sandbox. Use only a dedicated test tenant and an unused open AWB. Set TMS_KEY in the environment without writing the key into this repository. Run in a separate process.

    python sandbox_check.py --awb YOUR_DISPOSABLE_AWB --confirm-sandbox-write

The script uses a temporary loopback HTTP service and in-memory state. It reads the TMS timeline before and after, requires no earlier booking, chooses tomorrow evening or Monday when tomorrow is Sunday, and exercises the exact evaluator endpoints. It discards a successful transport response after the TMS has accepted the write. It does not induce an outage on the remote service. If verification fails, inspect the timeline before taking further action.

## Recovery decisions

- Consent is specific to the latest proposal. Incompatible address revisions invalidate previous fields. Ambiguous times ask for clarification. A request for an operator pauses the bot.
- After STOP, locally suppress messages even if the write times out. A recognized Indian mobile number is matched using a tenant-keyed digest. Active conversations and new shipments for that contact are suppressed within the same tenant. Only the originating shipment sends an opt-out request. Without a recognized number or key, only that conversation can be suppressed. Existing records created before contact matching may lack a digest. Shared phones may cover multiple people.
- Worker retries never invent new idempotency keys. A permanent rejection, changed policy, expired delivery date or exhausted retry budget needs manual review. Inspect the shipment timeline first.
- Evaluator keys stay in memory. Restart the conversation with the same key and AWB to reattach a missing key. The durable intent remains queued while the key is absent.
- Local intent recognition can still misunderstand unfamiliar spelling, mixed requests or context. The parser supports same-city address corrections. There is no independent identity check, carrier delivery verification, or multi-instance coordination. A newer NDR opens a separate conversation when ordering is clear. Review is required for an outstanding write, changed recipient or unresolved case.
