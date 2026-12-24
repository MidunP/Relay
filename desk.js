"use strict";
const $ = (id) => document.getElementById(id);

const STATES = {
  waiting: "Waiting",
  active: "In chat",
  ops: "Needs review",
  human: "Desk owned",
  payment_pending: "Payment due",
  resolved: "Resolved",
  review: "Check TMS",
  blocked: "Opted out",
  closed: "Closed",
};
const REASONS = {
  ADDRESS_ISSUE: "Address issue",
  CUSTOMER_NOT_REACHABLE: "Unreachable",
  FUTURE_DELIVERY_REQUESTED: "Later delivery",
  CUSTOMER_REFUSED: "Order refused",
  COD_NOT_READY: "Cash unavailable",
};
const ACTIONS = {
  reattempt: "Reschedule",
  address_update: "Address change",
  prepaid: "Prepaid",
  rto: "Return",
  opt_out: "Opt-out",
};
const LANGUAGES = { en: "English", ta: "Tamil", hi: "Hindi", hinglish: "Hinglish" };
const TRACK_STEPS = ["Failed", "Contacted", "Replied", "Confirmed", "Written to TMS"];

const clockFull = new Intl.DateTimeFormat("en-IN", {
  day: "numeric",
  month: "short",
  hour: "numeric",
  minute: "2-digit",
  timeZone: "Asia/Kolkata",
});
const clockShort = new Intl.DateTimeFormat("en-GB", {
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "Asia/Kolkata",
});
const stamp = (ts) => clockFull.format(new Date(ts * 1000)) + " IST";
const shortTime = (ts) => clockShort.format(new Date(ts * 1000));

function ago(ts) {
  if (!ts) return "";
  const mins = Math.max(0, Math.round((Date.now() / 1000 - ts) / 60));
  if (mins < 1) return "now";
  if (mins < 60) return mins + "m";
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return hrs + "h";
  return Math.floor(hrs / 24) + "d";
}

function durationShort(secs) {
  const mins = Math.max(1, Math.round(Math.abs(secs) / 60));
  if (mins < 60) return mins + "m";
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  return m ? h + "h " + m + "m" : h + "h";
}

// Theme toggle: default light, persisted in localStorage
const THEME_KEY = "relay_theme";
const SESSION_KEY = "relay_v2_session";

function applyTheme(theme) {
  const mode = theme === "dark" ? "dark" : "light";
  document.documentElement.dataset.theme = mode;
  const btn = $("themeToggle");
  if (btn) {
    btn.setAttribute("aria-pressed", String(mode === "dark"));
    btn.setAttribute("aria-label", mode === "dark" ? "Switch to light theme" : "Switch to dark theme");
    btn.replaceChildren(icon(mode === "dark" ? "sun" : "moon"));
  }
}

// Restore page & selection ONLY on reload; open fresh visits on page 1
function initialSession() {
  try {
    const nav = performance.getEntriesByType?.("navigation")?.[0];
    if (nav && nav.type === "reload") {
      const saved = JSON.parse(sessionStorage.getItem(SESSION_KEY) || "null");
      if (saved && typeof saved === "object") return saved;
    }
  } catch {}
  return { page: 1, bucket: "", sort: "priority", q: "", selectedId: null };
}

function saveSession() {
  try {
    sessionStorage.setItem(
      SESSION_KEY,
      JSON.stringify({
        page,
        bucket: activeBucket,
        sort: $("sort").value,
        q: $("query").value,
        selectedId: current?.id || null,
      }),
    );
  } catch {}
}

const init = initialSession();
let page = Math.max(1, Number(init.page) || 1);
let activeBucket = init.bucket || "";
let initialSelectedId = init.selectedId || null;
let sequence = 0;
let current = null;
let busy = false;
let timer;
let totals = {};
let selectedMetric = 2;
let signature = "";
let lastQueue = "";
let lastStats = "";
let detailsPinned = true;
let queueButtons = [];
const ackAnimated = new Set();

$("query").value = init.q || "";
$("sort").value = init.sort || "priority";

// Customer text and TMS fields always enter the DOM as text nodes.
function node(tag, text = "", style = "") {
  const el = document.createElement(tag);
  el.textContent = text;
  if (style) el.className = style;
  return el;
}

const PATHS = {
  help: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM9.5 9.5a2.5 2.5 0 1 1 3.7 2.2c-.8.4-1.2.9-1.2 1.8m0 3v.2",
  refresh: "M21 4v6h-6M3 20v-6h6M20.5 10A9 9 0 0 0 4.5 7.5M3.5 14a9 9 0 0 0 16 2.5",
  plus: "M12 5v14M5 12h14",
  search: "M16.5 10.5a6 6 0 1 1-12 0 6 6 0 0 1 12 0zm-1.2 4.8L20 20",
  left: "M15 6l-6 6 6 6",
  right: "M9 6l6 6-6 6",
  external: "M7 17L17 7M9 7h8v8",
  sidebar: "M4 5h16a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1zm11 0v14",
  up: "M12 19V5m-6 6 6-6 6 6",
  x: "M6 6l12 12M6 18L18 6",
  package: "M3 7l9-4 9 4v10l-9 4-9-4zM3 7l9 4 9-4M12 11v10",
  copy: "M9 9h10v11H9zM5 15V5h10",
  check: "M5 13l4 4L19 7",
  phone: "M22 16.9v3a2 2 0 0 1-2.2 2A19.8 19.8 0 0 1 11.2 19a19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 1.9.7 2.8a2 2 0 0 1-.4 2.1L8.1 9.9a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.8.7a2 2 0 0 1 1.7 2z",
  volume: "M11 5L6 9H2v6h4l5 4V5zm4.5 3.5a5 5 0 0 1 0 7m2.8-9.8a9 9 0 0 1 0 12.6",
  sun: "M12 4v2m0 12v2M4 12h2m12 0h2M6.3 6.3l1.4 1.4m8.6 8.6l1.4 1.4M17.7 6.3l-1.4 1.4M7.7 16.3l-1.4 1.4M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z",
  moon: "M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z",
  user: "M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z",
};

function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "ic");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("viewBox", "0 0 24 24");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", PATHS[name] || PATHS.help);
  svg.append(path);
  return svg;
}
document.querySelectorAll("[data-icon]").forEach((el) => el.prepend(icon(el.dataset.icon)));

try {
  applyTheme(localStorage.getItem(THEME_KEY) || "light");
} catch {
  applyTheme("light");
}
$("themeToggle").onclick = () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  applyTheme(next);
  try {
    localStorage.setItem(THEME_KEY, next);
  } catch {}
};

const searchHint = $("searchHint");
if (searchHint && /Mac|iPhone|iPad/i.test(navigator.platform || navigator.userAgent)) {
  searchHint.textContent = "⌘K";
}

/* View Switching: Desk vs Analytics */
function switchView(view) {
  const isAnalytics = view === "analytics";
  $("deskView").hidden = isAnalytics;
  $("analyticsView").hidden = !isAnalytics;
  $("deskTab").classList.toggle("selected", !isAnalytics);
  $("analyticsTab").classList.toggle("selected", isAnalytics);
  $("deskTab").setAttribute("aria-selected", String(!isAnalytics));
  $("analyticsTab").setAttribute("aria-selected", String(isAnalytics));
  if (isAnalytics) document.body.classList.remove("open", "detailsOpen");
}
$("deskTab").onclick = () => switchView("desk");
$("analyticsTab").onclick = () => switchView("analytics");
$("backToDesk").onclick = () => switchView("desk");

/* Waiting urgency helper: waiting is neutral grey unless reminder (30m) or escalation (60m) is due */
function waitingUrgency(item) {
  if (item.state !== "waiting") return null;
  const ageSec = Date.now() / 1000 - (item.opened || item.updated || 0);
  if (ageSec >= 3600) return { cls: "warn", label: "Escalate due" };
  if (ageSec >= 1800 && !item.reminded) return { cls: "warn", label: "Reminder due" };
  return null;
}

function rowTone(item) {
  if (item.state === "ops") return { cls: "urgent", label: "Needs review", dot: true };
  if (item.state === "review") return { cls: "warn", label: "Check TMS", dot: true };
  if (item.state === "human") return { cls: "info", label: "Desk owned", dot: true };
  if (item.state === "waiting") {
    const due = waitingUrgency(item);
    return due
      ? { cls: due.cls, label: due.label, dot: true }
      : { cls: "", label: "Waiting", dot: false };
  }
  return { cls: "", label: STATES[item.state] || item.state, dot: false };
}

/* Cost Calculator */
function updateCost() {
  const badge = $("costBadge");
  const v = $("spend").value;
  if (v !== "" && Number(v) >= 0 && totals.rescued) {
    const per = Number(v) / totals.rescued;
    badge.textContent = "₹" + per.toFixed(2) + " / rescue" + (per > 10 ? " · Over ₹10" : "");
    badge.classList.toggle("over", per > 10);
  } else {
    badge.textContent = "—";
    badge.classList.remove("over");
  }
}
$("spend").oninput = updateCost;

/* Analytics Rendering */
const METRIC_META = [
  { label: "Contacted", suffix: "", title: "Customers contacted" },
  { label: "Resolved", suffix: "", title: "Confirmed outcomes" },
  { label: "Rescue rate", suffix: "%", title: "Provisional rescue rate" },
  { label: "Median", suffix: " min", title: "Median resolution time" },
];

function renderBarChart(a) {
  const chart = $("barChart");
  const ticks = $("chartTicks");
  const pills = $("metricPills");
  chart.replaceChildren();
  ticks.replaceChildren();
  pills.replaceChildren();

  METRIC_META.forEach((meta, idx) => {
    const btn = node("button", meta.label);
    btn.setAttribute("aria-pressed", String(idx === selectedMetric));
    btn.onclick = () => {
      selectedMetric = idx;
      renderBarChart(a);
    };
    pills.append(btn);
  });

  const meta = METRIC_META[selectedMetric];
  $("chartTitle").textContent = meta.title;
  if (!a || !a.series || !a.series.length) {
    $("chartReading").textContent = "Intervals appear once shipments span at least one minute.";
    return;
  }
  const values = a.series.map((row) => row[selectedMetric]);
  const numeric = values.filter((v) => v != null);
  const max =
    selectedMetric === 2 ? 100 : Math.max(1, Math.ceil(Math.max(1, ...numeric) / 2) * 2);
  const step = (a.end - a.start) / values.length;
  const timeAt = (i) => a.start + step * i;
  const fmt =
    a.end - a.start > 86400
      ? (ts) =>
          new Date(ts * 1000).toLocaleDateString("en-GB", {
            day: "numeric",
            month: "short",
            timeZone: "Asia/Kolkata",
          })
      : shortTime;

  for (const i of [0, 3, 6, 9, 12]) ticks.append(node("span", fmt(timeAt(i))));

  let activeCol = null;
  function selectCol(col) {
    if (activeCol) activeCol.classList.remove("current");
    activeCol = col;
    $("chartReading").textContent = col
      ? col.dataset.reading
      : "Hover or focus any interval · IST";
    if (col) col.classList.add("current");
  }

  a.series.forEach(([contacts, resolved, rate, minutes], i) => {
    const v = [contacts, resolved, rate, minutes][selectedMetric];
    const col = node("div", "", "barCol" + (v == null ? " empty" : ""));
    col.tabIndex = 0;
    const range = fmt(timeAt(i)) + "–" + fmt(timeAt(i + 1));
    const reading =
      range +
      " · " +
      (v == null ? "No data" : v + meta.suffix) +
      " (" +
      resolved +
      " resolved / " +
      contacts +
      " contacted)";
    col.dataset.reading = reading;
    col.setAttribute("aria-label", reading);
    const valLabel = node("span", v == null ? "—" : v + (selectedMetric === 2 ? "%" : ""), "barVal");
    const fill = node("div", "", "barFill");
    fill.style.height = v == null ? "3px" : Math.max(4, Math.round((100 * v) / max)) + "%";
    col.append(valLabel, fill);
    col.onpointerenter = col.onfocus = () => selectCol(col);
    col.onpointerleave = col.onblur = () => selectCol(null);
    chart.append(col);
  });
  selectCol(null);
}

function renderBreakdown(container, counts, labels) {
  container.replaceChildren();
  const sum = Math.max(
    1,
    Object.values(counts).reduce((a, b) => a + b, 0),
  );
  for (const [k, n] of Object.entries(counts).sort((a, b) => b[1] - a[1])) {
    const row = node("div", "", "chartrow");
    const track = node("div", "", "track");
    const bar = node("div");
    bar.style.width = (100 * n) / sum + "%";
    track.append(bar);
    row.append(node("span", labels[k] || k), track, node("b", String(n)));
    container.append(row);
  }
}

function renderFunnel(m, a) {
  const host = $("funnel");
  const totalFailed = Object.values(a.states || {}).reduce((acc, n) => acc + n, 0);
  const base = Math.max(1, totalFailed);
  const pct = (n, denom) => (denom ? Math.round((1000 * n) / denom) / 10 + "%" : "—");
  const steps = [
    { label: "Failed (NDRs)", count: totalFailed, share: totalFailed ? "100%" : "—", cls: "" },
    { label: "Contacted", count: m.contacts, share: pct(m.contacts, totalFailed), cls: "" },
    { label: "Resolved (TMS ack)", count: m.resolved, share: pct(m.resolved, m.contacts), cls: "" },
    { label: "Rescued", count: m.rescued, share: pct(m.rescued, m.contacts), cls: "rescued" },
  ];
  host.replaceChildren(
    ...steps.map(({ label, count, share, cls }) => {
      const li = node("li", "", "funnelRow" + (cls ? " " + cls : ""));
      const track = node("div", "", "funnelTrack");
      const bar = node("div", "", "funnelBar");
      bar.style.width = totalFailed ? Math.min(100, (100 * count) / base) + "%" : "0%";
      track.append(bar);
      const stat = node("div", "", "funnelStat");
      stat.append(node("strong", String(count)), node("span", share));
      li.append(node("span", label, "funnelName"), track, stat);
      return li;
    }),
  );
}

function metrics(m, a) {
  const key = JSON.stringify([m, a]);
  if (lastStats === key) return;
  totals = m;
  updateCost();
  const rateText = m.contacts ? +((100 * m.rescued) / m.contacts).toFixed(1) + "%" : "—";
  const medianText = m.median == null ? "—" : m.median + " min";
  const cards = [
    ["Contacted", String(m.contacts), "Opening messages sent"],
    ["Resolved", String(m.resolved), "Confirmed TMS outcomes"],
    ["Provisional rescue", rateText, m.rescued + " bookings & address fixes"],
    ["Median resolution", medianText, "Opening to TMS ack"],
  ];
  $("metrics").replaceChildren(
    ...cards.map(([label, val, hint]) => {
      const card = node("div", "", "statCard");
      card.append(node("span", label), node("strong", val), node("small", hint));
      return card;
    }),
  );
  $("period").textContent =
    m.contacts && a.start
      ? m.contacts + " contacts · " + stamp(a.start) + " – " + stamp(a.end)
      : m.contacts + " contacts";
  renderFunnel(m, a);
  renderBarChart(a);
  renderBreakdown($("statusBreakdown"), a.states, STATES);
  renderBreakdown($("reasonBreakdown"), a.reasons, REASONS);

  const tableWrap = $("bucketTableWrap");
  tableWrap.replaceChildren();
  if (a.series.length) {
    const table = node("table");
    const head = table.createTHead().insertRow();
    for (const h of ["Interval (IST)", "Contacted", "Resolved", "Rescue rate", "Median"]) {
      head.append(node("th", h));
    }
    const tbody = table.createTBody();
    a.series.forEach(([contacts, resolved, rate, minutes], index) => {
      const start = a.start + ((a.end - a.start) * index) / a.series.length;
      const tr = tbody.insertRow();
      tr.append(
        node("th", stamp(start).replace(" IST", "")),
        node("td", String(contacts)),
        node("td", String(resolved)),
        node("td", rate == null ? "—" : rate + "%"),
        node("td", minutes == null ? "—" : minutes + " min"),
      );
    });
    tableWrap.append(table);
  }
  lastStats = key;
}

function openConversation() {
  document.body.classList.add("open");
  if (matchMedia("(max-width:760px)").matches) {
    $("back").focus({ preventScroll: true });
    $("feed").scrollTop = $("feed").scrollHeight;
  }
}

/* Global Bucket Bar & Compact 56px Queue */
function renderBuckets(b) {
  if (!b) return;
  for (const id of ["needs", "waiting", "in_chat", "rescued", "closed"]) {
    const el = $("cnt-" + id);
    if (el) el.textContent = String(b[id] ?? 0);
  }
  document.querySelectorAll("#buckets .bucketBtn").forEach((btn) => {
    const k = btn.dataset.bucket;
    btn.setAttribute("aria-pressed", String(activeBucket === k));
    btn.classList.toggle("urgent", k === "needs" && (b.needs || 0) > 0);
  });
  const filtered = Boolean(activeBucket || $("query").value.trim());
  $("clearFilters").hidden = !filtered;
}

function renderQueue(data, chosen) {
  page = data.page;
  renderBuckets(data.buckets);
  $("queueSummary").textContent = data.total + " shipment" + (data.total === 1 ? "" : "s");
  $("mode").querySelector("span").textContent = data.simulation ? "Demo" : "Live TMS";
  $("environment").textContent =
    (data.simulation ? "Running on synthetic demo shipments. " : "Connected to live Dellivery TMS sandbox. ") +
    (data.semantic_enabled ? "Local multilingual AI active." : "Local rules engine active.");
  $("new").hidden = !data.simulation;
  $("pages").textContent = "Page " + page + " of " + data.pages;
  $("prev").disabled = page <= 1;
  $("next").disabled = page >= data.pages;
  $("empty").hidden = !!chosen;

  const key = JSON.stringify([data.items, chosen]);
  if (lastQueue === key) return;
  const focusedId = document.activeElement?.dataset?.shipment;

  queueButtons = data.items.map((item) => {
    const btn = node("button", "", "qRow" + (chosen === item.id ? " chosen" : ""));
    btn.type = "button";
    btn.setAttribute("role", "option");
    btn.setAttribute("aria-selected", String(chosen === item.id));
    btn.dataset.shipment = item.id;

    const tone = rowTone(item);
    const top = node("div", "", "qRowTop");
    const brandWrap = node("span", "", "qBrandWrap");
    if (tone.dot) brandWrap.append(node("i", "", "dot " + tone.cls));
    brandWrap.append(
      node("span", item.brand, "qBrand"),
      node("span", "#" + (item.attempt || 1), "qAttempt"),
    );

    const statusWrap = node("span", "", "qStatusWrap");
    statusWrap.append(
      node("span", tone.label, "qState" + (tone.cls ? " " + tone.cls : "")),
      node("span", ago(item.opened || item.updated), "qAge"),
    );
    top.append(brandWrap, statusWrap);

    const bottom = node("div", "", "qRowBottom");
    const issueCity = (REASONS[item.reason] || item.reason) + (item.city ? " · " + item.city : "");
    bottom.append(node("span", issueCity, "qSub"), node("span", item.awb, "qAwb"));

    btn.append(top, bottom);
    btn.onclick = async () => {
      if (await load(item.id)) openConversation();
    };
    return btn;
  });

  $("queue").replaceChildren(
    ...(queueButtons.length ? queueButtons : [node("p", "No matching shipments", "queueEmpty")]),
  );
  queueButtons.find((el) => el.dataset.shipment === focusedId)?.focus({ preventScroll: true });
  lastQueue = key;
}

/* Connected Rescue Track with Timestamps & Next-Step Guidance */
function computeTrack(c) {
  const ev = c.events || [];
  const firstOf = (pred) => {
    const hit = ev.find(pred);
    return hit ? hit[0] : null;
  };
  const times = [
    ev[0]?.[0] || null,
    firstOf((e) => e[1] === "agent"),
    firstOf((e) => e[1] === "customer"),
    firstOf(
      (e) => e[1] === "system" && e[2].startsWith("Requested ") && e[2] !== "Requested opt_out",
    ),
    firstOf(
      (e) => e[1] === "system" && e[2].startsWith("Acknowledged ") && e[2] !== "Acknowledged opt_out",
    ),
  ];
  const done = times.map((t) => t !== null);
  let stopped = null;
  if (c.state === "blocked") stopped = { label: "Opted out", tone: "urgent" };
  else if (c.state === "ops") stopped = { label: "Needs review", tone: "urgent" };
  else if (c.state === "review")
    stopped = { label: c.retry ? "Retry pending" : "Check TMS", tone: "warn" };
  else if (c.state === "closed") stopped = { label: "Closed", tone: "urgent" };
  else if (c.state === "human") stopped = { label: "Desk owned", tone: "info" };
  return { done, times, written: done[4], stopped };
}

function nextStepSummary(c, track) {
  const opened = c.events[0]?.[0] || Date.now() / 1000;
  const now = Date.now() / 1000;
  const remTs = opened + 1800;
  const escTs = opened + 3600;
  if (c.state === "blocked") return { text: "Opted out — do not contact via chat or voice.", tone: "urgent" };
  if (c.state === "resolved") return { text: "Written to TMS — no further operator action needed.", tone: "" };
  if (c.state === "payment_pending")
    return { text: "Prepaid link sent — awaiting customer payment completion.", tone: "" };
  if (c.state === "closed") return { text: "Closed politely after customer refusal or abuse.", tone: "" };
  if (c.state === "human")
    return { text: "Operator owns chat — send a brand-approved reply below.", tone: "" };
  if (c.state === "review")
    return {
      text: c.retry
        ? "Retrying TMS write with same idempotency key — monitor Activity."
        : "Verify carrier timeline before making another change.",
      tone: "warn",
    };
  if (c.state === "ops")
    return {
      text:
        c.action === "no_reply"
          ? "No chat reply after reminder — place outbound voice call or take over."
          : "Ops review needed — take over chat or place outbound voice call.",
      tone: "urgent",
    };
  if (c.pending)
    return {
      text: "Awaiting explicit customer confirmation on " + (ACTIONS[c.pending] || c.pending) + ".",
      tone: "",
    };
  if (c.state === "waiting") {
    if (now >= escTs) return { text: "Escalation due now — place outbound voice call or take over.", tone: "warn" };
    if (c.reminded)
      return {
        text: "Reminder sent · Escalation at " + shortTime(escTs) + " IST (in " + durationShort(escTs - now) + ").",
        tone: "",
      };
    if (now >= remTs)
      return {
        text: "Reminder due now · Escalation at " + shortTime(escTs) + " IST.",
        tone: "warn",
      };
    return {
      text:
        "Reminder at " +
        shortTime(remTs) +
        " IST (in " +
        durationShort(remTs - now) +
        ") · Escalation at " +
        shortTime(escTs) +
        " IST.",
      tone: "",
    };
  }
  return {
    text: track.done[2] ? "Collecting customer preference before confirming." : "Waiting for first customer reply.",
    tone: "",
  };
}

function renderRescueTrack(c) {
  const host = $("rescueTrack");
  const track = computeTrack(c);
  const rail = node("ol", "", "trackRail");
  let lastDone = -1;
  track.done.forEach((v, i) => {
    if (v) lastDone = i;
  });
  const activeIdx =
    track.stopped || track.written ? -1 : Math.min(lastDone + 1, TRACK_STEPS.length - 1);
  const shouldPulse = track.written && !ackAnimated.has(c.id);
  if (track.written) ackAnimated.add(c.id);

  TRACK_STEPS.forEach((label, idx) => {
    const isDone = track.done[idx];
    const isCurrent = idx === activeIdx;
    const isTms = idx === TRACK_STEPS.length - 1;
    let cls = "trackNode";
    if (isDone) cls += " done";
    if (idx === lastDone && !track.written) cls += " lastDone";
    if (isTms && isDone) cls += " tmsAck";
    if (isTms && shouldPulse) cls += " justAcked";
    if (isCurrent) cls += " current";
    const li = node("li", "", cls);
    if (isCurrent || (isTms && isDone && !track.stopped)) li.setAttribute("aria-current", "step");
    const dot = node("span", "", "nodeDot");
    dot.setAttribute("aria-hidden", "true");
    li.append(
      dot,
      node("span", label, "nodeName"),
      node("span", track.times[idx] ? shortTime(track.times[idx]) : "", "nodeTime"),
    );
    rail.append(li);
  });

  const next = nextStepSummary(c, track);
  const footer = node("div", "", "trackFooter");
  const nextEl = node("div", "", "nextStep" + (next.tone ? " " + next.tone : ""));
  nextEl.append(node("strong", "Next step: "), document.createTextNode(next.text));
  footer.append(nextEl);
  if (track.stopped) {
    footer.append(node("span", track.stopped.label, "trackBadge " + track.stopped.tone));
  }
  host.replaceChildren(rail, footer);
}

/* Right Details Panel — ONLY what header lacks (Waybill, Attempt, TMS Write, Brand Rules chips, Activity) */
function renderDetails(c) {
  const copy = $("waybill");
  copy.replaceChildren(c.awb, icon("copy"));
  copy.onclick = async () => {
    try {
      await navigator.clipboard.writeText(c.awb);
      if (current?.id === c.id) copy.replaceChildren(c.awb, icon("check"));
    } catch {
      const range = document.createRange();
      range.selectNodeContents(copy);
      window.getSelection().removeAllRanges();
      window.getSelection().addRange(range);
    }
  };
  $("attemptChip").textContent = "Attempt #" + (c.incident?.attempt || 1);

  const ack = c.events.some((e) => e[1] === "system" && e[2].startsWith("Acknowledged"));
  const writeStatus = c.retry
    ? ["Retry pending", "warn"]
    : c.pending
      ? ["Awaiting confirmation", "warn"]
      : ack
        ? [c.live ? "TMS acknowledged" : "Simulated ack", "ok"]
        : ["No write yet", ""];

  const openedTs = c.events[0]?.[0];
  const facts = [
    ["TMS write", writeStatus[0], writeStatus[1]],
    ["Opened", openedTs ? stamp(openedTs) : "—", ""],
    ["Voice IVR", c.voice_called ? "Call placed" : c.voice_queued ? "Queued" : "Available", c.voice_queued ? "warn" : ""],
  ];
  const dl = $("detailFacts");
  dl.replaceChildren(
    ...facts.map(([k, v, cls]) => {
      const row = node("div", "", "factRow");
      row.append(node("dt", k), node("dd", v, cls));
      return row;
    }),
  );

  const chips = [
    node("span", c.policy.tone + " tone", "ruleChip tone"),
    ...c.policy.languages.map((l) => node("span", LANGUAGES[l] || l, "ruleChip")),
    ...(c.policy.actions.length
      ? c.policy.actions.map((a) => node("span", ACTIONS[a] || a, "ruleChip"))
      : [node("span", "Desk review only", "ruleChip")]),
  ];
  $("policyChips").replaceChildren(...chips);

  const aiEl = $("aiNote");
  if (c.inference) {
    const label = c.inference.accepted ? c.inference.label.replaceAll("_", " ") : "No match";
    aiEl.textContent = "Local AI · " + label + " (" + c.inference.score.toFixed(2) + ")";
    aiEl.hidden = false;
  } else {
    aiEl.hidden = true;
  }

  const events = c.events
    .map(([ts, w, t], i) => {
      const isAck = w === "system" && t.startsWith("Acknowledged");
      const isFail = w === "system" && Boolean(REASONS[t]);
      const isEsc = w === "system" && /review|rejected|exhausted|opt|manual|no reply/i.test(t);
      const label =
        w === "system"
          ? REASONS[t]
            ? "Delivery failed · " + REASONS[t]
            : t.replaceAll("_", " ")
          : w === "customer"
            ? "Customer replied"
            : w === "desk"
              ? "Operator replied"
              : i === 1
                ? "Opening message sent"
                : c.pending && i === c.events.length - 1
                  ? "Confirmation requested · " + ACTIONS[c.pending]
                  : "Agent replied";
      const cls = isAck ? "success" : isEsc ? "danger" : isFail ? "warn" : "";
      const el = node("div", label, "event" + (cls ? " " + cls : ""));
      el.append(node("time", stamp(ts)));
      return el;
    })
    .reverse();

  for (const prior of [...(c.previous_attempts || [])].reverse()) {
    const archive = node("details");
    const title =
      "Earlier attempt #" +
      (prior.incident.attempt || 1) +
      " · " +
      (prior.unverified ? "Verify write" : STATES[prior.state]);
    archive.append(node("summary", title));
    for (const [ts, who, text] of prior.events) {
      const entry = node("div", who + " · " + text, "event");
      entry.append(node("time", stamp(ts)));
      archive.append(entry);
    }
    events.push(archive);
  }
  $("history").replaceChildren(...events);
}

/* Header Primary Action Chooser — ONE primary button fitting the state */
function applyHeaderActions(c) {
  const chatBtn = $("headerChatBtn");
  const voiceBtn = $("headerVoiceBtn");
  const takeBtn = $("headerTakeBtn");

  chatBtn.hidden = !c.chat;
  if (c.chat) chatBtn.href = "/chat/" + c.chat;
  else chatBtn.removeAttribute("href");

  voiceBtn.disabled = !c.voice_eligible;
  takeBtn.disabled = !["active", "waiting", "ops"].includes(c.state);

  const opened = c.events[0]?.[0] || Date.now() / 1000;
  const ageSec = Date.now() / 1000 - opened;
  let primary = "chat";
  if (c.state === "ops") primary = c.action === "no_reply" && c.voice_eligible ? "voice" : "take";
  else if (c.state === "active") primary = "take";
  else if (c.state === "waiting") primary = ageSec >= 1800 && c.voice_eligible ? "voice" : "chat";
  else if (c.state === "human") primary = "chat";

  chatBtn.className = primary === "chat" && !chatBtn.hidden ? "primaryBtn" : "ghostBtn";
  voiceBtn.className = primary === "voice" && !voiceBtn.disabled ? "primaryBtn" : "ghostBtn";
  takeBtn.className = primary === "take" && !takeBtn.disabled ? "primaryBtn" : "ghostBtn";
}

/* Waiting / Empty / Escalated Chat Action Panel */
function renderBottomDock(c) {
  const hasCustomerReply = c.events.some((e) => e[1] === "customer");
  const showWaitingCard =
    c.state === "waiting" || c.state === "ops" || (!hasCustomerReply && c.state === "active");
  const waitingCard = $("waitingCard");
  waitingCard.hidden = !showWaitingCard;

  if (showWaitingCard) {
    const contactedEv = c.events.find((e) => e[1] === "agent") || c.events[0];
    const openedTs = contactedEv ? contactedEv[0] : Date.now() / 1000;
    const now = Date.now() / 1000;
    const remTs = openedTs + 1800;
    const escTs = openedTs + 3600;
    const reminderEv = c.events.filter((e) => e[1] === "agent")[1];
    const isWaitingTimers = c.state === "waiting" || c.action === "no_reply";

    const cells = isWaitingTimers
      ? [
          ["Time since contact", ago(openedTs) + " ago · " + shortTime(openedTs) + " IST", ""],
          [
            "Reminder (+30m)",
            reminderEv
              ? "Sent " + shortTime(reminderEv[0]) + " IST"
              : now >= remTs
                ? "Due now (" + shortTime(remTs) + " IST)"
                : shortTime(remTs) + " IST · in " + durationShort(remTs - now),
            !reminderEv && now >= remTs ? "warn" : "",
          ],
          [
            "Escalation (+60m)",
            c.state === "ops"
              ? "Escalated · No reply"
              : now >= escTs
                ? "Due now (" + shortTime(escTs) + " IST)"
                : shortTime(escTs) + " IST · in " + durationShort(escTs - now),
            c.state === "ops" ? "urgent" : now >= escTs ? "warn" : "",
          ],
        ]
      : [
          ["Time since contact", ago(openedTs) + " ago · " + shortTime(openedTs) + " IST", ""],
          ["Status", "Escalated to ops desk", "urgent"],
          ["Next action", "Take over chat or call customer", ""],
        ];

    $("slaStrip").replaceChildren(
      ...cells.map(([label, val, cls]) => {
        const cell = node("div", "", "slaCell" + (cls ? " " + cls : ""));
        cell.append(node("span", label), node("strong", val));
        return cell;
      }),
    );

    const wChat = $("waitChat");
    wChat.hidden = !c.chat;
    if (c.chat) wChat.href = "/chat/" + c.chat;
    $("waitVoice").disabled = !c.voice_eligible;
    $("waitTake").disabled = !["active", "waiting", "ops"].includes(c.state);

    const preferTake = c.state === "ops" && c.action !== "no_reply";
    const preferVoice = !preferTake && (c.state === "ops" || now >= remTs);
    $("waitTake").className = preferTake ? "primaryBtn" : "ghostBtn";
    $("waitVoice").className = preferVoice && c.voice_eligible ? "primaryBtn" : "ghostBtn";
    wChat.className = !preferTake && !preferVoice && c.chat ? "primaryBtn" : "ghostBtn";
  }

  const human = c.state === "human";
  const simulate = !c.live && ["waiting", "active"].includes(c.state);
  const actionDock = $("actionDock");
  const showActionDock = human || simulate || !showWaitingCard;
  actionDock.hidden = !showActionDock;

  const role = $("role");
  role.className = "roleLine" + (human ? " humanMode" : simulate ? " simMode" : "");
  role.textContent = human
    ? "Operator takeover active · choose an approved brand template"
    : simulate
      ? "Local demo simulator · send a customer reply to test"
      : STATES[c.state] || c.state;

  $("compose").hidden = !simulate;
  $("tools").replaceChildren();

  let options = [];
  if (human) {
    options = [["review", "Send review update"]];
    if (c.policy.actions.includes("reattempt")) options.push(["slot", "Ask for slot"]);
    if (c.policy.actions.includes("address_update")) options.push(["address", "Ask for address"]);
  } else if (simulate) {
    const sample = {
      ADDRESS_ISSUE: "Flat 7, Lake Road, near City Bank, 400001",
      COD_NOT_READY: "ஆன்லைனில் செலுத்தலாமா?",
      CUSTOMER_REFUSED: "Please return it",
      FUTURE_DELIVERY_REQUESTED: "Kal shaam",
    };
    const first = c.brand === "Demo Essentials" ? "Pay online" : sample[c.reason] || "Tomorrow morning";
    options = c.pending
      ? [
          ["Yes", "Yes, confirm"],
          ["No", "Change request"],
          ["STOP", "STOP"],
        ]
      : [
          [first, first],
          ["STOP", "STOP"],
        ];
  }
  for (const [value, label] of options) {
    const button = node("button", label);
    button.type = "button";
    button.onclick = () => act(human ? "desk" : "messages", value);
    $("tools").append(button);
  }
}

/* Conversation Renderer */
function renderConversation(c) {
  const article = $("chatArticle");
  const details = $("detailsPane");
  article.hidden = details.hidden = !c;
  if (current?.revision !== c?.revision || current?.id !== c?.id) $("msg").value = "";
  const feed = $("feed");
  const prevTop = feed.scrollTop;
  const follow = busy || current?.id !== c?.id || feed.scrollHeight - prevTop - feed.clientHeight < 48;
  current = c;
  saveSession();
  if (!c) {
    document.body.classList.remove("open", "detailsOpen");
    signature = "";
    return;
  }
  const next = JSON.stringify(c);
  if (next === signature) return;
  signature = next;

  $("title").textContent = c.brand;
  const headerTone = rowTone({
    state: c.state,
    opened: c.events[0]?.[0],
    updated: c.events[c.events.length - 1]?.[0],
    reminded: c.reminded,
  });
  const pillCls =
    c.state === "resolved"
      ? "ok"
      : headerTone.cls;
  const hStatus = $("headerStatus");
  hStatus.className = "statusPillSmall" + (pillCls ? " " + pillCls : "");
  hStatus.replaceChildren(
    ...(headerTone.dot ? [node("i", "", "dot " + headerTone.cls)] : []),
    node("span", headerTone.label),
  );
  $("subtitle").textContent =
    (REASONS[c.reason] || c.reason) +
    (c.city ? " · " + c.city : "") +
    " · " +
    (LANGUAGES[c.lang] || c.lang);

  applyHeaderActions(c);
  renderRescueTrack(c);
  renderDetails(c);
  renderBottomDock(c);

  const inner = $("feedInner");
  const nodes = [];
  let day = "";
  const tz = { timeZone: "Asia/Kolkata" };
  for (const [ts, w, t] of c.events) {
    if (w === "system") continue;
    const date = new Date(ts * 1000);
    const label = date.toLocaleDateString("en-GB", {
      ...tz,
      weekday: "short",
      day: "numeric",
      month: "short",
    });
    if (label !== day) {
      day = label;
      nodes.push(node("div", day, "day"));
    }
    const el = node("div", "", "message " + w);
    const meta = node("div", "", "msgMeta");
    meta.append(
      node("strong", { agent: "Relay AI", desk: "Operator", customer: "Customer" }[w]),
      node("time", shortTime(ts) + " IST"),
    );

    const prefix = c.brand + " · " + c.awb + " ";
    let text = w === "agent" && t.startsWith(prefix) ? t.slice(prefix.length) : t;
    if (w === "agent") {
      text = text.replace(
        /^(\d{4}-\d\d-\d\d) (\S+) — /,
        (_, iso, slot) =>
          new Date(iso).toLocaleDateString("en-GB", {
            ...tz,
            weekday: "short",
            day: "numeric",
            month: "short",
            year: "numeric",
          }) +
          " · " +
          slot +
          "\n",
      );
    }
    const bubble = node("div", text, "bubble");
    if (w === "agent" && /^\d{4}-\d\d-\d\d \S+ — /.test(t)) {
      const [when, ...rest] = text.split("\n");
      const badge = node("span", "", "calendar");
      const slotDate = new Date(t.slice(0, 10));
      badge.append(
        node("small", slotDate.toLocaleString("en-GB", { ...tz, month: "short" })),
        node("b", String(slotDate.getUTCDate())),
      );
      badge.setAttribute("aria-hidden", "true");
      const summary = node("div", "", "slot");
      const desc = node("div");
      const [dLabel, period] = when.split(" · ");
      desc.append(node("strong", dLabel), node("span", period + " · IST"));
      summary.append(badge, desc);
      bubble.replaceChildren(summary, rest.join("\n"));
    }
    el.append(meta, bubble);
    nodes.push(el);
  }
  inner.replaceChildren(...nodes);
  feed.scrollTop = follow ? feed.scrollHeight : prevTop;
}

/* API Helpers */
async function request(path, body) {
  const response = await fetch(
    path,
    body
      ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
      : {},
  );
  if (!response.ok) throw Error(String(response.status));
  return response.json();
}

async function load(want = current?.id || initialSelectedId) {
  const n = ++sequence;
  try {
    const data = await request(
      "/api/list?" +
        new URLSearchParams({
          page,
          q: $("query").value,
          bucket: activeBucket,
          sort: $("sort").value,
        }),
    );
    if (n !== sequence) return;
    initialSelectedId = null;
    const target = data.items.find((x) => x.id === want) || data.items[0];
    const detail = target ? await request("/api/conversations/" + target.id) : null;
    if (n !== sequence) return;
    metrics(data.metrics, data.analytics);
    renderQueue(data, target?.id);
    renderConversation(detail);
    $("sync").textContent = shortTime(Date.now() / 1000);
    $("mode").classList.remove("offline");
    $("workPane").inert = false;
    return detail?.id === want;
  } catch {
    if (n === sequence) {
      $("sync").textContent = "Offline";
      $("mode").classList.add("offline");
      $("workPane").inert = true;
    }
  }
}

async function act(op, text) {
  if (busy || !current) return;
  busy = true;
  const id = current.id;
  ++sequence;
  clearTimeout(timer);
  $("workPane").inert = true;
  $("role").textContent = "Updating…";
  signature = "";
  $("notice").textContent = "";
  try {
    await request("/api/conversations/" + id + "/" + op, { text, revision: current.revision });
    if (current?.id === id) $("msg").value = "";
  } catch {
    $("notice").textContent = "Could not confirm. Check activity before retrying.";
  } finally {
    await load(id);
    busy = false;
    if (!$("compose").hidden) $("msg").focus({ preventScroll: true });
  }
}

function flip(p) {
  page = p;
  $("queue").scrollTop = 0;
  saveSession();
  load();
}

/* Bucket, Search, Sort & Paging Wiring */
document.querySelectorAll("#buckets .bucketBtn").forEach((btn) => {
  btn.onclick = () => {
    const next = btn.dataset.bucket;
    activeBucket = activeBucket === next ? "" : next;
    flip(1);
  };
});

$("clearFilters").onclick = $("reset").onclick = () => {
  activeBucket = "";
  $("query").value = "";
  $("sort").value = "priority";
  flip(1);
};
$("prev").onclick = () => flip(page - 1);
$("next").onclick = () => flip(page + 1);
$("query").oninput = $("sort").onchange = () => {
  clearTimeout(timer);
  timer = setTimeout(() => flip(1), 160);
};
$("refresh").onclick = () => load();

/* Primary & Waiting Actions */
$("headerTakeBtn").onclick = $("waitTake").onclick = () => act("takeover", "");
$("compose").onsubmit = (e) => {
  e.preventDefault();
  act("messages", $("msg").value);
};

/* Voice IVR Dialog */
let activeVoice = null;
function stopSpeech() {
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
}
function speakPrompt(text, locale) {
  if (!("speechSynthesis" in window)) {
    $("voiceStatus").className = "voiceStatus";
    $("voiceStatus").textContent =
      "Browser speech synthesis unavailable — read script or press keypad below.";
    return;
  }
  window.speechSynthesis.cancel();
  const utter = new SpeechSynthesisUtterance(text);
  utter.lang = locale || "en-IN";
  utter.rate = 0.96;
  const playBtn = $("voicePlay");
  playBtn.replaceChildren(icon("volume"), "Playing…");
  utter.onend = utter.onerror = () => {
    playBtn.replaceChildren(icon("volume"), "Play audio");
  };
  window.speechSynthesis.speak(utter);
}

$("voicePlay").onclick = () => {
  if (activeVoice) speakPrompt(activeVoice.script, activeVoice.locale);
};
$("voiceDialog").addEventListener("close", stopSpeech);

async function openVoiceCall() {
  if (busy || !current || !current.voice_eligible) return;
  busy = true;
  const target = current;
  $("notice").textContent = "";
  try {
    const res = await request("/api/conversations/" + target.id + "/voice", {});
    activeVoice = { ...res, id: target.id };
    $("voiceMode").textContent = res.mode === "twilio" ? "Twilio Live" : "Simulated IVR";
    $("voiceMeta").textContent =
      target.brand +
      " · " +
      target.awb +
      " · " +
      (LANGUAGES[target.lang] || target.lang) +
      " (" +
      res.locale +
      ")";
    $("voiceScript").textContent = res.script;
    $("voiceXml").textContent = res.twiml;
    $("voiceStatus").className = "voiceStatus";
    $("voiceStatus").textContent = "";
    const keypad = $("voiceKeypad");
    keypad.replaceChildren(
      ...res.options.map((opt) => {
        const btn = node("button", "", "voiceKey");
        btn.type = "button";
        btn.append(
          node("span", opt.digit, "voiceKeyNum"),
          node("span", opt.label, "voiceKeyText"),
        );
        btn.onclick = async () => {
          keypad.querySelectorAll("button").forEach((b) => (b.disabled = true));
          $("voiceStatus").className = "voiceStatus";
          $("voiceStatus").textContent = "Sending DTMF " + opt.digit + "…";
          try {
            const out = await request(res.gather_url, { digit: opt.digit });
            $("voiceStatus").className = "voiceStatus ok";
            $("voiceStatus").textContent =
              "Key " + out.digit + " · " + out.spoken + " (" + (STATES[out.state] || out.state) + ")";
            signature = "";
            await load(target.id);
          } catch {
            $("voiceStatus").className = "voiceStatus err";
            $("voiceStatus").textContent = "Could not apply keypad choice. Check shipment activity.";
            keypad.querySelectorAll("button").forEach((b) => (b.disabled = false));
          }
        };
        return btn;
      }),
    );
    $("voiceDialog").showModal();
    signature = "";
    await load(target.id);
  } catch {
    $("notice").textContent = "Could not place voice call for this shipment.";
  } finally {
    busy = false;
  }
}
$("headerVoiceBtn").onclick = $("waitVoice").onclick = openVoiceCall;

/* Demo Case & Guide Dialogs */
$("new").onclick = () => $("dialog").showModal();
$("cancel").onclick = () => $("dialog").close();
$("create").onsubmit = async (e) => {
  e.preventDefault();
  if (busy) return;
  busy = true;
  try {
    const c = await request("/api/demo", { scenario: $("scenario").value });
    activeBucket = "";
    $("query").value = c.awb;
    page = 1;
    const loaded = await load(c.id);
    $("dialog").close();
    if (loaded) openConversation();
  } catch {
    $("dialog").close();
    $("notice").textContent = "Unable to create demo case.";
  } finally {
    busy = false;
  }
};
$("help").onclick = $("mode").onclick = () => $("guide").showModal();
document
  .querySelectorAll(".dismiss")
  .forEach((btn) => (btn.onclick = () => btn.closest("dialog").close()));

/* Details Panel Toggle (Collapsed below 1280px) */
function toggleDetails(force) {
  const isCompact = matchMedia("(max-width:1279px)").matches;
  if (isCompact) {
    const open = force ?? !document.body.classList.contains("detailsOpen");
    document.body.classList.toggle("detailsOpen", open);
    $("info").setAttribute("aria-expanded", String(open));
    if (open) $("closeInfo").focus();
  } else {
    detailsPinned = force ?? !detailsPinned;
    $("deskView").classList.toggle("detailsHidden", !detailsPinned);
    $("info").setAttribute("aria-expanded", String(detailsPinned));
  }
}
$("back").onclick = () => {
  document.body.classList.remove("open", "detailsOpen");
  document.querySelector(".qRow.chosen")?.focus();
};
$("info").onclick = () => toggleDetails();
$("closeInfo").onclick = () => toggleDetails(false);
matchMedia("(max-width:1279px)").addEventListener("change", () => {
  document.body.classList.remove("detailsOpen");
  $("info").setAttribute(
    "aria-expanded",
    String(!matchMedia("(max-width:1279px)").matches && detailsPinned),
  );
});
document.addEventListener("click", (e) => {
  if (document.body.classList.contains("detailsOpen") && !e.target.closest("#detailsPane,#info")) {
    toggleDetails(false);
  }
});

/* Keyboard Navigation: Ctrl/Cmd+K, /, Up/Down, Enter to open, Esc to close */
function focusSearch() {
  switchView("desk");
  document.body.classList.remove("open", "detailsOpen");
  $("query").focus();
  $("query").select();
}

document.addEventListener("keydown", (e) => {
  const openDialog = document.querySelector("dialog[open]");
  if (openDialog) {
    if (e.key === "Escape") openDialog.close();
    return;
  }
  if ((e.metaKey || e.ctrlKey) && !e.altKey && e.key.toLowerCase() === "k") {
    e.preventDefault();
    focusSearch();
    return;
  }
  if (e.key === "Escape") {
    if (document.body.classList.contains("detailsOpen")) {
      toggleDetails(false);
      return;
    }
    if (document.body.classList.contains("open") && matchMedia("(max-width:760px)").matches) {
      document.body.classList.remove("open");
      document.querySelector(".qRow.chosen")?.focus();
      return;
    }
    if (document.activeElement === $("query")) {
      $("query").blur();
    }
    return;
  }

  const inInput = ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName);
  if (e.key === "/" && !e.ctrlKey && !e.metaKey && !e.altKey && !inInput) {
    e.preventDefault();
    focusSearch();
    return;
  }

  if (
    !inInput &&
    !$("deskView").hidden &&
    queueButtons.length &&
    (e.key === "ArrowDown" || e.key === "ArrowUp")
  ) {
    e.preventDefault();
    const curFocus = queueButtons.indexOf(document.activeElement);
    const curSelected = queueButtons.findIndex((b) => b.classList.contains("chosen"));
    const base = curFocus >= 0 ? curFocus : curSelected >= 0 ? curSelected : 0;
    const step = e.key === "ArrowDown" ? 1 : -1;
    const nextIdx = Math.min(queueButtons.length - 1, Math.max(0, base + step));
    queueButtons[nextIdx].focus();
    queueButtons[nextIdx].scrollIntoView({ block: "nearest" });
    return;
  }

  if (
    e.key === "Enter" &&
    document.activeElement?.classList?.contains("qRow") &&
    document.activeElement.dataset.shipment
  ) {
    e.preventDefault();
    document.activeElement.click();
  }
});

load();
setInterval(() => {
  if (!busy && !document.hidden) load();
}, 5000);
