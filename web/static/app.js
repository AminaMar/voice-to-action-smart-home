/* Smart Home AI — front end.
 * Plain JavaScript, no library, no external request.
 * It only talks to the local Flask server (web/app.py) running on this PC:
 *   GET  /api/health     GET  /api/devices
 *   POST /api/command    POST /api/listen
 */
(() => {
  "use strict";

  const ROOMS = [
    ["living_room", "Living Room"],
    ["bedroom", "Bedroom"],
    ["kitchen", "Kitchen"],
  ];
  const TYPES = [
    ["light", "Lights", "Light"],
    ["fan", "Fans", "Fan"],
    ["thermostat", "Thermostats", "Thermostat"],
    ["switch", "Switches", "Switch"],
  ];
  const SINGULAR = Object.fromEntries(TYPES.map(([key, , one]) => [key, one]));
  const OFF_STATES = ["off", "unavailable", "unknown"];

  const HEALTH_EVERY_MS = 10000;
  const DEVICES_EVERY_MS = 5000;
  const LISTEN_SECONDS = 5;
  const HISTORY_MAX = 50;

  const state = {
    checked: false,   // first health check done
    backend: false,   // local server reachable
    stt: false,       // Faster-Whisper usable
    busy: false,
    devices: null,    // list from /api/devices, or null
    devicesError: null,
    history: [],
    activeId: null,
    nextId: 1,
    lastStates: {},   // entity_id -> last known state (to flash changed tiles)
  };

  // ---------------------------------------------------------------- helpers

  const $ = (id) => document.getElementById(id);

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  const SVG_NS = "http://www.w3.org/2000/svg";
  function svgUse(href, viewBox) {
    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("aria-hidden", "true");
    if (viewBox) svg.setAttribute("viewBox", viewBox);
    const use = document.createElementNS(SVG_NS, "use");
    use.setAttribute("href", href);
    svg.append(use);
    return svg;
  }
  const icon = (name) => svgUse("#i-" + name);

  const pad = (n) => String(n).padStart(2, "0");
  const fmtTime = (d) => `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
  const fmtS = (n) => (typeof n === "number" ? n.toFixed(2) + " s" : "—");

  async function api(path, options, timeoutMs) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs || 15000);
    try {
      const res = await fetch(path, {
        ...(options || {}),
        signal: ctrl.signal,
        headers: { "Content-Type": "application/json" },
      });
      let data = null;
      try { data = await res.json(); } catch (e) { /* not JSON */ }
      return { ok: res.ok, status: res.status, data };
    } finally {
      clearTimeout(timer);
    }
  }

  // ------------------------------------------------------------ status bar

  function setPill(id, pillState, value) {
    const pill = $(id);
    if (!pill) return;
    pill.dataset.state = pillState;
    const v = pill.querySelector(".pill-value");
    if (v) v.textContent = value;
  }

  function setBackend(up, health) {
    state.checked = true;
    state.backend = up;
    state.stt = !!(up && health && health.stt && health.stt.available);

    if (up && health) {
      setPill("st-backend", "ok", "online");
      const ha = health.home_assistant || {};
      setPill("st-ha", ha.reachable ? "ok" : "down", ha.reachable ? "connected" : (ha.message || "unreachable"));
      setPill("st-stt", state.stt ? "ok" : "warn",
        state.stt ? "Whisper " + (health.whisper_model || "") : "unavailable");
    } else {
      setPill("st-backend", "down", "offline");
      setPill("st-ha", "", "—");
      setPill("st-stt", "", "—");
      state.devices = null;
      state.devicesError = null;
    }
    $("offline-banner").hidden = up;
    updateComposer();
    if (up) refreshDevices(); else renderDevices();
  }

  let healthInFlight = false;  // never stack health checks if the server is slow

  async function checkHealth() {
    if (healthInFlight) return;
    healthInFlight = true;
    try {
      const { ok, data } = await api("/api/health", {}, 15000);
      if (!ok || !data) throw new Error("bad health answer");
      setBackend(true, data);
    } catch (e) {
      setBackend(false, null);
    } finally {
      healthInFlight = false;
    }
  }

  function updateClock() {
    const d = new Date();
    $("clock").textContent = `${pad(d.getHours())}:${pad(d.getMinutes())}`;
  }

  // ---------------------------------------------------------------- devices

  const isOn = (d) => d.available && !!d.state && !OFF_STATES.includes(d.state);
  const hasData = () => state.backend && Array.isArray(state.devices) && !state.devicesError;

  async function refreshDevices() {
    if (!state.backend) return;
    try {
      const { ok, data } = await api("/api/devices", {}, 6000);
      if (!ok || !data) throw new Error("bad devices answer");
      state.devices = data.devices || [];
      state.devicesError = data.error || null;
    } catch (e) {
      state.devices = null;
      state.devicesError = "Cannot read the devices";
    }
    renderDevices();
  }

  function renderDevices() {
    renderOverview();
    renderRooms();
    const note = $("devices-note");
    if (!state.checked) note.textContent = "Waiting for backend…";
    else if (!state.backend) note.textContent = "Backend offline — no device information";
    else if (state.devicesError) note.textContent = state.devicesError;
    else note.textContent = "Live from Home Assistant · updated " + fmtTime(new Date());
  }

  function renderOverview() {
    const box = $("overview");
    box.replaceChildren();
    const list = hasData() ? state.devices : null;

    for (const [type, label] of TYPES) {
      const card = el("div", "ov-card");
      card.dataset.type = type;

      const top = el("div", "ov-top");
      top.append(el("span", "ov-name", label));
      const ic = el("span", "ov-icon");
      ic.append(icon(type));
      top.append(ic);
      card.append(top);

      const big = el("div", "ov-big");
      const sub = el("div", "ov-sub");

      if (!list) {
        big.textContent = "—";
        sub.textContent = "No data";
      } else {
        const ofType = list.filter((d) => d.device === type);
        const online = ofType.filter((d) => d.available);
        if (type === "thermostat") {
          const t = online.map((d) => d.attributes && d.attributes.temperature).find((x) => typeof x === "number");
          big.textContent = typeof t === "number" ? String(t) : "—";
          big.append(el("small", null, "°C target"));
        } else {
          big.textContent = String(online.filter(isOn).length);
          big.append(el("small", null, "/ " + ofType.length + " on"));
        }
        sub.textContent = online.length + " of " + ofType.length + " online";
      }
      card.append(big, sub);
      box.append(card);
    }
  }

  function makeTile(d) {
    const tile = el("li", "tile");
    tile.dataset.type = d.device;
    tile.dataset.entity = d.entity_id;
    tile.dataset.on = String(isOn(d));
    tile.dataset.unavailable = String(!d.available);

    const ic = el("div", "t-icon");
    ic.append(icon(d.device));

    const text = el("div");
    text.append(el("div", "t-name", SINGULAR[d.device] || d.device));
    text.append(el("div", "t-meta", d.entity_id));

    const attrs = d.attributes || {};
    if (d.device === "light" && isOn(d) && typeof attrs.brightness === "number") {
      const pct = Math.max(0, Math.min(100, Math.round((attrs.brightness / 255) * 100)));
      const bar = el("div", "bar");
      const fill = el("span");
      fill.style.width = pct + "%";
      bar.append(fill);
      text.append(bar);
    }

    let label = d.available ? d.state : "no data";
    if (d.device === "thermostat" && d.available && typeof attrs.temperature === "number") {
      label = attrs.temperature + "°";
    }
    tile.append(ic, text, el("span", "t-state", String(label)));
    return tile;
  }

  function renderRooms() {
    const box = $("rooms");
    box.replaceChildren();
    const list = hasData() ? state.devices : null;

    for (const [roomKey, roomLabel] of ROOMS) {
      const items = list ? list.filter((d) => d.room === roomKey) : [];
      const sec = el("section", "panel room");
      sec.dataset.room = roomKey;

      const art = el("div", "room-art");
      art.setAttribute("aria-hidden", "true");
      const artSvg = svgUse("#art-" + roomKey, "0 0 160 90");
      artSvg.setAttribute("preserveAspectRatio", "xMidYMax slice");
      art.append(artSvg);
      sec.append(art);

      const head = el("div", "panel-head");
      head.append(el("h3", null, roomLabel));
      head.append(el("span", "room-count",
        list ? items.length + (items.length === 1 ? " device" : " devices") : ""));
      sec.append(head);

      const ul = el("ul", "room-list");
      if (!list) {
        ul.append(el("li", "room-empty", state.backend ? "No data" : "Backend offline"));
      } else if (!items.length) {
        ul.append(el("li", "room-empty", "No device in this room"));
      } else {
        for (const d of items) {
          const tile = makeTile(d);
          const before = state.lastStates[d.entity_id];
          if (before !== undefined && before !== d.state) tile.classList.add("flash");
          state.lastStates[d.entity_id] = d.state;
          ul.append(tile);
        }
      }
      sec.append(ul);
      box.append(sec);
    }
  }

  // ------------------------------------------------------------------- chat

  function scrollChat() {
    const chat = $("chat");
    chat.scrollTop = chat.scrollHeight;
  }

  function addBubble(role, text, opts) {
    const o = opts || {};
    const b = el("div", "bubble " + role);
    if (o.via === "voice") b.append(el("span", "via", "🎙 voice"));
    b.append(document.createTextNode(text));
    if (o.meta && o.meta.length) {
      const m = el("div", "b-meta");
      m.append(...o.meta);
      b.append(m);
    }
    if (o.time) b.append(el("div", "b-time", o.time));
    $("chat").append(b);
    scrollChat();
    return b;
  }

  function addTyping(label) {
    const b = el("div", "bubble assistant");
    const t = el("span", "typing");
    t.append(el("span"), el("span"), el("span"), el("em", null, label));
    b.append(t);
    $("chat").append(b);
    scrollChat();
    return b;
  }

  function statusBadge(status) {
    return el("span", "status-badge s-" + status, status);
  }

  function execBadge(r) {
    if (!r.executed) return el("span", "exec-badge", "nothing sent");
    return r.ok
      ? el("span", "exec-badge ok", "done ✓")
      : el("span", "exec-badge fail", "failed ✕");
  }

  function setBusy(busy) {
    state.busy = busy;
    updateComposer();
  }

  function updateComposer() {
    const off = !state.backend;
    $("chat-panel").dataset.busy = String(state.busy);
    $("send").disabled = state.busy || off;
    $("mic").disabled = state.busy || off;
    $("input").disabled = off;
    $("input").placeholder = off ? "Backend offline" : "Type a command…";
    document.querySelectorAll("#chips .chip").forEach((c) => { c.disabled = state.busy || off; });
    const showVoice = state.backend && state.stt;
    $("mic").hidden = !showVoice;
    $("lang-wrap").hidden = !showVoice;
  }

  function showResult(r, via) {
    const entry = { id: state.nextId++, time: new Date(), via, result: r };
    state.history.unshift(entry);
    if (state.history.length > HISTORY_MAX) state.history.pop();
    state.activeId = entry.id;

    addBubble("assistant", r.message || "…", {
      meta: [statusBadge(r.status), execBadge(r)],
      time: fmtS(r.timings && r.timings.total_s),
    });
    renderNlu(entry);
    renderHistory();
  }

  async function runText(text, via) {
    text = (text || "").trim();
    if (!text || state.busy || !state.backend) return;
    addBubble("user", text, { via: via || "typed" });
    setBusy(true);
    const typing = addTyping("Understanding…");
    try {
      const { ok, data } = await api("/api/command",
        { method: "POST", body: JSON.stringify({ text }) }, 120000);
      typing.remove();
      if (!ok || !data) throw new Error("server error");
      showResult(data, via || "typed");
    } catch (e) {
      typing.remove();
      addBubble("system", "I could not reach the local server. Check that python web\\app.py is still running.");
      checkHealth();
    } finally {
      setBusy(false);
      refreshDevices();
    }
  }

  async function listen() {
    if (state.busy || !state.backend || !state.stt) return;
    setBusy(true);
    $("mic").classList.add("recording");
    const typing = addTyping("Listening for " + LISTEN_SECONDS + " s — speak now");
    try {
      const { ok, data } = await api("/api/listen", {
        method: "POST",
        body: JSON.stringify({ lang: $("lang").value, seconds: LISTEN_SECONDS }),
      }, 180000);
      typing.remove();
      if (!ok || !data || data.error) {
        const why = (data && (data.detail || data.error)) || "unknown error";
        addBubble("system", "Voice input failed: " + why);
        return;
      }
      if (!data.heard) {
        addBubble("system", "I did not hear anything. Try again, closer to the microphone.");
        return;
      }
      addBubble("user", data.heard, { via: "voice" });
      if (data.result) showResult(data.result, "voice");
    } catch (e) {
      typing.remove();
      addBubble("system", "I could not reach the local server for voice input.");
      checkHealth();
    } finally {
      $("mic").classList.remove("recording");
      setBusy(false);
      refreshDevices();
    }
  }

  // ------------------------------------------------------------ NLU result

  function highlightJson(obj) {
    const text = JSON.stringify(obj, null, 2)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    return text.replace(
      /("(?:\\.|[^"\\])*")(\s*:)?|\b(true|false|null)\b|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?/g,
      (m, str, colon, lit) => {
        if (str) return colon ? `<span class="jk">${str}</span>${colon}` : `<span class="js">${str}</span>`;
        if (lit) return `<span class="jl">${m}</span>`;
        return `<span class="jn">${m}</span>`;
      });
  }

  function renderNluEmpty() {
    const body = $("nlu-body");
    body.replaceChildren();
    const empty = el("div", "empty");
    empty.append("Send a command to see how ");
    empty.append(el("code", null, "nlu.handler.handle()"));
    empty.append(" understood it.");
    body.append(empty);
    $("nlu-when").textContent = "";
  }

  function msgRow(key, value) {
    const row = el("div", "msg-row");
    row.append(el("span", "k", key), el("span", null, value));
    return row;
  }

  function renderNlu(entry) {
    const r = entry.result;
    const body = $("nlu-body");
    body.replaceChildren();
    $("nlu-when").textContent = fmtTime(entry.time) + (entry.via === "voice" ? " · voice" : "");

    const top = el("div", "nlu-top");
    top.append(statusBadge(r.status), execBadge(r));
    body.append(top);

    const heard = el("div", "heard");
    heard.append(el("q", null, r.text || ""));
    body.append(heard);

    const cmd = r.command || {};
    const fields = el("div", "fields");
    for (const key of ["intent", "device", "room", "value"]) {
      const f = el("div", "field");
      f.append(el("div", "k", key));
      const val = cmd[key];
      const isNull = val === undefined || val === null;
      f.append(el("div", "v" + (isNull ? " null" : ""), isNull ? "null" : String(val)));
      fields.append(f);
    }
    body.append(fields);

    const block = el("div", "msg-block");
    block.append(msgRow("Reply", r.message || "—"));
    if (r.nlu_message && r.nlu_message !== r.message) block.append(msgRow("NLU message", r.nlu_message));
    if (r.execution && r.execution.message) block.append(msgRow("Home Assistant", r.execution.message));
    if (r.detail) block.append(msgRow("Detail", String(r.detail)));
    body.append(block);

    if (r.defaulted_room && cmd.room) {
      body.append(el("div", "note",
        "Room set to “" + cmd.room + "” automatically: the home has only one thermostat."));
    }

    if (r.command) {
      const wrap = el("div", "json-wrap");
      const pre = el("pre", "json");
      pre.innerHTML = highlightJson(r.command);
      const copy = el("button", "copy");
      copy.type = "button";
      copy.append(icon("copy"), document.createTextNode("Copy"));
      copy.addEventListener("click", () => {
        const done = () => { copy.lastChild.textContent = "Copied"; setTimeout(() => { copy.lastChild.textContent = "Copy"; }, 1200); };
        if (navigator.clipboard) navigator.clipboard.writeText(JSON.stringify(r.command, null, 2)).then(done, () => {});
      });
      wrap.append(pre, copy);
      body.append(wrap);
    }

    const t = r.timings || {};
    const total = t.total_s || 0;
    const pct = (x) => (total > 0 ? Math.max(0, (100 * (x || 0)) / total) : 0);
    const timing = el("div", "timing");
    timing.append(el("div", "k", "Response time"));
    const bar = el("div", "timing-bar");
    for (const [cls, val] of [["tb-stt", t.stt_s], ["tb-nlu", t.nlu_s], ["tb-ha", t.ha_s]]) {
      const seg = el("span", cls);
      seg.style.width = pct(val) + "%";
      bar.append(seg);
    }
    timing.append(bar);
    const legend = el("div", "timing-legend");
    for (const [cls, label, val] of [
      ["tb-stt", "Speech", t.stt_s], ["tb-nlu", "NLU", t.nlu_s], ["tb-ha", "Home", t.ha_s],
    ]) {
      const s = el("span");
      s.append(el("i", cls));
      s.append(document.createTextNode(label + " "));
      s.append(el("b", null, fmtS(val)));
      legend.append(s);
    }
    const sum = el("span");
    sum.append(document.createTextNode("Total "), el("b", null, fmtS(total)));
    legend.append(sum);
    timing.append(legend);
    body.append(timing);
  }

  // ---------------------------------------------------------------- history

  function renderHistory() {
    const tbody = $("history");
    tbody.replaceChildren();
    const empty = state.history.length === 0;
    $("history-empty").hidden = !empty;
    tbody.closest(".table-wrap").hidden = empty;
    $("clear-history").disabled = empty;

    for (const h of state.history) {
      const tr = el("tr");
      if (h.id === state.activeId) tr.classList.add("active");
      tr.tabIndex = 0;
      tr.setAttribute("aria-label", "Show NLU result for: " + h.result.text);

      tr.append(el("td", "h-time", fmtTime(h.time)));
      tr.append(el("td", "h-text", (h.via === "voice" ? "🎙 " : "") + h.result.text));
      const stCell = el("td", "h-status-cell");
      stCell.append(statusBadge(h.result.status));
      tr.append(stCell);
      const res = (h.result.executed ? (h.result.ok ? "✓ " : "✕ ") : "")
        + (h.result.message || "") + " · " + fmtS(h.result.timings && h.result.timings.total_s);
      tr.append(el("td", "h-res", res));

      const open = () => { state.activeId = h.id; renderNlu(h); renderHistory(); };
      tr.addEventListener("click", open);
      tr.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); }
      });
      tbody.append(tr);
    }
  }

  // ------------------------------------------------------------------- init

  function bindEvents() {
    $("composer").addEventListener("submit", (e) => {
      e.preventDefault();
      const input = $("input");
      const text = input.value;
      input.value = "";
      runText(text, "typed");
      input.focus();
    });
    document.querySelectorAll("#chips .chip").forEach((chip) => {
      chip.addEventListener("click", () => runText(chip.textContent, "typed"));
    });
    $("mic").addEventListener("click", listen);
    $("clear-history").addEventListener("click", () => {
      state.history = [];
      state.activeId = null;
      renderHistory();
      renderNluEmpty();
    });
  }

  function init() {
    $("lang").value = "fr";
    bindEvents();
    updateClock();
    setInterval(updateClock, 30000);
    renderDevices();
    renderHistory();
    renderNluEmpty();
    updateComposer();
    checkHealth();
    setInterval(checkHealth, HEALTH_EVERY_MS);
    setInterval(() => { if (state.backend && !state.busy) refreshDevices(); }, DEVICES_EVERY_MS);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();