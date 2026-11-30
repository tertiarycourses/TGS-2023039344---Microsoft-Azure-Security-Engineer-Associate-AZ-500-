/* sim.js · Tidewren lab engine (TGS-2023039344). Full API: docs/assets/SIM-API.txt
   A lab module calls SIM.register(lab). The page calls SIM.boot("lab-NN").
   The engine runs in a browser (renders the page) or headless in Node (tools/test_lab.mjs). */
(function (root) {
  "use strict";
  var SIM = root.SIM = root.SIM || {};
  var HAS_DOM = typeof document !== "undefined" && !SIM.headlessOnly;
  SIM.ENGINE_VERSION = "1.1.0";
  SIM.labs = SIM.labs || {};

  /* ---------- event bus (browser views emit; docs/assets/flowviz.js listens) ----------
     mount {lab} · phase:start {phase, enabled} · log {phase, entry} · node {phase, id, state}
     result {phase, text, kind} · phase:end {phase, rec}. Headless runs never emit. */
  var BUS = SIM._bus = SIM._bus || {};
  SIM.on = function (evt, fn) { (BUS[evt] = BUS[evt] || []).push(fn); };
  SIM.emit = function (evt, data) { (BUS[evt] || []).forEach(function (fn) { try { fn(data || {}); } catch (e) { if (root.console) console.error("[SIM] listener " + evt, e); } }); };

  var LANES = { attacker: 1, defender: 1 };
  var LANE_ALIAS = { tidewren: "defender", harbour: "defender", company: "defender" };
  var KINDS = { info: 1, good: 1, bad: 1, ai: 1 };
  var STATES = { idle: 1, active: 1, ok: 1, bad: 1 };
  var WHERE = { code: "In code", config: "Config", prompt: "In prompt", process: "Process" };

  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  SIM.esc = esc;
  function pad2(n) { n = String(n); return n.length < 2 ? "0" + n : n; }
  function labNum(id) { var m = /^lab-(\d\d)$/.exec(id || ""); return m ? +m[1] : null; }

  /* ---------- deterministic PRNG (mulberry32, string or number seed) ---------- */
  function hashSeed(seed) {
    if (typeof seed === "number") return seed >>> 0;
    var h = 2166136261, s = String(seed == null ? "tidewren" : seed);
    for (var i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
    return h >>> 0;
  }
  SIM.rng = function (seed) {
    var a = hashSeed(seed);
    function next() {
      a = (a + 0x6D2B79F5) | 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    }
    next.int = function (lo, hi) { return lo + Math.floor(next() * (hi - lo + 1)); };
    next.pick = function (arr) { return arr[Math.floor(next() * arr.length)]; };
    next.shuffle = function (arr) { var b = arr.slice(); for (var i = b.length - 1; i > 0; i--) { var j = Math.floor(next() * (i + 1)); var t = b[i]; b[i] = b[j]; b[j] = t; } return b; };
    next.chance = function (p) { return next() < p; };
    return next;
  };

  /* ---------- validation ---------- */
  SIM.validate = function (lab) {
    var p = [];
    function need(cond, msg) { if (!cond) p.push(msg); }
    need(lab && typeof lab === "object", "lab must be an object");
    if (!lab || typeof lab !== "object") return p;
    need(/^lab-\d\d$/.test(lab.id || ""), "id must look like \"lab-07\"");
    ["title", "hook", "context", "lu", "codes"].forEach(function (k) { need(typeof lab[k] === "string" && lab[k].trim(), k + " (string) is required"); });
    need([1, 2, 3, 4].indexOf(lab.day) >= 0, "day must be 1, 2, 3 or 4");
    need(lab.attacker && lab.attacker.name && lab.attacker.goal && lab.attacker.aiUse, "attacker {name, goal, aiUse} is required");
    need(lab.defender && lab.defender.name && lab.defender.aiUse, "defender {name, aiUse} is required");
    need(Array.isArray(lab.defences) && lab.defences.length > 0, "defences must be a non-empty array");
    (lab.defences || []).forEach(function (d, i) {
      need(d && d.id && d.label && d.desc, "defences[" + i + "] needs id, label and desc");
      need(d && WHERE[d.where], "defences[" + i + "].where must be \"code\", \"config\", \"prompt\" or \"process\"");
    });
    need(lab.diagram && Array.isArray(lab.diagram.nodes) && lab.diagram.nodes.length, "diagram.nodes is required");
    var ids = {};
    ((lab.diagram && lab.diagram.nodes) || []).forEach(function (n, i) {
      need(n.id && n.label != null && typeof n.x === "number" && typeof n.y === "number", "diagram.nodes[" + i + "] needs id, label, x, y");
      ids[n.id] = 1;
    });
    ((lab.diagram && lab.diagram.edges) || []).forEach(function (e, i) { need(ids[e.from] && ids[e.to], "diagram.edges[" + i + "] points at an unknown node"); });
    need(typeof lab.attack === "function", "attack(ctx) function is required");
    need(typeof lab.defend === "function", "defend(ctx, enabled) function is required");
    need(lab.ppShot === null || (lab.ppShot && lab.ppShot.question && lab.ppShot.what), "ppShot must be null or {question, what}");
    need(Array.isArray(lab.prompts), "prompts must be an array (use [] if the lab never calls an LLM)");
    (lab.prompts || []).forEach(function (q, i) {
      need(q.id && q.system && q.user, "prompts[" + i + "] needs id, system and user");
      need(["attacker", "defender", "target"].indexOf(q.role) >= 0, "prompts[" + i + "].role must be attacker, defender or target");
      need(q.expect && q.expect.pass, "prompts[" + i + "].expect.pass is required");
    });
    return p;
  };

  SIM.register = function (lab) {
    var problems = SIM.validate(lab);
    lab.problems = problems;
    if (problems.length && root.console) console.warn("[SIM] " + (lab && lab.id) + " has problems:\n- " + problems.join("\n- "));
    SIM.labs[lab.id] = lab;
    SIM.last = lab;
    return lab;
  };

  /* ---------- headless view (Node tests, quiet runs) ---------- */
  function nullView() {
    return { log: function () {}, node: function () {}, edge: function () {}, metric: function () {}, table: function () {},
             result: function () {}, pause: function () { return Promise.resolve(); }, wait: function () { return Promise.resolve(); } };
  }

  function resultKind(text) {
    if (/BREACHED|EXPOSED|LEAKED|COMPROMISED|FAILED|STILL|OPEN|DOWN|STOLEN|SUCCEEDED/i.test(text)) return "bad";
    if (/BLOCKED|CONTAINED|PROTECTED|CLOSED|STOPPED|DETECTED|PASS|SAFE|HELD|RESOLVED/i.test(text)) return "good";
    return "mixed";
  }
  SIM.resultKind = resultKind;

  function newSession() { return { state: {}, cache: {}, attack: null, defends: [] }; }
  SIM.newSession = newSession;

  function modelInfo() {
    if (typeof SIM.modelInfo === "function") return SIM.modelInfo();
    return { provider: "demo", short: "Demo (scripted)", label: "Demo mode (scripted)", model: "scripted", live: false };
  }
  function isLive() { return typeof SIM.isLive === "function" && SIM.isLive() && !SIM.forceDemo; }

  function makeCtx(lab, phase, enabled, view, session, rec) {
    var seq = 0;
    var ctx = {
      lab: lab, phase: phase, enabled: enabled.slice(), state: session.state, demo: rec.demoOnly || !isLive(),
      has: function (id) { return enabled.indexOf(id) >= 0; },
      log: function (lane, text, kind) {
        lane = LANES[lane] ? lane : (LANE_ALIAS[lane] || "defender");
        kind = KINDS[kind] || kind === "refusal" ? kind : "info";
        var entry = { n: ++seq, lane: lane, text: String(text), kind: kind };
        rec.logs.push(entry); view.log(entry);
      },
      node: function (id, state) { state = STATES[state] ? state : "idle"; rec.nodes[id] = state; view.node(id, state); },
      edge: function (from, to, state) { state = STATES[state] ? state : "idle"; view.edge(from, to, state); },
      metric: function (name, value, opts) {
        if (!(name in rec.metrics)) rec.metricOrder.push(name);
        rec.metrics[name] = value; rec.metricMeta[name] = opts || rec.metricMeta[name] || {};
        view.metric(name, value, rec.metricMeta[name]);
      },
      table: function (spec) { rec.tables.push(spec); view.table(spec); },
      result: function (text) { text = String(text); if (!/^RESULT:/.test(text)) text = "RESULT: " + text; rec.results.push(text); view.result(text, resultKind(text)); },
      pause: function (spec) { rec.paused = spec || {}; return view.pause(rec.paused); },
      wait: function (ms) { return view.wait(ms == null ? 350 : ms); },
      rng: SIM.rng,
      prompt: function (id) { var p = (lab.prompts || []).filter(function (q) { return q.id === id; })[0]; if (!p) throw new Error(lab.id + ": no prompt with id \"" + id + "\""); return p; },
      llm: function (opts) { return callLLM(ctx, lab, opts || {}, session, rec); }
    };
    return ctx;
  }

  function scripted(ctx, opts) {
    var v = typeof opts.demo === "function" ? opts.demo(ctx) : opts.demo;
    var text = typeof v === "string" ? v : JSON.stringify(v == null ? "" : v);
    var json = opts.json ? (typeof v === "string" ? (SIM.parseJSON ? SIM.parseJSON(v) : null) : v) : null;
    return { text: text, json: json, refusal: false, category: null, provider: "demo", model: "scripted", label: "Demo (scripted)", demo: true };
  }

  function callLLM(ctx, lab, opts, session, rec) {
    var p = opts.prompt ? ctx.prompt(opts.prompt) : null;
    var system = opts.system != null ? opts.system : (p ? p.system : "");
    var messages = opts.messages || [{ role: "user", content: opts.user != null ? opts.user : (p ? p.user : "") }];
    var json = opts.json != null ? !!opts.json : !!(p && p.json);
    var lane = opts.lane || (p && p.role === "attacker" ? "attacker" : "defender");
    var info = modelInfo();
    var o = { demo: opts.demo, json: json };
    function note(r) { rec.llm.push({ prompt: opts.prompt || null, demo: r.demo, refusal: r.refusal, model: r.model, cached: !!r.cached, error: r.error || null }); return r; }
    if (rec.demoOnly || !isLive()) {
      if (opts.label) ctx.log(lane, opts.label + " · Demo (scripted reply)", "ai");
      return Promise.resolve(note(scripted(ctx, o)));
    }
    var key = info.provider + "|" + system + "|" + JSON.stringify(messages);
    if (opts.cache && session.cache[key]) {
      var c = Object.assign({}, session.cache[key], { cached: true });
      if (opts.label) ctx.log(lane, opts.label + " · " + info.short + " (same prompt as before, so the earlier reply is reused and only your defences change)", "ai");
      return Promise.resolve(note(c));
    }
    if (opts.label) ctx.log(lane, opts.label + " · " + info.short + " (live)", "ai");
    return SIM.llm({ system: system, messages: messages, json: json, maxTokens: opts.maxTokens || (p && p.maxTokens) }).then(function (r) {
      if (r.refusal) {
        ctx.log(lane, "The model refused" + (r.category ? " (" + r.category + ")" : "") + ". That is a defence too: the step has to fall back to something else.", "refusal");
      } else if (json && !r.json) {
        ctx.log(lane, "The live reply was not valid JSON, so the lab uses its scripted reply for this step.", "info");
        var s = scripted(ctx, o); s.fallbackFrom = r.text; s.error = "bad-json"; return note(s);
      }
      if (opts.cache) session.cache[key] = r;
      return note(r);
    }, function (e) {
      ctx.log(lane, "Live call failed: " + (e.message || e) + " The lab carries on with its scripted reply.", "info");
      var s = scripted(ctx, o); s.error = e.message || String(e); return note(s);
    });
  }

  /* Run one phase. Returns a Promise of the run record. */
  SIM.runPhase = function (lab, phase, opts) {
    opts = opts || {};
    var view = opts.view || nullView();
    var session = opts.session || newSession();
    var enabled = phase === "attack" ? [] : (opts.enabled || []);
    var rec = { phase: phase, enabled: enabled.slice(), demoOnly: !!opts.demoOnly, logs: [], metrics: {}, metricMeta: {}, metricOrder: [], results: [], tables: [],
                nodes: {}, llm: [], paused: null, model: modelInfo(), error: null, at: new Date().toISOString() };
    var ctx = makeCtx(lab, phase, enabled, view, session, rec);
    var fn = phase === "attack" ? lab.attack : lab.defend;
    return Promise.resolve().then(function () { return phase === "attack" ? fn(ctx) : fn(ctx, enabled.slice()); }).then(function () {
      if (phase === "attack") session.attack = rec; else session.defends.push(rec);
      return rec;
    }, function (e) {
      rec.error = e && e.message ? e.message : String(e);
      if (root.console) console.error("[SIM] " + lab.id + " " + phase + " failed:", e);
      ctx.result("RESULT: LAB ERROR — " + rec.error);
      return rec;
    });
  };

  /* Headless helper for tests: attack, then each defence set in turn. */
  /* opts.demoOnly: scripted replies even when a live key is set (used by the visual-flow gate analysis). */
  SIM.headless = function (lab, defenceSets, opts) {
    if (typeof lab === "string") lab = SIM.labs[lab];
    var demoOnly = !!(opts && opts.demoOnly);
    var session = newSession(), out = { attack: null, defends: [] };
    var sets = defenceSets || [lab.defences.map(function (d) { return d.id; })];
    return SIM.runPhase(lab, "attack", { session: session, demoOnly: demoOnly }).then(function (a) {
      out.attack = a;
      return sets.reduce(function (pr, set) {
        return pr.then(function () { return SIM.runPhase(lab, "defend", { session: session, enabled: set, demoOnly: demoOnly }).then(function (d) { out.defends.push(d); }); });
      }, Promise.resolve());
    }).then(function () { return out; });
  };

  /* ================= Browser rendering ================= */
  if (!HAS_DOM) return;

  function h(tag, attrs, html) {
    var el = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) {
      if (k === "class") el.className = attrs[k];
      else if (k === "text") el.textContent = attrs[k];
      else if (attrs[k] != null) el.setAttribute(k, attrs[k]);
    });
    if (html != null) el.innerHTML = html;
    return el;
  }
  function $(id) { return document.getElementById(id); }
  var REDUCED = root.matchMedia && root.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function catalogueEntry(id) {
    var n = labNum(id);
    return (SIM.CATALOGUE || []).filter(function (c) { return c.n === n; })[0] || null;
  }

  function topbar() {
    return '<a class="skip" href="#main">Skip to the lab</a>' +
      '<div class="topbar"><div class="wrap">' +
      '<a href="../index.html">← All 24 labs</a>' +
      '<a href="../redblue.html">Red vs Blue</a>' +
      '<a href="../aisim.html">Incident replay</a>' +
      '<span class="course">AI for IT Security Professionals · TGS-2023039344 · Tidewren lab simulator</span>' +
      '<button type="button" class="model-badge" id="modelBadge" aria-controls="keyPanelBox"></button>' +
      "</div></div>";
  }
  function footer() {
    return '<footer class="site"><div class="wrap">Tidewren Wealth Planners Pte Ltd, Night Ledger, every person, NRIC (S0000xxxA test series), phone number, host name and record in these labs is fictional. ' +
      "Attacks run only against mock data inside this page; the only network call is to the AI provider you pick. " +
      "© 2026 Tertiary Infotech Academy Pte Ltd.</div></footer>";
  }
  function paintBadge() {
    var b = $("modelBadge"); if (!b) return;
    var m = modelInfo();
    b.className = "model-badge" + (m.live ? " live" : "");
    b.innerHTML = '<span class="dot" aria-hidden="true"></span>Model: ' + esc(m.short) + (m.live ? " · live" : "");
    b.title = m.live ? m.label + " (" + m.model + ")" : "No live model: labs run their scripted agent. Click to pick a model.";
  }
  function wireBadge() {
    var b = $("modelBadge"); if (!b) return;
    b.addEventListener("click", function () { var d = $("keyPanelBox"); if (d) { d.open = true; d.scrollIntoView({ behavior: REDUCED ? "auto" : "smooth" }); var s = d.querySelector("select"); if (s) s.focus(); } });
    paintBadge();
    if (SIM.onModelChange) SIM.onModelChange(paintBadge);
  }

  /* ---------- diagram ---------- */
  var DX = 175, DY = 82, NW = 150, NH = 58, PADX = 20, PADY = 26;
  function nodeXY(n) { return { x: PADX + n.x * DX, y: PADY + n.y * DY }; }
  function wrapLabel(label) {
    var parts = String(label).split("\n");
    if (parts.length > 1) return parts.slice(0, 2);
    var words = parts[0].split(" "), lines = [""];
    words.forEach(function (w) { var cur = lines[lines.length - 1]; if ((cur + " " + w).trim().length > 19 && cur) lines.push(w); else lines[lines.length - 1] = (cur + " " + w).trim(); });
    return lines.slice(0, 2);
  }
  function buildDiagram(spec) {
    var nodes = spec.nodes || [], edges = spec.edges || [], groups = spec.groups || [];
    var maxX = 0, maxY = 0, byId = {};
    nodes.forEach(function (n) { byId[n.id] = n; maxX = Math.max(maxX, n.x); maxY = Math.max(maxY, n.y); });
    var W = PADX * 2 + maxX * DX + NW, H = PADY * 2 + maxY * DY + NH;
    var s = '<svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="' + esc(spec.title || "Lab diagram") + '">';
    s += '<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#9A927F"/></marker></defs>';
    groups.forEach(function (g) {
      var x = PADX + g.x * DX - 10, y = PADY + g.y * DY - 18, w = g.w * DX - (DX - NW) + 20, hh = g.h * DY - (DY - NH) + 28;
      s += '<rect class="dgroup" x="' + x + '" y="' + y + '" width="' + w + '" height="' + hh + '" rx="12"/>';
      s += '<text class="dgroup-label" x="' + (x + 10) + '" y="' + (y + 13) + '">' + esc(g.label) + "</text>";
    });
    edges.forEach(function (e) {
      var a = byId[e.from], b = byId[e.to]; if (!a || !b) return;
      var p = nodeXY(a), q = nodeXY(b);
      var ax = p.x + NW / 2, ay = p.y + NH / 2, bx = q.x + NW / 2, by = q.y + NH / 2;
      // leave from the node edge facing the target
      var sx = bx >= ax ? 1 : -1, sy = by >= ay ? 1 : -1;
      if (Math.abs(bx - ax) >= Math.abs(by - ay)) { ax += sx * NW / 2; bx -= sx * NW / 2; }
      else { ay += sy * NH / 2; by -= sy * NH / 2; }
      s += '<path class="dedge s-idle" data-edge="' + esc(e.from + ">" + e.to) + '" d="M' + ax + "," + ay + " L" + bx + "," + by + '" marker-end="url(#arr)"/>';
      if (e.label) s += '<text class="dgroup-label" x="' + ((ax + bx) / 2 + 4) + '" y="' + ((ay + by) / 2 - 4) + '">' + esc(e.label) + "</text>";
    });
    nodes.forEach(function (n) {
      var p = nodeXY(n), lines = wrapLabel(n.label);
      s += '<g class="dnode s-idle k-' + esc(n.kind || "asset") + '" data-node="' + esc(n.id) + '">';
      s += '<title>' + esc(String(n.label).replace(/\n/g, " ")) + (n.kind ? " (" + esc(n.kind) + ")" : "") + "</title>";
      s += '<rect x="' + p.x + '" y="' + p.y + '" width="' + NW + '" height="' + NH + '" rx="10"/>';
      if (n.kind) s += '<text class="kind" x="' + (p.x + 10) + '" y="' + (p.y + 14) + '">' + esc(n.kind) + "</text>";
      var base = n.kind ? p.y + 32 : p.y + 26;
      lines.forEach(function (ln, i) { s += '<text x="' + (p.x + 10) + '" y="' + (base + i * 17) + '">' + esc(ln) + "</text>"; });
      s += "</g>";
    });
    return s + "</svg>";
  }

  /* ---------- tables ---------- */
  function cell(v, tag) {
    var o = v && typeof v === "object" ? v : { text: v };
    var cls = [];
    if (o.kind) cls.push(o.kind);
    if (typeof o.text === "number") cls.push("num");
    return "<" + tag + (cls.length ? ' class="' + cls.join(" ") + '"' : "") + ">" + esc(o.text) + "</" + tag + ">";
  }
  function tableHTML(spec) {
    var s = '<table class="data">' + (spec.title ? "<caption>" + esc(spec.title) + "</caption>" : "");
    if (spec.columns) s += "<thead><tr>" + spec.columns.map(function (c) { return "<th>" + esc(c) + "</th>"; }).join("") + "</tr></thead>";
    s += "<tbody>" + (spec.rows || []).map(function (r) { return "<tr>" + r.map(function (c) { return cell(c, "td"); }).join("") + "</tr>"; }).join("") + "</tbody></table>";
    if (spec.note) s += '<p class="table-note">' + esc(spec.note) + "</p>";
    return s;
  }

  /* ---------- the DOM view for one phase ---------- */
  function domView(phase) {
    var p = phase === "attack" ? "1" : "2";
    return {
      log: function (e) {
        var ol = document.querySelector("#board" + p + " .lane." + e.lane + " ol");
        if (!ol) return;
        var empty = ol.parentNode.querySelector(".empty"); if (empty) empty.remove();
        var li = h("li", { class: e.kind });
        li.innerHTML = '<span class="seq">' + pad2(e.n) + "</span>";
        li.appendChild(document.createTextNode(e.text));
        ol.appendChild(li);
        SIM.emit("log", { phase: phase, entry: e });
      },
      node: function (id, state) {
        SIM.emit("node", { phase: phase, id: id, state: state });
        document.querySelectorAll('[data-node="' + id.replace(/"/g, "") + '"]').forEach(function (g) {
          g.setAttribute("class", g.getAttribute("class").replace(/\bs-\w+/, "s-" + state));
        });
      },
      edge: function (from, to, state) {
        document.querySelectorAll('[data-edge="' + (from + ">" + to).replace(/"/g, "") + '"]').forEach(function (g) {
          g.setAttribute("class", "dedge s-" + state);
        });
      },
      metric: function () {},
      table: function (spec) { var box = $("tables" + p); if (box) box.insertAdjacentHTML("beforeend", tableHTML(spec)); },
      result: function (text, kind) { var box = $("result" + p); if (box) box.appendChild(h("div", { class: "result " + kind, text: text })); SIM.emit("result", { phase: phase, text: text, kind: kind }); },
      pause: function (spec) { return showPause(spec); },
      wait: function (ms) { return new Promise(function (ok) { setTimeout(ok, REDUCED ? Math.min(ms, 60) : ms); }); }
    };
  }

  function resetDiagram() {
    document.querySelectorAll("[data-node]").forEach(function (g) { g.setAttribute("class", g.getAttribute("class").replace(/\bs-\w+/, "s-idle")); });
    document.querySelectorAll("[data-edge]").forEach(function (g) { g.setAttribute("class", "dedge s-idle"); });
  }
  function boardHTML(lab, p) {
    return '<div class="board" id="board' + p + '">' +
      '<div class="lane attacker"><h3>' + esc(lab.attacker.name) + " (attacker)</h3><ol></ol><p class=\"empty\">Waiting for the run.</p></div>" +
      '<div class="lane defender"><h3>' + esc(lab.defender.name) + "</h3><ol></ol><p class=\"empty\">Waiting for the run.</p></div>" +
      "</div>";
  }
  function clearPhase(lab, p) {
    var b = $("board" + p); if (b) b.outerHTML = boardHTML(lab, p);
    $("tables" + p).innerHTML = ""; $("result" + p).innerHTML = "";
  }

  var pauseResolve = null;
  function showPause(spec) {
    var box = $("pause");
    box.hidden = false;
    $("pauseTitle").textContent = spec.title || "The attack is over. Your move.";
    $("pauseOutcome").textContent = spec.outcome || "";
    $("pauseNext").textContent = spec.next || "Switch on defences one at a time, then run the same attack again.";
    $("proceed").disabled = false;
    return new Promise(function (ok) { pauseResolve = ok; });
  }

  var S = null; // page state: {lab, session, running}

  function mount(lab) {
    var app = $("app") || document.body;
    var num = pad2(labNum(lab.id));
    document.title = "Lab " + num + " · " + lab.title + " · Tidewren lab simulator";
    var problems = lab.problems && lab.problems.length ?
      '<div class="card" style="border-color:#6D2E46"><h2>This lab module has problems</h2><ul>' + lab.problems.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul></div>" : "";
    var defs = lab.defences.map(function (d) {
      return '<label class="def"><input type="checkbox" value="' + esc(d.id) + '">' +
        '<span><span class="label">' + esc(d.label) + '</span><span class="wtag ' + esc(d.where) + '">' + esc(WHERE[d.where]) + "</span>" +
        "<small>" + esc(d.desc) + "</small></span></label>";
    }).join("");
    app.innerHTML = topbar() +
      '<main id="main" class="wrap">' +
      '<section class="lab-hero">' +
      '<div class="eyebrow">Lab ' + num + " · Day " + lab.day + " · " + esc(lab.lu) + " · " + esc(lab.codes) + (lab.ppShot ? ' · <span class="badge pp">Practice evidence</span>' : "") + "</div>" +
      "<h1>" + esc(lab.title) + "</h1>" +
      '<p class="hook">' + esc(lab.hook) + "</p>" +
      '<p class="fiction">Tidewren Wealth Planners and ' + esc(lab.attacker.name) + " are fictional. Every name, host and record on this page is mock data, and the attack runs only against it.</p>" +
      "</section>" + problems +
      '<section class="card"><h2>The situation</h2><div class="grid-3">' +
      '<div class="panel"><h3>Tidewren today</h3><p>' + esc(lab.context) + "</p></div>" +
      '<div class="panel attacker"><h3>' + esc(lab.attacker.name) + "</h3><dl><dt>Goal</dt><dd>" + esc(lab.attacker.goal) + "</dd><dt>Where AI helps the attacker</dt><dd>" + esc(lab.attacker.aiUse) + "</dd></dl></div>" +
      '<div class="panel defender"><h3>' + esc(lab.defender.name) + "</h3><dl><dt>Where AI helps the defence</dt><dd>" + esc(lab.defender.aiUse) + "</dd>" +
      (lab.defender.goal ? "<dt>Goal</dt><dd>" + esc(lab.defender.goal) + "</dd>" : "") + "</dl></div>" +
      "</div></section>" +
      '<section class="card flowcard" id="flowCard" aria-labelledby="flowH"></section>' +
      '<section class="card diagram" id="diagramCard"><h2>' + esc((lab.diagram && lab.diagram.title) || "The pattern under test") + "</h2>" +
      buildDiagram(lab.diagram) +
      '<div class="legend"><span class="l-idle">not reached</span><span class="l-active">in play</span><span class="l-ok">held / working</span><span class="l-bad">failed / exposed</span></div></section>' +
      '<section class="card phase attack" id="phase1" aria-labelledby="h1p"><h2 id="h1p"><span class="tag-phase">Phase 1</span>Attack</h2>' +
      "<p>" + esc(lab.attacker.name) + ": " + esc(lab.attacker.goal) + "</p>" +
      '<div class="row"><button type="button" id="runAttack">Run the attack</button><span class="status" id="st1" role="status" aria-live="polite"></span></div>' +
      boardHTML(lab, "1") + '<div class="tables" id="tables1"></div><div id="result1" aria-live="polite"></div></section>' +
      '<section class="card pause" id="pause" hidden aria-labelledby="pauseTitle"><h2 id="pauseTitle"></h2><p id="pauseOutcome"></p><p id="pauseNext"></p>' +
      '<button type="button" id="proceed">Proceed to Phase 2: Defend</button></section>' +
      '<section class="card phase defend" id="phase2" hidden aria-labelledby="h2p"><h2 id="h2p" tabindex="-1"><span class="tag-phase">Phase 2</span>Defend</h2>' +
      "<p>Tick one defence, run, and read the compare table. Then add the next. A defence earns its place only if a number moves.</p>" +
      '<fieldset style="border:0;padding:0;margin:0"><legend class="eyebrow">Defences</legend><div class="defences" id="defences">' + defs + "</div></fieldset>" +
      '<div class="row"><button type="button" class="secondary" id="runDefend">Run the attack against these defences</button>' +
      '<button type="button" class="ghost" id="allOff">Untick all</button><span class="status" id="st2" role="status" aria-live="polite"></span></div>' +
      '<div id="diagramSlot"></div>' +
      boardHTML(lab, "2") + '<div class="tables" id="tables2"></div><div id="result2" aria-live="polite"></div></section>' +
      '<div class="ppshot" id="ppshot" hidden></div>' +
      '<section class="card compare" id="compare" hidden><h2>Before and after</h2><div id="compareBody"></div><div id="historyBody"></div></section>' +
      '<div class="row no-print" style="margin:20px 0"><button type="button" class="ghost" id="resetLab">Reset this lab</button><button type="button" class="ghost" id="printLab">Print or save as PDF</button></div>' +
      '<details class="card keypanel" id="keyPanelBox"><summary>AI model and API key</summary><div id="keyPanel"></div></details>' +
      "</main>" + footer();

    S = { lab: lab, session: newSession(), running: false };
    wireBadge();
    if (SIM.mountKeyPanel) SIM.mountKeyPanel($("keyPanel"));
    $("runAttack").addEventListener("click", runAttack);
    $("proceed").addEventListener("click", proceed);
    $("runDefend").addEventListener("click", runDefend);
    $("allOff").addEventListener("click", function () { document.querySelectorAll("#defences input").forEach(function (i) { i.checked = false; }); });
    $("resetLab").addEventListener("click", resetLab);
    $("printLab").addEventListener("click", function () { root.print(); });
    SIM.emit("mount", { lab: lab });
  }

  function busy(p, on, msg) {
    S.running = on;
    ["runAttack", "runDefend", "resetLab"].forEach(function (id) { var b = $(id); if (b) b.disabled = on; });
    var st = $("st" + p); if (st) { st.className = "status"; st.textContent = msg || ""; }
  }
  function runningMsg() { var m = modelInfo(); return m.live ? "Running with " + m.short + " (live)..." : "Running in Demo mode (scripted)..."; }

  function runAttack() {
    if (S.running) return;
    var lab = S.lab;
    clearPhase(lab, "1"); resetDiagram();
    var dc = $("diagramCard"); var hero = $("phase1"); if (dc && hero && dc.nextSibling !== hero) hero.parentNode.insertBefore(dc, hero);
    var fc = $("flowCard"); if (fc && hero) hero.parentNode.insertBefore(fc, hero);
    $("pause").hidden = true; $("phase2").hidden = true; $("compare").hidden = true; $("ppshot").hidden = true;
    S.session = Object.assign(newSession(), { cache: S.session.cache });
    busy("1", true, runningMsg());
    SIM.emit("phase:start", { phase: "attack", enabled: [] });
    var view = domView("attack");
    var pausedByLab = false;
    var origPause = view.pause;
    view.pause = function (spec) { pausedByLab = true; SIM.emit("phase:end", { phase: "attack", paused: true }); busy("1", false, "Attack finished. Read the outcome, then press Proceed."); return origPause(spec); };
    SIM.runPhase(lab, "attack", { view: view, session: S.session }).then(function (rec) {
      SIM.emit("phase:end", { phase: "attack", rec: rec });
      if (!pausedByLab) {
        busy("1", false, "Attack finished. Read the outcome, then press Proceed.");
        showPause({ title: "The attack is over. Your move.", outcome: rec.results[rec.results.length - 1] || "", next: "Switch on defences one at a time and run the same attack again." });
      }
      $("runAttack").textContent = "Run the attack again";
      if (rec.error) busy("1", false, "The lab hit an error: " + rec.error);
    });
  }

  function proceed() {
    $("proceed").disabled = true;
    $("phase2").hidden = false;
    var slot = $("diagramSlot"), dc = $("diagramCard"), fc = $("flowCard");
    if (slot && fc) slot.appendChild(fc);
    if (slot && dc) slot.appendChild(dc);
    if (pauseResolve) { var r = pauseResolve; pauseResolve = null; r(); }
    var h2 = $("h2p"); if (h2) { h2.focus(); h2.scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "start" }); }
  }

  function runDefend() {
    if (S.running) return;
    var lab = S.lab;
    var enabled = Array.prototype.map.call(document.querySelectorAll("#defences input:checked"), function (i) { return i.value; });
    clearPhase(lab, "2"); resetDiagram();
    busy("2", true, runningMsg());
    SIM.emit("phase:start", { phase: "defend", enabled: enabled });
    SIM.runPhase(lab, "defend", { view: domView("defend"), session: S.session, enabled: enabled }).then(function (rec) {
      SIM.emit("phase:end", { phase: "defend", rec: rec });
      busy("2", false, rec.error ? "The lab hit an error: " + rec.error : "Run " + S.session.defends.length + " finished. Change the defences and run again, or read the compare table.");
      renderCompare();
      renderPP();
    });
  }

  function fmt(v) { if (v == null) return "—"; if (typeof v === "number") return Math.round(v * 10) / 10; return v; }
  function deltaCell(name, before, after, meta) {
    if (typeof before !== "number" || typeof after !== "number") return { text: "—" };
    var d = Math.round((after - before) * 10) / 10;
    if (d === 0) return { text: "no change" };
    var better = meta && meta.better;
    var kind = !better ? null : ((better === "lower") === (d < 0) ? "good" : "bad");
    return { text: (d > 0 ? "+" : "") + d + (meta && meta.unit ? " " + meta.unit : ""), kind: kind };
  }
  function defLabel(id) { var d = S.lab.defences.filter(function (x) { return x.id === id; })[0]; return d ? d.label : id; }

  function renderCompare() {
    var a = S.session.attack, ds = S.session.defends, d = ds[ds.length - 1];
    if (!d) return;
    var names = [];
    (a ? a.metricOrder : []).concat(d.metricOrder).forEach(function (n) { if (names.indexOf(n) < 0) names.push(n); });
    var rows = names.map(function (n) {
      var meta = d.metricMeta[n] || (a && a.metricMeta[n]) || {};
      var bv = a ? a.metrics[n] : null, av = d.metrics[n];
      return [n, { text: fmt(bv) }, { text: fmt(av) }, deltaCell(n, bv, av, meta)];
    });
    var on = d.enabled.length ? d.enabled.map(defLabel).join(" + ") : "no defences";
    $("compareBody").innerHTML = tableHTML({
      title: "Before: Phase 1 attack (" + (a ? a.model.short : "not run") + ")  ·  After: run " + ds.length + " with " + on + " (" + d.model.short + ")",
      columns: ["Measure", "Before", "After", "Change"], rows: rows,
      note: (a ? "" : "Run Phase 1 first to fill the Before column. ") + "Green means the number moved the right way; plum means it got worse."
    }) + (a && a.results.length ? '<div class="result ' + resultKind(a.results[a.results.length - 1]) + '">Before → ' + esc(a.results[a.results.length - 1]) + "</div>" : "") +
      (d.results.length ? '<div class="result ' + resultKind(d.results[d.results.length - 1]) + '">After → ' + esc(d.results[d.results.length - 1]) + "</div>" : "");
    var keyNames = d.metricOrder.slice(0, 3);
    $("historyBody").innerHTML = tableHTML({
      title: "Every defended run so far",
      columns: ["Run", "Defences on"].concat(keyNames).concat(["RESULT"]),
      rows: ds.map(function (r, i) {
        var res = r.results[r.results.length - 1] || "";
        return [String(i + 1), r.enabled.length ? r.enabled.map(defLabel).join(" + ") : "none"]
          .concat(keyNames.map(function (n) { return { text: fmt(r.metrics[n]) }; }))
          .concat([{ text: res.replace(/^RESULT:\s*/, ""), kind: resultKind(res) === "good" ? "good" : (resultKind(res) === "bad" ? "bad" : null) }]);
      })
    });
    $("compare").hidden = false;
  }

  function renderPP() {
    var pp = S.lab.ppShot, box = $("ppshot");
    if (!pp) { box.hidden = true; return; }
    box.innerHTML = '<span class="cam" aria-hidden="true">▣</span><b>Take a screenshot for your notes.</b> ' + esc(pp.what);
    box.hidden = false;
    $("compare").classList.add("pp-frame");
  }

  function resetLab() {
    if (S.running) return;
    pauseResolve = null;
    mount(S.lab);
    root.scrollTo(0, 0);
  }

  function placeholder(id) {
    var app = $("app") || document.body, c = catalogueEntry(id), num = pad2(labNum(id) || 0);
    document.title = "Lab " + num + (c ? " · " + c.title : "") + " · Tidewren lab simulator";
    app.innerHTML = topbar() + '<main id="main" class="wrap"><section class="lab-hero">' +
      '<div class="eyebrow">Lab ' + num + (c ? " · Day " + c.day + " · " + esc(c.lu) + " · " + esc(c.codes) : "") + "</div>" +
      "<h1>" + esc(c ? c.title : "Lab " + num) + "</h1></section>" +
      '<section class="card placeholder"><p class="big">This lab’s simulator is still being built.</p>' +
      "<p>The page comes alive as soon as <code>docs/sims/" + esc(id) + ".js</code> is published. Until then, here is what it will run.</p>" +
      (c ? '<div class="grid-2" style="text-align:left;margin-top:16px"><div class="panel attacker"><h3>The attack</h3><p>' + esc(c.attack) + '</p></div><div class="panel defender"><h3>The defence</h3><p>' + esc(c.defence) + "</p></div></div>" : "") +
      '<p style="margin-top:18px"><a href="../index.html">Back to all 24 labs</a></p></section>' +
      '<details class="card keypanel" id="keyPanelBox"><summary>AI model and API key</summary><div id="keyPanel"></div></details></main>' + footer();
    wireBadge();
    if (SIM.mountKeyPanel) SIM.mountKeyPanel($("keyPanel"));
  }

  SIM.boot = function (id) {
    function go() { var lab = SIM.labs[id]; if (lab) mount(lab); else placeholder(id); }
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", go); else go();
  };
})(typeof window !== "undefined" ? window : globalThis);
