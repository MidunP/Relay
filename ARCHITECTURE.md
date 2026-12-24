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

### SQLite storage

| Table | Key and purpose |
| --- | --- |
| chats | id, unique (scope, awb). Current conversation JSON including proposal, events and retry state. |
| previous_attempts | id, indexed by (scope, awb). Archived conversation snapshots. |
| queue | id. Indexed search summary, contact and rescue flags, resolution minutes, reminder and retry deadlines. |
| optouts | contact. Persistent suppression identifier. |

One process shares a locked SQLite connection and replaces the conversation JSON on save. This keeps the queue and conversation consistent at pilot scale. Long histories increase write cost and the timer competes for the same lock. Multi-worker hosting would require coordinated rate limiting, worker leases and a shared store.

## Decisions

The HTTP boundary and SQLite store live in server.py. tms.py owns rate limits, HTTP retries and cursor traversal. policies.py loads validated JSON at startup. agent.py owns transitions. signals.py normalizes input and checks consent, payment and refusal cues. addressing.py assembles same-city corrections. scheduling.py checks date and slot proposals. The desk requests summaries and fetches one timeline at a time.

A nearest-neighbour classifier compares normalized character trigrams by cosine similarity. Script and explicit intent rules take precedence. A bounded action set and localized replies limit commercial promises. Relative dates use IST. Address changes keep the existing city. STOP bypasses confirmation and suppresses future messages. Human takeover disables automation except opt-out. The timer checks every 20 seconds, reminds once after 30 minutes and escalates at one hour.

Polling tolerates dropped webhooks. A serial per-key gate spaces starts by 2.05 seconds. A full 40-page sweep takes about 80 seconds without contention. Retry 5xx and transport failures with jittered exponential delays and honor Retry-After. Each confirmed action persists its intent before sending. Every retry uses the same conversation and route key. Duplicate confirmations after resolution cannot rebook. On uncertain completion, inspect GET /v1/shipments/{awb} and reconcile the timeline before any manual change. Before writing, store the action, body and retry deadline in SQLite. A worker checks every 15 seconds. For interrupted requests it retries with the same key after 60 seconds, then waits 120 and 240 seconds between further rounds. Each round uses the standard transport retry policy. Stop after three recovery rounds or when the booking date expires. A failed STOP stays locally blocked. Verify unacknowledged actions manually. If STOP interrupts a prior recovery, review that prior action separately.

A single process owns the locks. Eval keys live in memory and need another start request after restart. Newer attempts rotate the conversation and archive the prior timeline. Ambiguous orderings preserve the existing state. The desk returns 50 summaries per page (sorted by operational priority — `ops`/`review` first, then `human`, `active`, `waiting`, `payment_pending`, and resolved states — with optional recency or arrival-order sorting) and loads the selected transcript separately. `Rescue desk` and `Analytics` are separate full-page workspace views sharing the same tenant metrics payload. queue_store.py maintains indexed summaries in the same transaction as each conversation. Counts and substring searches scan the tenant summaries, while reminders and recovery use due-time indexes. Large deployments should replace whole-record updates with transactional events, a durable outbox and worker leases. Capability links need expiry and stronger identity checks for production. Template replies constrain desk flexibility. Free-form negation, multiple requests and incomplete addresses need more adversarial testing.


## Access and evidence

The customer URL uses a random token distinct from the conversation ID. Its feed omits system events and the token grants the ability to reply. Existing installations issue new links on first startup after the migration. Operators can open the link for testing, so possession of a link is not independent customer authentication. Only the simulator accepts direct operator-side customer messages. The evaluator requires an explicitly started conversation and the feature flag. Deploy behind TLS. Desk credentials, customer links and evaluator IDs must remain private.

Brand profiles select a greeting, permitted languages and a set of actions. A disallowed action goes to staff before collecting more details. Confirmation and recovery recheck the policy, and STOP overrides it. The demo uses a restricted fictional brand to show escalation. An exhausted or rejected write remains visible for manual review. Permanent HTTP errors such as a rejected payload skip background retry.


## Reliability and consent

[Fault tests and coverage](docs/reliability.md) describe the restart and concurrency checks. A conversation lock serializes customer replies, takeover and write recovery. When a recognized Indian mobile number is available, matching conversations share a lock. The application derives a tenant-specific HMAC digest from the normalized number using the sandbox key. The raw TMS phone field is dropped. A user who types a number into chat can still include it in the restricted transcript.

A local SQLite transaction saves the STOP intent, records the digest in optouts and suppresses related active conversations before the remote call. Future matching NDRs skip the opening message. Contact matching is scoped to a stable key and records containing a digest. Treat digests as sensitive data. Production use needs separate key management, key rotation and retention controls.


## Indexed inference

IntentIndex maps each distinct trigram to candidate example IDs at startup. Query overlap counts preserve the original cosine scores and tie rules. Only scheduling terms receive spelling normalization. Consent checks stay separate from nearest-neighbour matching. See [runtime and regression measurements](docs/generalization.md).


## Optional semantic fallback and new attempts

The optional encoder runs only on eligible messages that would otherwise be redirected. It has no tool access and cannot create a confirmation. The agent validates the proposed action against the brand profile. A higher similarity and margin are required for returns and prepaid. Similarities measure vector alignment, not calibrated confidence.

The active chats table retains one record per tenant and AWB. previous_attempts stores archived operator timelines without keys, contact fingerprints or customer-link tokens. Current and historical records are separated at the API boundary. Queue totals refer to current attempts. See [the backend guide](docs/semantic.md) for incident ordering and review conditions.
