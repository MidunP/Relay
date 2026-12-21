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
let page = 1,
  sequence = 0,
  current = null,
  busy = false,
  timer,
  totals = {},
  signature = "";
for (const [key, label] of Object.entries(states)) $("filter").add(new Option(label, key));

// Customer text and TMS fields always enter the page as text nodes.
function node(tag, text = "", style = "") {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = style;
  return el;
}
function cost() {
  const v = $("spend").value;
  $("cost").textContent =
    v !== "" && Number(v) >= 0 && totals.rescued
      ? "₹" + (Number(v) / totals.rescued).toFixed(2) + " per provisional rescue"
      : "—";
}
$("spend").oninput = cost;
const paths = {
  caret: "M6 9l6 6 6-6",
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
  send: "M12 20V4m-7 7 7-7 7 7",
  x: "M6 6l12 12M6 18 18 6",
  package: "M3 7l9-5 9 5v10l-9 5-9-5zM3 7l9 5 9-5M12 12v10M8 4l9 5",
  chat: "M21 11c0 4-4 7-9 7h-1l-5 3 .7-4.4A7 7 0 0 1 3 11c0-4 4-7 9-7s9 3 9 7Z",
  check: "M21 11v1a9 9 0 1 1-6-8M9 11l3 3 9-10",
  trend: "M3 18l7-7 4 4 7-10M14 5h7v7",
  time: "M12 7v5l4 3M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0",
  globe: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2q-8 10 0 20 8-10 0-20",
  copy: "M8 8h12v13H8zM4 16V3h12",
};
function icon(name) {
  const slot = node("span");
  slot.innerHTML =
    '<svg class="ic" aria-hidden="true" viewBox="0 0 24 24"><path d="' + paths[name] + '"/></svg>';
  return slot.firstChild;
}
document.querySelectorAll("[data-icon]").forEach((el) => el.prepend(icon(el.dataset.icon)));
let selectedMetric = 2;
const compact = matchMedia("(max-width:700px), (max-height:690px)");
function expandOverview(open) {
  $("performance").hidden = !open;
  $("collapse").setAttribute("aria-expanded", String(open));
}
expandOverview(!compact.matches);
compact.addEventListener("change", () => expandOverview(!compact.matches));
$("collapse").onclick = () => expandOverview($("performance").hidden);

const tickLabel = (ts) =>
  new Date(ts * 1000).toLocaleTimeString("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Asia/Kolkata",
  });
function plot(a, label, index) {
  const graph = $("plot");
  graph.replaceChildren();
  if (!a.series.length) {
    graph.append(node("small", "Trends appear when shipments span at least a minute."));
    return;
  }
  const values = a.series.map((row) => row[index]);
  const suffix = ["", "", "%", " min"][index];
  const max = index === 2 ? 100 : Math.max(2, Math.ceil(Math.max(...values) / 2) * 2);
  const top = node("div", "", "plotHead");
  const value = node("span", "By opening time · IST");
  top.append(node("b", index === 2 ? "Provisional rescue rate" : label), value);
  const area = node("div", "", "area");
  const ticks = node("div", "", "ticks");
  const grid = node("div", "", "grid");
  const unit = (n) => (n == null ? "No data" : n + suffix);
  for (const v of [max, max / 2, 0]) grid.append(node("span", unit(v)));
  const step = (a.end - a.start) / values.length;
  const time = (i) => a.start + step * i;
  const format =
    a.end - a.start > 86400
      ? (ts) =>
          new Date(ts * 1000).toLocaleDateString("en-GB", {
            day: "numeric",
            month: "short",
            timeZone: "Asia/Kolkata",
          })
      : tickLabel;
  for (const i of [0, 3, 6, 9, 12]) ticks.append(node("span", format(time(i))));
  // Draw each continuous run independently. A missing interval isn't a zero.
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 600 100");
  svg.setAttribute("preserveAspectRatio", "none");
  svg.setAttribute("aria-hidden", "true");
  let path = "",
    start = 0;
  let markup =
    '<defs><linearGradient id="shade" x2="0" y2="1"><stop stop-color="currentColor" stop-opacity=".23"/><stop offset="1" stop-color="currentColor" stop-opacity=".01"/></linearGradient></defs>';
  const probes = node("div", "", "probes");
  probes.tabIndex = 0;
  probes.setAttribute("role", "slider");
  probes.setAttribute("aria-label", label + " by opening time, IST");
  probes.setAttribute("aria-valuemin", "1");
  probes.setAttribute("aria-valuemax", String(values.length));
  let cursor = values.length - 1;
  function highlight(i) {
    cursor = Math.max(0, Math.min(i, values.length - 1));
    const active = probes.children[cursor];
    probes.setAttribute("aria-valuenow", String(cursor + 1));
    probes.setAttribute("aria-valuetext", active.dataset.reading);
    for (const child of probes.children) child.classList.toggle("current", child === active);
    value.textContent = active.dataset.reading;
  }
  probes.onfocus = () => highlight(cursor);
  probes.onkeydown = (e) => {
    const keys = {
      ArrowRight: cursor + 1,
      ArrowUp: cursor + 1,
      ArrowLeft: cursor - 1,
      ArrowDown: cursor - 1,
      Home: 0,
      End: values.length - 1,
    };
    if (Object.hasOwn(keys, e.key)) {
      e.preventDefault();
      highlight(keys[e.key]);
    }
  };
  values.forEach((v, i) => {
    const x = 25 + 50 * i,
      y = 100 - (100 * v) / max;
    if (v != null) {
      if (!path) {
        start = x;
        path = "M" + x + " " + y;
      } else
        path +=
          " C" +
          (x - 27) +
          " " +
          (100 - (100 * values[i - 1]) / max) +
          " " +
          (x - 23) +
          " " +
          y +
          " " +
          x +
          " " +
          y;
      if (values[i + 1] == null) {
        markup +=
          '<path fill="url(#shade)" d="' +
          path +
          " V100 H" +
          start +
          'Z"/><path d="' +
          path +
          '" fill="none" stroke="currentColor" stroke-width="2.5" vector-effect="non-scaling-stroke"/>';
        path = "";
      }
    }
    const probe = node("span");
    const date = format(time(i)) + " – " + format(time(i + 1)) + " · " + unit(v);
    probe.dataset.reading = date;
    probe.onpointerenter = () => highlight(i);
    if (v != null) {
      const dot = node("i");
      dot.style.top = y + "%";
      if (i === values.length - 1 || (values[i - 1] == null && values[i + 1] == null))
        dot.className = "point";
      probe.append(dot);
    }
    probes.append(probe);
  });
  svg.innerHTML = markup;
  function resetProbe() {
    for (const child of probes.children) child.classList.remove("current");
    value.textContent = "By opening time · IST";
  }
  highlight(cursor);
  resetProbe();
  probes.onblur = resetProbe;
  probes.onpointerleave = () => {
    if (document.activeElement !== probes) resetProbe();
  };
  area.append(grid, svg, probes);
  graph.append(top, area, ticks);
}
function overview(cards, a) {
  $("range").textContent = a.start ? stamp(a.start) + " – " + stamp(a.end) : "";
  const buttons = cards.map(([label, total, hint], index) => {
    const button = node("button", "", "kpi");
    button.title = hint;
    button.append(node("span", label), node("strong", total), node("small", hint));
    button.onclick = () => select(index);
    return button;
  });
  function select(i) {
    selectedMetric = i;
    buttons.forEach((b, j) => b.setAttribute("aria-pressed", i === j));
    plot(a, cards[i][0], i);
  }
  $("kpis").replaceChildren(...buttons);
  select(selectedMetric);
}
let lastStats = "";
function metrics(m, a) {
  const key = JSON.stringify([m, a]);
  if (lastStats === key) return;
  totals = m;
  cost();
  const cards = [
    ["Contacted", m.contacts, "Opening messages"],
    ["Resolved", m.resolved, "Confirmed outcomes"],
    [
      "Rescue rate",
      m.contacts ? +((100 * m.rescued) / m.contacts).toFixed(1) + "%" : "—",
      m.rescued + " provisional rescues",
    ],
    ["Median resolution", m.median == null ? "—" : m.median + " min", "Opening to confirmation"],
  ];
  overview(cards, a);
  $("metrics").replaceChildren(
    ...cards.map(([label, value, hint]) => {
      const el = node("div", "", "metric");

      const head = node("span", label, "label");

      el.append(head, node("strong", value), node("small", hint));

      return el;
    }),
  );
  $("period").textContent =
    m.contacts && a.start
      ? m.contacts + " contacts · " + stamp(a.start) + " – " + stamp(a.end)
      : m.contacts + " contacts";
  $("breakdown").replaceChildren();
  for (const [title, counts, labels] of [
    ["Status", a.states, states],
    ["Failure reason", a.reasons, reasons],
  ]) {
    $("breakdown").append(node("h3", title));
    for (const [key, n] of Object.entries(counts).sort((a, b) => b[1] - a[1])) {
      const row = node("div", "", "chartrow"),
        track = node("div", "", "track"),
        bar = node("div");
      bar.style.width =
        (100 * n) /
          Math.max(
            1,
            Object.values(counts).reduce((a, b) => a + b, 0),
          ) +
        "%";
      track.append(bar);
      row.append(node("span", labels[key] || key), track, node("b", n));
      $("breakdown").append(row);
    }
  }
  if (a.series.length) {
    const trend = node("div", "", "trend");
    const peak = Math.max(1, ...a.series.map((row) => row[0]));
    for (const [contacts, resolved] of a.series) {
      const group = node("div", "", "periodBar");
      group.title = contacts + " contacted, " + resolved + " resolved";
      const bar = node("div");
      bar.style.height = (100 * contacts) / peak + "%";
      const portion = node("span");
      portion.style.height = (100 * resolved) / Math.max(contacts, 1) + "%";
      bar.append(portion);
      group.append(bar);
      trend.append(group);
    }
    $("breakdown").prepend(
      node("h3", "Contacted and resolved"),
      node("small", "Each bar shows contacts. The purple section shows how many were resolved."),
      trend,
    );
    const details = node("details"),
      table = node("table");
    details.append(node("summary", "View chart values"), table);
    const header = table.createTHead().insertRow();
    for (const label of ["Start (IST)", "Contacted", "Resolved", "Rescue rate", "Median"]) {
      header.append(node("th", label));
    }
    const body = table.createTBody();
    a.series.forEach(([contacts, resolved, rate, minutes], index) => {
      const start = a.start + ((a.end - a.start) * index) / a.series.length;
      const row = body.insertRow();
      row.append(
        node("th", stamp(start).replace(" IST", "")),
        node("td", contacts),
        node("td", resolved),
        node("td", rate == null ? "—" : rate + "%"),
        node("td", minutes == null ? "—" : minutes + " min"),
      );
    });
    $("breakdown").append(details);
  }
  lastStats = key;
}
function showReport() {
  $("report").showModal();
}
function tag(c) {
  return node("em", states[c.state], "tag " + c.state);
}
let lastQueue = "";
function openConversation() {
  document.body.classList.add("open");
  if (matchMedia("(max-width:700px)").matches) {
    $("back").focus({ preventScroll: true });
    $("feed").scrollTop = $("feed").scrollHeight;
  }
}
function queue(data, chosen) {
  page = data.page;
  const reviewCount = data.analytics.states.ops || 0;
  const reviewing = $("filter").value === "ops";
  $("reviewQueue").replaceChildren("Needs review", node("span", reviewCount));
  $("all").setAttribute("aria-pressed", String(!$("filter").value));
  $("reviewQueue").setAttribute("aria-pressed", String(reviewing));
  $("mode").querySelector("span").textContent = data.simulation ? "Demo workspace" : "TMS sandbox";
  $("environment").textContent =
    (data.simulation ? "Synthetic shipments and simulated writes. " : "Connected to TMS sandbox. ") +
    (data.semantic_enabled ? "Local language model enabled." : "Rules engine enabled.");
  $("new").hidden = !data.simulation;
  $("count").textContent = data.total;
  $("pages").textContent = "Page " + page + " of " + data.pages;
  $("prev").disabled = page <= 1;
  $("next").disabled = page >= data.pages;
  $("empty").hidden = !!chosen;
  const key = JSON.stringify([data.items, chosen]);
  if (lastQueue === key) return;
  const focus = document.activeElement.dataset.shipment;
  const items = data.items.map((c) => {
    const item = node("button", "", "item" + (chosen === c.id ? " chosen" : ""));
    item.dataset.shipment = c.id;
    item.setAttribute("aria-pressed", chosen === c.id);
    const line = node("div", "", "line"),
      detail = node("div", "", "data");
    line.append(node("b", c.brand), tag(c));
    detail.append(
      line,
      node("div", reasons[c.reason] || c.reason, "issue"),
      node("small", c.awb + " · " + (languages[c.lang] || c.lang)),
    );
    const monogram = node("span", Array.from(c.brand)[0]?.toUpperCase() || "·", "monogram");
    monogram.setAttribute("aria-hidden", "true");
    item.append(monogram, detail);
    item.onclick = async () => {
      if (await load(c.id)) {
        openConversation();
      }
    };
    item.onkeydown = (e) => {
      if (["ArrowDown", "ArrowUp"].includes(e.key)) {
        e.preventDefault();
        (e.key === "ArrowDown" ? item.nextElementSibling : item.previousElementSibling)?.focus();
      }
    };
    return item;
  });
  $("queue").replaceChildren(...(items.length ? items : [node("p", "No matching shipments", "pad")]));
  items.find((el) => el.dataset.shipment === focus)?.focus({ preventScroll: true });
  lastQueue = key;
}
function evidence(c) {
  const facts = node("dl");
  $("carrier").textContent = c.brand;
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
  const status = c.retry
    ? "Retry pending"
    : c.pending
      ? "Awaiting confirmation"
      : ack
        ? c.live
          ? "TMS acknowledged"
          : "Simulated acknowledgement"
        : "No acknowledgement";
  for (const [label, value, name] of [
    ["Language", languages[c.lang], "globe"],
    ["Issue", reasons[c.reason] || c.reason, "info"],
    ["Write status", status, "refresh"],
    ["Attempt", c.incident?.attempt || null, "trend"],
  ]) {
    if (value == null) continue;
    const row = node("div", "", "fact"),
      dt = node("dt", label),
      dd = node("dd", value);
    dt.prepend(icon(name));
    row.append(dt, dd);
    facts.append(row);
  }
  const policy = node("details");
  policy.open = !!$("facts").querySelector("details[open]");
  policy.append(
    node("summary", "Brand policy"),
    node("p", c.policy.tone + " greeting · " + c.policy.languages.map((l) => languages[l]).join(", ")),
    node("p", c.policy.actions.map((a) => actions[a]).join(" · ") || "Desk only"),
  );
  $("facts").replaceChildren(facts, policy);
  if (c.inference) {
    const label = c.inference.accepted ? c.inference.label.replaceAll("_", " ") : "No clear match";
    $("facts").append(
      node("small", "Local language model · " + label + " · similarity " + c.inference.score.toFixed(2)),
    );
  }
  const events = c.events
    .map(([ts, w, t], i) => {
      const ok = w === "system" && t.startsWith("Acknowledged");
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
                ? "Conversation started"
                : c.pending && i === c.events.length - 1
                  ? "Confirmation requested · " + actions[c.pending]
                  : "Agent replied";
      const el = node(
        "div",
        label,
        "event " + (ok ? "success" : w === "customer" ? "customerEvent" : w),
      );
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
  $("reason").textContent = (reasons[c.reason] || c.reason) + " · " + languages[c.lang];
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
    const el = node("div", "", "message " + w),
      wrap = node("div");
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
      const date = new Date(t.slice(0, 10));
      badge.append(
        node("small", date.toLocaleString("en-GB", { ...tz, month: "short" })),
        node("b", date.getUTCDate()),
      );
      badge.setAttribute("aria-hidden", "true");
      const summary = node("div", "", "slot");
      const description = node("div");
      const [day, period] = when.split(" · ");
      description.append(node("strong", day), node("span", period + " · IST"));
      summary.append(badge, description);
      bubble.replaceChildren(summary, rest.join("\n"));
    }
    wrap.append(author, bubble);
    if (w === "agent") {
      const avatar = node("span", "", "agentMark");
      avatar.append(document.querySelector(".logo svg").cloneNode(true));
      el.append(avatar);
    }
    el.append(wrap);
    messages.push(el);
  }
  $("feed").replaceChildren(...messages);

  const human = c.state === "human";
  const simulate = !c.live && ["waiting", "active"].includes(c.state);
  $("role").replaceChildren(
    icon(human ? "user" : "chat"),
    human ? "Operator replies" : simulate ? "Reply as customer" : states[c.state],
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
      "/api/list?" + new URLSearchParams({ page, q: $("query").value, state: $("filter").value }),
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
$("query").oninput = $("filter").onchange = () => {
  clearTimeout(timer);
  timer = setTimeout(() => flip(1), 180);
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
    $("notice").textContent = "Unable to create demo.";
  } finally {
    busy = false;
  }
};
load();
setInterval(() => {
  if (!busy && !document.hidden) load();
}, 5000);
$("analytics").onclick = showReport;
$("help").onclick = $("mode").onclick = () => $("guide").showModal();
document
  .querySelectorAll(".dismiss")
  .forEach((btn) => (btn.onclick = () => btn.closest("dialog").close()));
$("refresh").onclick = () => load();
$("filterbtn").onclick = () => {
  $("filters").hidden = !$("filters").hidden;
  $("filterbtn").setAttribute("aria-expanded", !$("filters").hidden);
};
$("filter").addEventListener("change", () => $("filterbtn").classList.toggle("on", !!$("filter").value));
$("all").onclick =
  $("deskTab").onclick =
  $("reset").onclick =
  $("clear").onclick =
    () => {
      $("query").value = $("filter").value = "";
      $("filterbtn").classList.remove("on");
      $("filters").hidden = true;
      $("filterbtn").setAttribute("aria-expanded", "false");
      flip(1);
    };
const inspector = document.querySelector(".evidence");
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
matchMedia("(max-width:1050px)").addEventListener("change", () => setInspector(false));
document.addEventListener("click", (e) => {
  if (!e.target.closest(".evidence,#info")) setInspector(false);
});
document.addEventListener("keydown", (e) => {
  if (document.querySelector("dialog[open]")) return;
  if (document.body.classList.contains("detailsOpen")) {
    if (e.key === "Escape") setInspector(false);
    if (e.key === "Tab") {
      const controls = [...inspector.querySelectorAll("button,summary")].filter(
        (el) => el.getClientRects().length,
      );
      const first = controls[0],
        last = controls.at(-1);
      if (document.activeElement === (e.shiftKey ? first : last)) {
        e.preventDefault();
        (e.shiftKey ? last : first).focus();
      }
    }
    return;
  }
  if (e.key === "/" && !e.target.matches("input,select")) {
    e.preventDefault();
    $("back").click();
    $("query").focus();
  }
});
