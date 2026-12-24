# UI Upgrade Progress (`ui-rescue-track`)

## Checklist

- [x] **Phase 1 — Conversation Rescue Track:** `Failed > Contacted > Replied > Confirmed > Written to TMS` bar under conversation header built strictly from `c.events`, stopped states (`Needs review`, `Check TMS`, `Opted out`, `Closed`, `Desk owned`), one-time animation on TMS ack (reduced-motion safe), compact mobile bar (`<=760px`).
- [x] **Phase 2 — Queue Mini-Tracks & Grouping:** 5-step mini rescue track on each queue row (honestly derived from real `/api/list` `state` + `action`, no invented counts), grouped into `Needs you`, `In progress`, `Rescued`, and `Closed` while preserving incoming sort order within each group.
- [x] **Phase 3 — Real-Data Analytics Funnel:** Funnel above the Analytics charts built strictly from `/api/list` (`Failed NDRs -> Contacted -> Resolved (TMS ack) -> Rescued`) with totals matching metric cards; omits `Replied` / pre-write `Confirmed` because `/api/list` does not return tenant-wide replied counts without changing API behaviour.
- [x] **Phase 4 — Polish:** System dark mode (`@media (prefers-color-scheme: dark)`) in `desk.css` and `chat.html` (`>= 4.5:1` contrast), `Cmd/Ctrl+K` shipment search shortcut, localized success card in `chat.html` (EN / Hinglish / HI / TA), and unused CSS audit/removal.
- [x] **Finish — Matrix QA, Previews & Docs:** Verified all 4 languages (`en`, `hinglish`, `hi`, `ta`), `STOP`, `Take over`, `Cmd/Ctrl+K`, Rescue Track one-time TMS ack animation, and Funnel == KPI totals at `1440x900` and `390x844` in both light and dark mode (`0` contrast fails across all 17 views, `0` mobile targets `<44px`, `0` overflow); retook `previews/rescue-desk.png`, `previews/analytics.png`, and `previews/customer-chat.png`; updated `README.md`, `docs/review.md`, and `docs/readiness.md`.

## Verification Run (24 Dec 2026)

- `python -m unittest -v`: **100/100 OK**
- `node --check desk.js`: **OK** (exit 0)
- `chat.html` exact single `<script>` tag + JS syntax check: **OK**
- `desk.css` unused CSS class check: **0 unused**
- `python challenge.py`: **64/64 PASS**
- `python audit.py`: **104/104 + 40/40 + 400/400 + 100/100 PASS**
- `python fresh_eval.py`: **117/117 PASS**
- Headless Chrome QA (`1440x900` & `390x844`, Light & Dark, 17 views): **0 contrast fails, 0 mobile targets <44px, 0 overflow**

## Skipped / Constrained Items (No API Changes Rule)

- **Analytics funnel `Replied` & `Confirmed (pre-TMS)` steps:** Omitted because `/api/list` returns tenant-wide `metrics.{contacts, resolved, rescued}` and `analytics.states`, not a tenant-wide replied count or unacknowledged confirmation count. Adding them would require modifying `queue_store.py` / `/api/list` API behaviour.
- **Queue row mini-track exact event history:** `/api/list` summaries intentionally omit transcripts/events (`id, awb, brand, state, reason, action, live, lang, updated, opened`), so queue row mini-tracks reflect real lifecycle progress implied by `state` + `action` rather than fetching per-row transcripts.
