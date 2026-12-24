"use strict";
const $ = (id) => document.getElementById(id);

const states = {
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
const reasons = {
  ADDRESS_ISSUE: "Address issue",
  CUSTOMER_NOT_REACHABLE: "Unreachable",
  FUTURE_DELIVERY_REQUESTED: "Later delivery",
  CUSTOMER_REFUSED: "Order refused",
  COD_NOT_READY: "Cash unavailable",
};
const actions = {
  reattempt: "Reschedule",
  address_update: "Address change",
  prepaid: "Prepaid",
  rto: "Return",
  opt_out: "Opt-out",
};
const languages = { en: "English", ta: "Tamil", hi: "Hindi", hinglish: "Hinglish" };
const clock = new Intl.DateTimeFormat("en-IN", {
  day: "numeric",
  month: "short",
  hour: "numeric",
  minute: "2-digit",
  timeZone: "Asia/Kolkata",
});
const stamp = (ts) => clock.format(new Date(ts * 1000)) + " IST";

function ago(ts) {
  if (!ts) return "";
  const mins = Math.max(0, Math.round((Date.now() / 1000 - ts) / 60));
  if (mins < 1) return "now";
  if (mins < 60) return mins + "m";
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return hrs + "h";
  return Math.floor(hrs / 24) + "d";
}

let page = 1,
  sequence = 0,
  current = null,
  busy = false,
  timer,
  totals = {},
  selectedMetric = 2,
  signature = "",
  lastQueue = "",
  lastStats = "",
  inspectorPinned = true;
const ackAnimated = new Set();

for (const [key, label] of Object.entries(states)) $("filter").add(new Option(label, key));

// Customer text and TMS fields always enter the DOM as text nodes.
function node(tag, text = "", style = "") {
  const el = document.createElement(tag);
  el.textContent = text;
  if (style) el.className = style;
  return el;
}

const paths = {
  help: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM9.5 9.5a2.5 2.5 0 1 1 3.7 2.2c-.8.4-1.2.9-1.2 1.8m0 3v.2",
  refresh: "M21 4v6h-6M3 20v-6h6M20.5 10A9 9 0 0 0 4.5 7.5M3.5 14a9 9 0 0 0 16 2.5",
  plus: "M12 5v14M5 12h14",
  filter: "M4 6h16M7 12h10M10 18h4",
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
};
function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "ic");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("viewBox", "0 0 24 24");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", paths[name] || paths.help);
  svg.append(path);
  return svg;
}
document.querySelectorAll("[data-icon]").forEach((el) => el.prepend(icon(el.dataset.icon)));

/* View Switching: Desk vs Analytics */
function switchView(view) {
  const isAnalytics = view === "analytics";
  $("deskView").hidden = isAnalytics;
  $("analyticsView").hidden = !isAnalytics;
  $("deskTab").classList.toggle("selected", !isAnalytics);
  $("analyticsTab").classList.toggle("selected", isAnalytics);
  $("deskTab").setAttribute("aria-selected", String(!isAnalytics));
  $("analyticsTab").setAttribute("aria-selected", String(isAnalytics));
  document.body.classList.toggle("analyticsOpen", isAnalytics);
  if (isAnalytics) document.body.classList.remove("open", "detailsOpen");
}
$("deskTab").onclick = () => switchView("desk");
$("analyticsTab").onclick = () => switchView("analytics");
$("backToDesk").onclick = () => switchView("desk");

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

const tickLabel = (ts) =>
  new Date(ts * 1000).toLocaleTimeString("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Asia/Kolkata",
  });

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
      : tickLabel;

  for (const i of [0, 3, 6, 9, 12]) ticks.append(node("span", fmt(timeAt(i))));

  let activeCol = null;
  function selectCol(col) {
    if (activeCol) activeCol.classList.remove("current");
    activeCol = col;
    if (col) {
      col.classList.add("current");
      $("chartReading").textContent = col.dataset.reading;
    } else {
      $("chartReading").textContent = "Hover or focus any interval · IST";
    }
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
  renderBreakdown($("statusBreakdown"), a.states, states);
  renderBreakdown($("reasonBreakdown"), a.reasons, reasons);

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

const QUEUE_GROUPS = [
  { id: "needs", label: "Needs you" },
  { id: "progress", label: "In progress" },
  { id: "rescued", label: "Rescued" },
  { id: "closed", label: "Closed" },
];

function queueGroup(c) {
  if (c.state === "ops" || c.state === "review" || c.state === "human") return "needs";
  if (c.state === "active" || c.state === "waiting" || c.state === "payment_pending") return "progress";
  if (c.state === "resolved" && (c.action === "reattempt" || c.action === "address_update")) return "rescued";
  return "closed";
}

function miniTrackFor(c) {
  // Derive 5-step progress honestly from /api/list summary fields (state + action).
  const bar = node("span", "", "miniTrack");
  bar.setAttribute("aria-hidden", "true");
  let filled = 2;
  let stopAt = -1;
  let stopTone = "stop";
  let complete = false;
  if (c.state === "resolved" || c.state === "payment_pending") {
    filled = 5;
    complete = c.state === "resolved" && c.action !== "rto";
  } else if (c.state === "active") {
    filled = 3;
  } else if (c.state === "waiting") {
    filled = 2;
  } else if (c.state === "human") {
    filled = 3;
    stopAt = 3;
    stopTone = "warn";
  } else if (c.state === "review") {
    filled = 4;
    stopAt = 4;
    stopTone = "warn";
  } else if (c.state === "ops") {
    filled = c.action === "no_reply" ? 2 : 3;
    stopAt = filled;
    stopTone = "stop";
  } else if (c.state === "blocked" || c.state === "closed") {
    filled = c.state === "blocked" ? 2 : 3;
    stopAt = filled;
    stopTone = "stop";
  }
  for (let i = 0; i < 5; i++) {
    let cls = "";
    if (i === stopAt) cls = stopTone;
    else if (i < filled) cls = complete ? "ok" : "done";
    bar.append(node("i", "", cls));
  }
  return bar;
}

function queue(data, chosen) {
  page = data.page;
  const reviewCount = data.analytics.states.ops || 0;
  const reviewing = $("filter").value === "ops";
  $("count").textContent = String(data.total);
  $("reviewQueue").replaceChildren("Needs review ", node("span", String(reviewCount)));
  $("all").setAttribute("aria-pressed", String(!$("filter").value));
  $("reviewQueue").setAttribute("aria-pressed", String(reviewing));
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
  const focus = document.activeElement?.dataset?.shipment;

  // Bucket into the 4 operational groups while preserving current sort order inside each group.
  const buckets = { needs: [], progress: [], rescued: [], closed: [] };
  const buttons = [];
  for (const c of data.items) {
    const item = node("button", "", "item" + (chosen === c.id ? " chosen" : ""));
    item.setAttribute("role", "listitem");
    item.dataset.shipment = c.id;
    item.setAttribute("aria-pressed", String(chosen === c.id));

    const top = node("div", "", "itemTop");
    const brandWrap = node("span", "", "itemBrand");
    brandWrap.append(node("i", "", "dot " + c.state), node("b", c.brand));
    top.append(brandWrap, node("span", ago(c.updated), "itemAge"));

    const sub = node("div", "", "itemSub");
    sub.append(
      node("span", (reasons[c.reason] || c.reason) + " · " + c.awb),
      node("span", states[c.state] || c.state, "itemStatusText " + c.state),
    );

    item.append(top, sub, miniTrackFor(c));
    item.onclick = async () => {
      if (await load(c.id)) openConversation();
    };
    buckets[queueGroup(c)].push(item);
  }

  const fragment = [];
  for (const grp of QUEUE_GROUPS) {
    const list = buckets[grp.id];
    if (!list.length) continue;
    const head = node("div", grp.label, "groupHeading");
    head.append(node("span", String(list.length)));
    fragment.push(head, ...list);
    buttons.push(...list);
  }

  buttons.forEach((btn, idx) => {
    btn.onkeydown = (e) => {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        buttons[idx + (e.key === "ArrowDown" ? 1 : -1)]?.focus();
      }
    };
  });

  $("queue").replaceChildren(
    ...(fragment.length ? fragment : [node("p", "No matching shipments", "queueEmpty")]),
  );
  buttons.find((el) => el.dataset.shipment === focus)?.focus({ preventScroll: true });
  lastQueue = key;
}

function evidence(c) {
  const openedTs = c.events[0]?.[0];
  $("slaBadge").textContent = openedTs ? ago(openedTs) + " ago" : "";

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

  const ack = c.events.some((e) => e[1] === "system" && e[2].startsWith("Acknowledged"));
  const writeStatus = c.retry
    ? ["Retry pending", "warn"]
    : c.pending
      ? ["Awaiting confirmation", "warn"]
      : ack
        ? [c.live ? "TMS acknowledged" : "Simulated ack", "ok"]
        : ["No write yet", ""];

  const facts = node("dl");
  for (const [label, value, cls] of [
    ["Brand", c.brand, ""],
    ["City", c.city || null, ""],
    ["Issue", reasons[c.reason] || c.reason, ""],
    ["Language", languages[c.lang] || c.lang, ""],
    ["TMS Write", writeStatus[0], writeStatus[1]],
    ["Attempt", c.incident?.attempt ? "#" + c.incident.attempt : null, ""],
  ]) {
    if (!value) continue;
    const row = node("div", "", "factRow");
    row.append(node("dt", label), node("dd", String(value), cls));
    facts.append(row);
  }
  $("facts").replaceChildren(facts);

  const policyCard = $("policyCard");
  policyCard.replaceChildren(
    node("h3", "Brand policy", "groupTitle"),
    node("p", c.policy.tone + " tone · " + c.policy.languages.map((l) => languages[l]).join(", "), "policyLine"),
    node("p", c.policy.actions.map((a) => actions[a]).join(" · ") || "Desk review only", "policyLine"),
  );
  if (c.inference) {
    const label = c.inference.accepted ? c.inference.label.replaceAll("_", " ") : "No match";
    policyCard.append(
      node("p", "Local AI · " + label + " (" + c.inference.score.toFixed(2) + ")", "aiNote"),
    );
  }

  const events = c.events
    .map(([ts, w, t], i) => {
      const isAck = w === "system" && t.startsWith("Acknowledged");
      const isFail = w === "system" && Boolean(reasons[t]);
      const isEsc = w === "system" && /review|rejected|exhausted|opt|manual/i.test(t);
      const label =
        w === "system"
          ? reasons[t]
            ? "Delivery failed · " + reasons[t]
            : t.replaceAll("_", " ")
          : w === "customer"
            ? "Customer replied"
            : w === "desk"
              ? "Operator replied"
              : i === 1
                ? "Opening message sent"
                : c.pending && i === c.events.length - 1
                  ? "Confirmation requested · " + actions[c.pending]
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
      "Earlier attempt " +
      (prior.incident.attempt || "") +
      " · " +
      (prior.unverified ? "Verify write" : states[prior.state]);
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

const TRACK_STEPS = ["Failed", "Contacted", "Replied", "Confirmed", "Written to TMS"];

function computeTrack(c) {
  const ev = c.events || [];
  const failed = ev.length > 0;
  const contacted = ev.some((e) => e[1] === "agent");
  const replied = ev.some((e) => e[1] === "customer");
  const confirmed = ev.some(
    (e) => e[1] === "system" && e[2].startsWith("Requested ") && e[2] !== "Requested opt_out",
  );
  const written = ev.some(
    (e) => e[1] === "system" && e[2].startsWith("Acknowledged ") && e[2] !== "Acknowledged opt_out",
  );
  const done = [failed, contacted, replied, confirmed, written];
  let stopped = null;
  if (c.state === "blocked") stopped = { label: "Opted out", tone: "danger" };
  else if (c.state === "ops") stopped = { label: "Needs review", tone: "danger" };
  else if (c.state === "review") stopped = { label: c.retry ? "Retry pending" : "Check TMS", tone: "warn" };
  else if (c.state === "closed") stopped = { label: "Closed", tone: "danger" };
  else if (c.state === "human") stopped = { label: "Desk owned", tone: "info" };
  return { done, written, stopped };
}

function renderRescueTrack(c) {
  const host = $("rescueTrack");
  const { done, written, stopped } = computeTrack(c);
  const list = node("ol", "", "trackSteps");
  let lastDone = -1;
  done.forEach((v, i) => {
    if (v) lastDone = i;
  });
  const activeIdx = stopped ? -1 : written ? -1 : Math.min(lastDone + 1, TRACK_STEPS.length - 1);
  const shouldAnimateAck = written && !ackAnimated.has(c.id);
  if (written) ackAnimated.add(c.id);

  TRACK_STEPS.forEach((label, idx) => {
    const isDone = done[idx];
    const isCurrent = idx === activeIdx;
    const isTms = idx === TRACK_STEPS.length - 1;
    let cls = "trackStep";
    if (isDone) cls += " done";
    if (isTms && isDone) cls += " tmsAck";
    if (isTms && shouldAnimateAck) cls += " justAcked";
    if (isCurrent) cls += " current";
    const li = node("li", "", cls);
    if (isCurrent || (isTms && isDone && !stopped)) li.setAttribute("aria-current", "step");
    const dot = node("span", "", "stepDot");
    dot.setAttribute("aria-hidden", "true");
    const text = node("span", label, "trackStepText");
    li.append(dot, text);
    list.append(li);
  });

  const completedCount = done.filter(Boolean).length;
  const compactText = stopped
    ? stopped.label
    : written
      ? "Written to TMS"
      : completedCount + "/5 · " + TRACK_STEPS[Math.max(0, lastDone)];
  const compactTone = stopped ? stopped.tone : written ? "ok" : "";
  const compact = node(
    "span",
    compactText,
    "trackCompactLabel" + (compactTone ? " " + compactTone : ""),
  );

  const children = [list, compact];
  if (stopped) {
    children.push(node("span", stopped.label, "trackBadge " + stopped.tone));
  }
  host.replaceChildren(...children);
}

function conversation(c) {
  const article = document.querySelector("article");
  const inspector = document.querySelector(".inspector");
  article.hidden = inspector.hidden = !c;
  if (current?.revision !== c?.revision || current?.id !== c?.id) $("msg").value = "";
  const feed = $("feed");
  const position = feed.scrollTop;
  const follow = busy || current?.id !== c?.id || feed.scrollHeight - position - feed.clientHeight < 48;
  current = c;
  if (!c) {
    document.body.classList.remove("open", "detailsOpen");
    signature = "";
    return;
  }
  const next = JSON.stringify(c);
  if (next === signature) return;
  signature = next;

  $("title").textContent = c.brand;
  $("headerStatus").replaceChildren(
    node("i", "", "dot " + c.state),
    node("span", states[c.state] || c.state),
  );
  $("reason").textContent =
    c.awb +
    " · " +
    (reasons[c.reason] || c.reason) +
    " · " +
    (languages[c.lang] || c.lang) +
    (c.city ? " · " + c.city : "");
  $("link").hidden = !c.chat;
  if (c.chat) $("link").href = "/chat/" + c.chat;
  else $("link").removeAttribute("href");
  $("voiceBtn").disabled = !c.voice_eligible;
  $("voiceBtn").querySelector("span").textContent = c.voice_queued ? "Voice fallback" : "Voice call";
  $("take").disabled = !["active", "waiting", "ops"].includes(c.state);

  renderRescueTrack(c);
  evidence(c);

  const inner = node("div", "", "feedInner");
  let day = "";
  for (const [ts, w, t] of c.events) {
    if (w === "system") continue;
    const date = new Date(ts * 1000),
      tz = { timeZone: "Asia/Kolkata" };
    const label = date.toLocaleDateString("en-GB", {
      ...tz,
      weekday: "short",
      day: "numeric",
      month: "short",
    });
    if (label !== day) {
      day = label;
      inner.append(node("div", day, "day"));
    }
    const el = node("div", "", "message " + w);
    const meta = node("div", "", "msgMeta");
    meta.append(
      node("strong", { agent: "Relay AI", desk: "Operator", customer: "Customer" }[w]),
      node("time", date.toLocaleTimeString("en-GB", { ...tz, hour: "2-digit", minute: "2-digit" })),
    );

    const prefix = c.brand + " · " + c.awb + " ";
    let text = w === "agent" && t.startsWith(prefix) ? t.slice(prefix.length) : t;
    if (w === "agent")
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
    inner.append(el);
  }
  $("feed").replaceChildren(inner);

  const human = c.state === "human";
  const simulate = !c.live && ["waiting", "active"].includes(c.state);
  const bottom = $("bottomBar");
  bottom.className = "composerDock" + (human ? " humanMode" : simulate ? " simMode" : "");
  $("role").textContent = human
    ? "Operator takeover active · choose an approved reply"
    : simulate
      ? "Simulator · reply as customer to test"
      : c.live && ["waiting", "active", "ops"].includes(c.state)
        ? (states[c.state] || c.state) + " · open Customer chat or click Take over"
        : states[c.state] || c.state;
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
    button.onclick = () => act(human ? "desk" : "messages", value);
    $("tools").append(button);
  }
  feed.scrollTop = follow ? feed.scrollHeight : position;
}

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

async function load(want = current?.id) {
  const n = ++sequence;
  try {
    const data = await request(
      "/api/list?" +
        new URLSearchParams({
          page,
          q: $("query").value,
          state: $("filter").value,
          sort: $("sort").value,
        }),
    );
    if (n !== sequence) return;
    const target = data.items.find((x) => x.id === want) || data.items[0];
    const detail = target ? await request("/api/conversations/" + target.id) : null;
    if (n !== sequence) return;
    metrics(data.metrics, data.analytics);
    queue(data, target?.id);
    conversation(detail);
    $("sync").textContent = new Date().toLocaleTimeString("en-GB", {
      hour: "2-digit",
      minute: "2-digit",
    });
    $("mode").classList.remove("offline");
    $("deskSplit").inert = false;
    return detail?.id === want;
  } catch {
    if (n === sequence) {
      $("sync").textContent = "Offline";
      $("mode").classList.add("offline");
      $("deskSplit").inert = true;
    }
  }
}

async function act(op, text) {
  if (busy || !current) return;
  busy = true;
  const id = current.id;
  ++sequence;
  clearTimeout(timer);
  $("deskSplit").inert = true;
  $("role").textContent = "Updating…";
  signature = "";
  $("notice").textContent = "";
  try {
    await request("/api/conversations/" + id + "/" + op, { text, revision: current.revision });
    if (current?.id === id) $("msg").value = "";
    $("notice").textContent = "";
  } catch {
    $("notice").textContent = "Could not confirm. Check activity before retrying.";
  } finally {
    await load();
    busy = false;
    if (!$("compose").hidden) $("msg").focus({ preventScroll: true });
  }
}

function flip(p) {
  page = p;
  $("queue").scrollTop = 0;
  load();
}

$("reviewQueue").onclick = () => {
  const filter = $("filter");
  filter.value = filter.value === "ops" ? "" : "ops";
  $("query").value = "";
  $("filters").hidden = true;
  $("filterbtn").setAttribute("aria-expanded", "false");
  filter.dispatchEvent(new Event("change"));
};
$("prev").onclick = () => flip(page - 1);
$("next").onclick = () => flip(page + 1);
$("query").oninput = $("filter").onchange = $("sort").onchange = () => {
  clearTimeout(timer);
  timer = setTimeout(() => flip(1), 160);
};
$("take").onclick = () => act("takeover", "");

let activeVoice = null;
function stopSpeech() {
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
}
function speakPrompt(text, locale) {
  if (!("speechSynthesis" in window)) {
    $("voiceStatus").className = "voiceStatus";
    $("voiceStatus").textContent = "Browser speech synthesis unavailable — read script or press keypad below.";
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
      (languages[target.lang] || target.lang) +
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
        btn.append(node("span", opt.digit, "voiceKeyNum"), node("span", opt.label, "voiceKeyText"));
        btn.onclick = async () => {
          keypad.querySelectorAll("button").forEach((b) => (b.disabled = true));
          $("voiceStatus").className = "voiceStatus";
          $("voiceStatus").textContent = "Sending DTMF " + opt.digit + "…";
          try {
            const out = await request(res.gather_url, { digit: opt.digit });
            $("voiceStatus").className = "voiceStatus ok";
            $("voiceStatus").textContent =
              "Key " + out.digit + " · " + out.spoken + " (" + (states[out.state] || out.state) + ")";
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
$("voiceBtn").onclick = openVoiceCall;
$("compose").onsubmit = (e) => {
  e.preventDefault();
  act("messages", $("msg").value);
};
$("new").onclick = () => $("dialog").showModal();
$("cancel").onclick = () => $("dialog").close();
$("create").onsubmit = async (e) => {
  e.preventDefault();
  if (busy) return;
  busy = true;
  try {
    const c = await request("/api/demo", { scenario: $("scenario").value });
    $("query").value = c.awb;
    $("filter").value = "";
    $("filterbtn").classList.remove("on");
    $("filters").hidden = true;
    $("filterbtn").setAttribute("aria-expanded", "false");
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
$("refresh").onclick = () => load();
$("filterbtn").onclick = () => {
  $("filters").hidden = !$("filters").hidden;
  $("filterbtn").setAttribute("aria-expanded", String(!$("filters").hidden));
};
$("filter").addEventListener("change", () =>
  $("filterbtn").classList.toggle("on", !!$("filter").value),
);
$("all").onclick =
  $("reset").onclick =
  $("clear").onclick =
    () => {
      $("query").value = $("filter").value = "";
      $("sort").value = "priority";
      $("filterbtn").classList.remove("on");
      $("filters").hidden = true;
      $("filterbtn").setAttribute("aria-expanded", "false");
      flip(1);
    };

function toggleInspector(force) {
  const isCompact = matchMedia("(max-width:1180px)").matches;
  if (isCompact) {
    const open = force ?? !document.body.classList.contains("detailsOpen");
    document.body.classList.toggle("detailsOpen", open);
    $("info").setAttribute("aria-expanded", String(open));
    if (open) $("closeInfo").focus();
  } else {
    inspectorPinned = force ?? !inspectorPinned;
    $("deskSplit").classList.toggle("inspectorHidden", !inspectorPinned);
    $("info").setAttribute("aria-expanded", String(inspectorPinned));
  }
}
$("back").onclick = () => {
  document.body.classList.remove("open", "detailsOpen");
  document.querySelector(".chosen")?.focus();
};
$("info").onclick = () => toggleInspector();
$("closeInfo").onclick = () => toggleInspector(false);
matchMedia("(max-width:1180px)").addEventListener("change", () => {
  document.body.classList.remove("detailsOpen");
});
document.addEventListener("click", (e) => {
  if (document.body.classList.contains("detailsOpen") && !e.target.closest(".inspector,#info")) {
    toggleInspector(false);
  }
});
const searchHint = $("searchHint");
if (searchHint && !/Mac|iPhone|iPad/i.test(navigator.platform || navigator.userAgent)) {
  searchHint.textContent = "Ctrl K";
}
function focusShipmentSearch() {
  switchView("desk");
  document.body.classList.remove("open", "detailsOpen");
  $("query").focus();
  $("query").select();
}
document.addEventListener("keydown", (e) => {
  if (document.querySelector("dialog[open]")) return;
  if ((e.metaKey || e.ctrlKey) && !e.altKey && e.key.toLowerCase() === "k") {
    e.preventDefault();
    focusShipmentSearch();
    return;
  }
  if (e.key === "Escape" && document.body.classList.contains("detailsOpen")) {
    toggleInspector(false);
    return;
  }
  if (
    e.key === "/" &&
    !e.ctrlKey &&
    !e.metaKey &&
    !e.altKey &&
    !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)
  ) {
    e.preventDefault();
    focusShipmentSearch();
  }
});

load();
setInterval(() => {
  if (!busy && !document.hidden) load();
}, 5000);
