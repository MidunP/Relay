# UI Upgrade Progress (`ui-rescue-track`)

## Checklist

- [x] **Phase 1 — Conversation Rescue Track:** `Failed > Contacted > Replied > Confirmed > Written to TMS` bar under conversation header built strictly from `c.events`, stopped states (`Needs review`, `Check TMS`, `Opted out`, `Closed`, `Desk owned`), one-time animation on TMS ack (reduced-motion safe), compact mobile bar (`<=760px`).
- [x] **Phase 2 — Queue Mini-Tracks & Grouping:** 5-step mini rescue track on each queue row (honestly derived from real `/api/list` `state` + `action`, no invented counts), grouped into `Needs you`, `In progress`, `Rescued`, and `Closed` while preserving incoming sort order within each group.
- [x] **Phase 3 — Real-Data Analytics Funnel:** Funnel above the Analytics charts built strictly from `/api/list` (`Failed NDRs -> Contacted -> Resolved (TMS ack) -> Rescued`) with totals matching metric cards; omits `Replied` / pre-write `Confirmed` because `/api/list` does not return tenant-wide replied counts without changing API behaviour.
- [x] **Phase 4 — Polish:** System dark mode (`@media (prefers-color-scheme: dark)`) in `desk.css` and `chat.html` (`>= 4.5:1` contrast), `Cmd/Ctrl+K` shipment search shortcut, localized success card in `chat.html` (EN / Hinglish / HI / TA), and unused CSS audit/removal.
- [ ] **Finish — Matrix QA, Previews & Docs:** Verify all 4 languages, `STOP`, and `Take over` at `1440x900` and `390x844` in light & dark mode; retake `previews/rescue-desk.png`, `previews/analytics.png`, and `previews/customer-chat.png`; update `README.md` and affected `docs/` files.

## Skipped / Constrained Items (No API Changes Rule)

- **Analytics funnel `Replied` & `Confirmed (pre-TMS)` steps:** Omitted because `/api/list` returns tenant-wide `metrics.{contacts, resolved, rescued}` and `analytics.states`, not a tenant-wide replied count or unacknowledged confirmation count. Adding them would require modifying `queue_store.py` / `/api/list` API behaviour.
- **Queue row mini-track exact event history:** `/api/list` summaries intentionally omit transcripts/events (`id, awb, brand, state, reason, action, live, lang, updated, opened`), so queue row mini-tracks reflect real lifecycle progress implied by `state` + `action` rather than fetching per-row transcripts.
