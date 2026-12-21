# Architecture

    TMS open pages ──► poller ─────────┐
    evaluator + AWB ─► tenant lookup ──┴─► SQLite conversation ◄── timer
                                                ▲   │
    customer web chat / desk / evaluator ─► turn handler
                                                │
                              language + trigram intent + rules
                                                │
                             structured proposal → confirmation
                                                │
                              rate gate → TMS → timeline → desk

## Data and boundaries

One SQLite chats row per (SHA-256 tenant fingerprint, AWB), with random conversation id and JSON state. State contains brand, city, reason, language, lifecycle, address fragments, proposed action, confirmed payload and timestamped events. The service omits customer names and phone fields from intake. Raw chat and corrected addresses remain in operational storage. No third-party prompts, raw application request logs or key persistence. Use encrypted storage and a retention policy before using real data. Model features come from synthetic samples.

## Decisions

The HTTP boundary and SQLite store live in server.py. tms.py owns rate limits, HTTP retries and cursor traversal. policies.py loads validated JSON at startup. agent.py owns transitions, while scheduling.py checks date and slot proposals. The desk requests summaries and fetches one timeline at a time.

A nearest-neighbour classifier compares normalized character trigrams by cosine similarity. Script and explicit intent rules take precedence. A bounded action set and localized replies limit commercial promises. Relative dates use IST. Address changes keep the existing city. STOP bypasses confirmation and suppresses future messages. Human takeover disables automation except opt-out. The timer checks every 20 seconds, reminds once after 30 minutes and escalates at one hour.

Polling tolerates dropped webhooks. A serial per-key gate spaces starts by 2.05 seconds. A full 40-page sweep takes about 80 seconds without contention. Retry 5xx and transport failures with jittered exponential delays and honor Retry-After. Each confirmed action persists its intent before sending. Every retry uses the same conversation and route key. Duplicate confirmations after resolution cannot rebook. On uncertain completion, inspect GET /v1/shipments/{awb} and reconcile the timeline before any manual change. Before writing, store the action, body and retry deadline in SQLite. A worker checks every 15 seconds. For interrupted requests it retries with the same key after 60 seconds, then waits 120 and 240 seconds between further rounds. Each round uses the standard transport retry policy. Stop after three recovery rounds or when the booking date expires. A failed STOP stays locally blocked. Verify unacknowledged actions manually. If STOP interrupts a prior recovery, review that prior action separately.

A single process owns the locks. Eval keys live in memory and need another start request after restart. New NDRs for a previously seen AWB need manual review. The desk returns 50 summaries per page and loads the selected transcript separately. Counts currently scan the tenant on each refresh. Large deployments should index summary fields and replace whole-record updates with transactional events, a durable outbox and worker leases. Capability links need expiry and stronger identity checks for production. Template replies constrain desk flexibility. Free-form negation, multiple requests and incomplete addresses need more adversarial testing.


## Access and evidence

The customer URL uses a random token distinct from the conversation ID. Its feed omits system events and the token grants the ability to reply. Existing installations issue new links on first startup after the migration. Operators can open the link for testing, so possession of a link is not independent customer authentication. Only the simulator accepts direct operator-side customer messages. The evaluator requires an explicitly started conversation and the feature flag. Deploy behind TLS. Desk credentials, customer links and evaluator IDs must remain private.

Brand profiles select a greeting, permitted languages and a set of actions. A disallowed action goes to staff before collecting more details. Confirmation and recovery recheck the policy, and STOP overrides it. The demo uses a restricted fictional brand to show escalation. An exhausted or rejected write remains visible for manual review. Permanent HTTP errors such as a rejected payload skip background retry.
