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
  lastAnalytics = null,
  selectedMetric = 2,
  signature = "",
  lastQueue = "",
  lastStats = "";

for (const [key, label] of Object.entries(states)) $("filter").add(new Option(label, key));

// Customer text and TMS fields always enter the page as text nodes.
function node(tag, text = "", style = "") {
  const el = document.createElement(tag);
  el.textContent = text;
  if (style) el.className = style;
  return el;
}

const paths = {
  inbox: "M3 13 6 4h12l3 9v6a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1zM3 13h5l2 3h4l2-3h5",
  stats: "M4 20v-7m7 7V4m7 16V9",
  help: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 4 3q-1 .4-1 2m0 3v.1",
  refresh: "M21 4v6h-6M3 20v-6h6M21 10A9 9 0 0 0 4 8m-1 6a9 9 0 0 0 17 2",
  plus: "M12 4v16M4 12h16",
  filter: "M2 6h20M6 12h12M10 18h4",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0m-2 5 6 6",
  left: "M15 6l-6 6 6 6",
  right: "M9 6l6 6-6 6",
  info: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 11v6m0-10v.2",
  external: "M5 19 19 5M6 5h13v13",
  user: "M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0M4 21a8 7 0 0 1 16 0",
  send: "M22 2L11 13M22 2l-7 20-4-9-9-4 20-7z",
  x: "M6 6l12 12M6 18 18 6",
  package: "M3 7l9-5 9 5v10l-9 5-9-5zM3 7l9 5 9-5M12 12v10",
  chat: "M21 11c0 4-4 7-9 7h-1l-5 3 .7-4.4A7 7 0 0 1 3 11c0-4 4-7 9-7s9 3 9 7Z",
  check: "M21 11v1a9 9 0 1 1-6-8M9 11l3 3 9-10",
  trend: "M3 18l7-7 4 4 7-10M14 5h7v7",
  time: "M12 7v5l4 3M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0",
  globe: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2q-8 10 0 20 8-10 0-20",
  copy: "M8 8h12v13H8zM4 16V3h12",
  pin: "M12 21s-6-5.3-6-10a6 6 0 1 1 12 0c0 4.7-6 10-6 10zm0-8a2 2 0 1 0 0-4 2 2 0 0 0 0 4z",
};
function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "ic");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("viewBox", "0 0 24 24");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", paths[name] || paths.info);
  svg.append(path);
  return svg;
}
document.querySelectorAll("[data-icon]").forEach((el) => el.prepend(icon(el.dataset.icon)));

/* View Switching: Real Rescue Desk vs Full-Page Analytics Tab */
function switchView(view) {
  const isAnalytics = view === "analytics";
  $("deskView").hidden = isAnalytics;
  $("analyticsView").hidden = !isAnalytics;
  $("deskTab").classList.toggle("selected", !isAnalytics);
  $("analyticsTab").classList.toggle("selected", isAnalytics);
  $("deskTab").setAttribute("aria-selected", String(!isAnalytics));
  $("analyticsTab").setAttribute("aria-selected", String(isAnalytics));
  if (isAnalytics) {
    document.body.classList.remove("open", "detailsOpen");
  }
}
$("deskTab").onclick = () => switchView("desk");
$("analyticsTab").onclick = $("openAnalytics").onclick = () => switchView("analytics");
$("backToDesk").onclick = () => switchView("desk");

/* Cost Calculator */
function updateCost() {
  const badge = $("costBadge");
  const v = $("spend").value;
  if (v !== "" && Number(v) >= 0 && totals.rescued) {
    const per = Number(v) / totals.rescued;
    badge.textContent = "₹" + per.toFixed(2) + " / rescue" + (per > 10 ? " · Over ₹10 target" : "");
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
  { label: "Contacted", suffix: "", title: "Customers contacted per bucket" },
  { label: "Resolved", suffix: "", title: "Confirmed outcomes per bucket" },
  { label: "Rescue rate", suffix: "%", title: "Provisional rescue rate" },
  { label: "Median time", suffix: " min", title: "Median resolution time" },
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
    $("chartReading").textContent = "Trends appear when shipments span at least one minute.";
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
      $("chartReading").textContent = "Hover or focus a bucket to inspect exact counts · IST";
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

function metrics(m, a) {
  const key = JSON.stringify([m, a]);
  if (lastStats === key) return;
  totals = m;
  lastAnalytics = a;
  updateCost();

  const rateText = m.contacts ? +((100 * m.rescued) / m.contacts).toFixed(1) + "%" : "—";
  const medianText = m.median == null ? "—" : m.median + " min";
  const reviewCount = (a.states.ops || 0) + (a.states.review || 0);

  // Compact inline KPI ribbon in Rescue Desk
  const strip = $("stripMetrics");
  strip.replaceChildren();
  for (const [label, val, cls] of [
    ["Contacted", String(m.contacts), ""],
    ["Resolved", String(m.resolved), ""],
    ["Provisional rescue", rateText + " (" + m.rescued + ")", "accent"],
    ["Median", medianText, ""],
    ["Needs review", String(reviewCount), reviewCount ? "alert" : ""],
  ]) {
    const item = node("span", "", "stripMetric" + (cls ? " " + cls : ""));
    item.append(node("span", label), node("strong", val));
    strip.append(item);
  }

  // Full-Page Analytics KPIs
  const cards = [
    ["Contacted", String(m.contacts), "Opening messages sent"],
    ["Resolved", String(m.resolved), "Confirmed TMS outcomes"],
    ["Provisional rescue rate", rateText, m.rescued + " bookings + address fixes"],
    ["Median resolution", medianText, "Opening to TMS acknowledgement"],
  ];
  $("metrics").replaceChildren(
    ...cards.map(([label, val, hint]) => {
      const card = node("div", "", "metricCard");
      card.append(node("span", label), node("strong", val), node("small", hint));
      return card;
    }),
  );
  $("period").textContent =
    m.contacts && a.start
      ? m.contacts + " contacts · " + stamp(a.start) + " – " + stamp(a.end)
      : m.contacts + " contacts";

  renderBarChart(a);
  renderBreakdown($("statusBreakdown"), a.states, states);
  renderBreakdown($("reasonBreakdown"), a.reasons, reasons);

  const tableWrap = $("bucketTableWrap");
  tableWrap.replaceChildren();
  if (a.series.length) {
    const table = node("table");
    const head = table.createTHead().insertRow();
    for (const h of ["Bucket start (IST)", "Contacted", "Resolved", "Rescue rate", "Median"]) {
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

function tag(c) {
  return node("em", states[c.state] || c.state, "tag " + c.state);
}

function openConversation() {
  document.body.classList.add("open");
  if (matchMedia("(max-width:720px)").matches) {
    $("back").focus({ preventScroll: true });
    $("feed").scrollTop = $("feed").scrollHeight;
  }
}

function queue(data, chosen) {
  page = data.page;
  const reviewCount = data.analytics.states.ops || 0;
  const reviewing = $("filter").value === "ops";
  $("reviewQueue").replaceChildren("Needs review", node("span", String(reviewCount)));
  $("all").setAttribute("aria-pressed", String(!$("filter").value));
  $("reviewQueue").setAttribute("aria-pressed", String(reviewing));
  $("mode").querySelector("span").textContent = data.simulation ? "Demo workspace" : "TMS sandbox";
  $("environment").textContent =
    (data.simulation ? "Synthetic shipments and simulated writes. " : "Connected to live TMS sandbox. ") +
    (data.semantic_enabled ? "Local multilingual AI model enabled." : "Local rules engine enabled.");
  $("new").hidden = !data.simulation;
  $("count").textContent = String(data.total);
  $("pages").textContent = "Page " + page + " of " + data.pages;
  $("prev").disabled = page <= 1;
  $("next").disabled = page >= data.pages;
  $("empty").hidden = !!chosen;

  const key = JSON.stringify([data.items, chosen]);
  if (lastQueue === key) return;
  const focus = document.activeElement?.dataset?.shipment;
  const items = data.items.map((c) => {
    const item = node("button", "", "item" + (chosen === c.id ? " chosen" : ""));
    item.setAttribute("role", "listitem");
    item.dataset.shipment = c.id;
    item.setAttribute("aria-pressed", String(chosen === c.id));
    const top = node("div", "", "itemTop");
    top.append(node("b", c.brand), tag(c));
    const meta = node("div", "", "itemMeta");
    const left = node("span", (reasons[c.reason] || c.reason) + " · " + (languages[c.lang] || c.lang));
    const right = node("span", c.awb + (c.updated ? " · " + ago(c.updated) : ""), "awbMono");
    meta.append(left, right);
    item.append(top, meta);
    item.onclick = async () => {
      if (await load(c.id)) openConversation();
    };
    item.onkeydown = (e) => {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        (e.key === "ArrowDown" ? item.nextElementSibling : item.previousElementSibling)?.focus();
      }
    };
    return item;
  });
  $("queue").replaceChildren(
    ...(items.length ? items : [node("p", "No matching shipments", "queueEmpty")]),
  );
  items.find((el) => el.dataset.shipment === focus)?.focus({ preventScroll: true });
  lastQueue = key;
}

function evidence(c) {
  $("carrier").textContent = c.brand + (c.city ? " · " + c.city : "");
  const openedTs = c.events[0]?.[0];
  $("slaBadge").textContent = openedTs ? "Opened " + ago(openedTs) + " ago" : "";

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
  for (const [label, value, ic, cls] of [
    ["Issue", reasons[c.reason] || c.reason, "info", ""],
    ["Language", languages[c.lang] || c.lang, "globe", ""],
    ["City", c.city || null, "pin", ""],
    ["Write status", writeStatus[0], "refresh", writeStatus[1]],
    ["Attempt", c.incident?.attempt ? "#" + c.incident.attempt : null, "trend", ""],
  ]) {
    if (!value) continue;
    const row = node("div", "", "fact");
    const dt = node("dt", label);
    dt.prepend(icon(ic));
    row.append(dt, node("dd", String(value), cls));
    facts.append(row);
  }

  const policy = node("details");
  policy.open = !!$("facts").querySelector("details[open]");
  policy.append(
    node("summary", "Brand policy"),
    node("p", c.policy.tone + " greeting · " + c.policy.languages.map((l) => languages[l]).join(", ")),
    node("p", c.policy.actions.map((a) => actions[a]).join(" · ") || "Desk review only"),
  );

  $("facts").replaceChildren(facts, policy);
  if (c.inference) {
    const label = c.inference.accepted ? c.inference.label.replaceAll("_", " ") : "No clear match";
    $("facts").append(
      node("small", "Local AI router · " + label + " · sim " + c.inference.score.toFixed(2), "aiNote"),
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

function conversation(c) {
  const article = document.querySelector("article");
  article.hidden = document.querySelector(".evidence").hidden = !c;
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

  $("title").replaceChildren(c.brand, tag(c));
  $("reason").textContent =
    (reasons[c.reason] || c.reason) +
    " · " +
    (languages[c.lang] || c.lang) +
    (c.city ? " · " + c.city : "");
  $("link").hidden = !c.chat;
  if (c.chat) $("link").href = "/chat/" + c.chat;
  else $("link").removeAttribute("href");
  $("take").disabled = !["active", "waiting", "ops"].includes(c.state);

  evidence(c);

  const messages = [];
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
      messages.push(node("div", day, "day"));
    }
    const el = node("div", "", "message " + w);
    const card = node("div", "", "msgCard");
    const author = node(
      "div",
      { agent: "Relay AI", desk: "Operator", customer: "Customer" }[w],
      "author",
    );
    author.append(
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
    card.append(author, bubble);
    el.append(card);
    messages.push(el);
  }
  $("feed").replaceChildren(...messages);

  const human = c.state === "human";
  const simulate = !c.live && ["waiting", "active"].includes(c.state);
  const bottom = $("bottomBar");
  bottom.className = "bottom" + (human ? " humanMode" : simulate ? " simMode" : "");
  $("role").replaceChildren(
    icon(human ? "user" : "chat"),
    human
      ? "OPERATOR ACTIVE · Approved desk replies"
      : simulate
        ? "DEMO SIMULATOR · Reply as customer (testing only)"
        : c.live && ["waiting", "active", "ops"].includes(c.state)
          ? (states[c.state] || c.state) + " · Open Customer chat or click Take over"
          : states[c.state] || c.state,
  );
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
    $("sync").textContent = "Synced " + new Date().toLocaleTimeString("en-GB");
    $("mode").classList.remove("offline");
    $("layout").inert = false;
    return detail?.id === want;
  } catch {
    if (n === sequence) {
      $("sync").textContent = "Disconnected · retrying";
      $("mode").classList.add("offline");
      $("layout").inert = true;
    }
  }
}

async function act(op, text) {
  if (busy || !current) return;
  busy = true;
  const id = current.id;
  ++sequence;
  clearTimeout(timer);
  $("layout").inert = true;
  $("role").textContent = "Updating shipment…";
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

function setInspector(open) {
  const wasOpen = document.body.classList.contains("detailsOpen");
  document.body.classList.toggle("detailsOpen", open);
  $("info").setAttribute("aria-expanded", String(open));
  if (open) $("closeInfo").focus();
  else if (wasOpen) $("info").focus();
}
$("back").onclick = () => {
  setInspector(false);
  document.body.classList.remove("open");
  document.querySelector(".chosen")?.focus();
};
$("info").onclick = () => setInspector(true);
$("closeInfo").onclick = () => setInspector(false);
matchMedia("(max-width:1120px)").addEventListener("change", () => setInspector(false));
document.addEventListener("click", (e) => {
  if (!e.target.closest(".evidence,#info")) setInspector(false);
});
document.addEventListener("keydown", (e) => {
  if (document.querySelector("dialog[open]")) return;
  if (document.body.classList.contains("detailsOpen")) {
    if (e.key === "Escape") setInspector(false);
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
    switchView("desk");
    $("query").focus();
  }
});

load();
setInterval(() => {
  if (!busy && !document.hidden) load();
}, 5000);
