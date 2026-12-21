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
  grid: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  chart: "M4 20V10m7 10V4m7 16v-7",
  help: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 4 3q-1 .4-1 2m0 3v.1",
  refresh: "M21 4v6h-6M3 20v-6h6M21 10A9 9 0 0 0 4 8m-1 6a9 9 0 0 0 17 2",
  plus: "M12 4v16M4 12h16",
  filter: "M3 7h4m4 0h10M3 17h10m4 0h4M7 5h4v4H7zM13 15h4v4h-4z",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0m-2 5 6 6",
  left: "M15 6l-6 6 6 6",
  right: "M9 6l6 6-6 6",
  info: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 11v6m0-10v.2",
  external: "M14 3h7v7m0-7L10 14M9 5H4v15h15v-5",
  user: "M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0M4 21a8 7 0 0 1 16 0",
  send: "M3 10 21 3l-7 18-3-8zM11 13 21 3",
  x: "M6 6l12 12M6 18 18 6",
  package: "M3 7l9-5 9 5v10l-9 5-9-5zM3 7l9 5 9-5M12 12v10M8 4l9 5",
  chat: "M3 4h18v13H9l-6 4z M7 9h10M7 13h6",
  check: "M21 11v1a9 9 0 1 1-6-8M9 11l3 3 9-10",
  trend: "M3 18l7-7 4 4 7-10M14 5h7v7",
  time: "M12 7v5l4 3M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0",
  globe: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2q-8 10 0 20 8-10 0-20",
  copy: "M8 8h12v13H8zM4 16V3h12",
  ai: "M10 3Q10 12 1 13Q10 13 10 22Q11 13 19 13Q10 12 10 3M19 2v6m-3-3h6",
};
function icon(name) {
  const slot = node("span");
  slot.innerHTML =
    '<svg class="ic" aria-hidden="true" viewBox="0 0 24 24"><path d="' + paths[name] + '"/></svg>';
  return slot.firstChild;
}
document.querySelectorAll("[data-icon]").forEach((el) => el.prepend(icon(el.dataset.icon)));
function pill(name) {
  const el = node("span", "", "pill");
  el.append(icon(name));
  return el;
}
function spark(values, i) {
  const good = values.filter((x) => x != null);
  if (good.length < 2) return "";
  const min = Math.min(...good),
    range = Math.max(...good) - min;
  const points = values.map((v, j) =>
    v == null ? null : [2 + 10 * j, range ? 36 - (31 * (v - min)) / range : 20],
  );
  let line = "",
    fill = "";
  points.forEach((p, j) => {
    if (!p) return;
    const prev = points[j - 1];
    const part = prev
      ? " C" + (p[0] - 5) + " " + prev[1] + " " + (p[0] - 5) + " " + p[1] + " " + p
      : " M" + p;
    line += part;
    fill += prev ? part : "M" + p[0] + " 48 L" + p;
    if (!points[j + 1]) fill += " L" + p[0] + " 48Z";
  });
  return (
    '<svg class="spark" aria-hidden="true" viewBox="0 0 114 48"><defs><linearGradient id="g' +
    i +
    '" x2="0" y2="1"><stop stop-color="currentColor" stop-opacity=".22"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs><path fill="url(#g' +
    i +
    ')" d="' +
    fill +
    '"/><path stroke="currentColor" stroke-width="2.3" fill="none" d="' +
    line +
    '"/></svg>'
  );
}
let lastStats = "";
function metrics(m, a) {
  const key = JSON.stringify([m, a]);
  if (lastStats === key) return;
  totals = m;
  cost();
  const cards = [
    ["Contacted", m.contacts, "Opening messages", "chat", "#5354dd", "#ebedff"],
    ["Resolved", m.resolved, "Confirmed outcomes", "check", "#099c77", "#dff7ee"],
    [
      "Rescue rate",
      m.contacts ? +((100 * m.rescued) / m.contacts).toFixed(1) + "%" : "—",
      m.rescued + " provisional rescues",
      "trend",
      "#9355df",
      "#f3eaff",
    ],
    [
      "Median resolution",
      m.median == null ? "—" : m.median + " min",
      "Opening to confirmation",
      "time",
      "#eb8d23",
      "#fff1dc",
    ],
  ];
  $("metrics").replaceChildren(
    ...cards.map(([label, value, hint, name, tone, tint], i) => {
      const el = node("button", "", "metric");
      el.style.setProperty("--tone", tone);
      el.style.setProperty("--tint", tint);
      el.innerHTML = spark(
        a.series.map((row) => row[i]),
        i,
      );
      const head = node("span", label, "label");
      head.prepend(pill(name));
      el.append(head, node("strong", value), node("small", hint));
      el.onclick = showReport;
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
  lastStats = key;
}
function showReport() {
  $("report").showModal();
}
function tag(c) {
  return node("em", states[c.state], "tag " + c.state);
}
let lastQueue = "";
function queue(data, chosen) {
  page = data.page;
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
  const palette = [
    ["#eeeaff", "#7452c8"],
    ["#ffe8ed", "#bf456c"],
    ["#dcf4ed", "#0e846c"],
    ["#ffefdc", "#b16a1d"],
    ["#e4efff", "#3465c3"],
  ];
  const items = data.items.map((c) => {
    const item = node("button", "", "item" + (chosen === c.id ? " chosen" : ""));
    item.dataset.shipment = c.id;
    item.setAttribute("aria-pressed", chosen === c.id);
    const mark = node("span", Array.from(c.brand)[0]?.toUpperCase(), "mark");
    const [bg, fg] = palette[c.brand.codePointAt(0) % palette.length] || palette[0];
    mark.style.setProperty("--tile", bg);
    mark.style.setProperty("--initial", fg);
    mark.setAttribute("aria-hidden", "true");
    const line = node("div", "", "line"),
      detail = node("div", "", "data");
    line.append(node("b", c.brand), tag(c));
    detail.append(line, node("small", c.awb), node("div", reasons[c.reason] || c.reason, "issue"));
    item.append(mark, detail);
    item.onclick = async () => {
      if (await load(c.id)) document.body.classList.add("open");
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
    ["AWB", c.awb, "package"],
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
    if (label === "AWB" && navigator.clipboard) {
      const copy = node("button", value);
      copy.append(icon("copy"));
      copy.title = "Copy AWB";
      copy.onclick = async () => {
        try {
          await navigator.clipboard.writeText(value);
          copy.replaceChildren(value, icon("check"));
        } catch {
          dd.textContent = value;
        }
      };
      dd.replaceChildren(copy);
    }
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
      el.prepend(
        pill(
          ok
            ? "check"
            : w === "system"
              ? "info"
              : w === "customer"
                ? "chat"
                : w === "desk"
                  ? "user"
                  : "ai",
        ),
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
  $("reason").textContent = c.awb + " · " + (reasons[c.reason] || c.reason);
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
    if (w !== "customer") {
      const avatar = node("span", "", "avatar");
      avatar.append(icon(w === "agent" ? "ai" : "user"));
      el.append(avatar);
    }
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
        /^(\d{4}-\d\d-\d\d) (morning|afternoon|evening) — /,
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
    wrap.append(author, node("div", text, "bubble"));
    el.append(wrap);
    messages.push(el);
  }
  $("feed").replaceChildren(...messages);
  $("feed").scrollTop = $("feed").scrollHeight;
  const human = c.state === "human";
  const simulate = !c.live && ["waiting", "active"].includes(c.state);
  $("role").replaceChildren(
    icon(human ? "user" : "chat"),
    human ? "Operator replies" : simulate ? "Customer simulator" : states[c.state],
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
    document.querySelector(".live").textContent = "●  Live";
    $("layout").inert = false;
    return detail?.id === want;
  } catch {
    if (n === sequence) {
      $("sync").textContent = "Disconnected · retrying";
      document.querySelector(".live").textContent = "Offline";
      $("layout").inert = true;
    }
  }
}
async function act(op, text) {
  if (busy || !current) return;
  busy = true;
  const id = current.id;
  $("layout").inert = true;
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
    page = 1;
    if (await load(c.id)) document.body.classList.add("open");
    $("dialog").close();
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
$("deskTab").onclick =
  $("reset").onclick =
  $("clear").onclick =
    () => {
      $("query").value = $("filter").value = "";
      $("filterbtn").classList.remove("on");
      flip(1);
    };
$("back").onclick = () => document.body.classList.remove("open", "detailsOpen");
$("info").onclick = () => document.body.classList.add("detailsOpen");
$("closeInfo").onclick = () => document.body.classList.remove("detailsOpen");
document.addEventListener("click", (e) => {
  if (!e.target.closest(".evidence,#info")) document.body.classList.remove("detailsOpen");
});
document.addEventListener("keydown", (e) => {
  if (document.querySelector("dialog[open]")) return;
  if (e.key === "Escape") document.body.classList.remove("detailsOpen");
  if (e.key === "/" && !e.target.matches("input,select")) {
    e.preventDefault();
    $("back").click();
    $("query").focus();
  }
});
