/* providers.js · Tidewren lab simulator (TGS-2023039344)
   One model picker and one key slot per provider, shared by the hub and all 24 lab pages.
   Provider choice: localStorage "twwp_provider". Keys: sessionStorage "twwp_key_<provider>" (this tab only).
   Every call goes straight from the learner's browser to the provider they picked. There is no backend.
   SIM.llm({system, messages, json}) -> Promise<{text, json, refusal, category, provider, model, demo:false}> */
(function (root) {
  "use strict";
  var SIM = root.SIM = root.SIM || {};

  var MODELS = {
    anthropic: {
      label: "Anthropic Claude Haiku 5.5", short: "Claude Haiku 5.5", model: "claude-haiku-5-5",
      url: "https://api.anthropic.com/v1/messages", host: "api.anthropic.com", kind: "anthropic",
      keyHint: "sk-ant-..."
    },
    openai: {
      label: "OpenAI GPT-6.2 Sol", short: "GPT-6.2 Sol", model: "gpt-6.2-sol",
      url: "https://api.openai.com/v1/chat/completions", host: "api.openai.com", kind: "chat",
      // Reasoning model on Chat Completions: no temperature; reasoning counts against the output cap.
      params: { reasoning_effort: "low", max_completion_tokens: 8192 }, keyHint: "sk-..."
    },
    minimax: {
      label: "MiniMax M3.1 Flash", short: "MiniMax M3.1 Flash", model: "MiniMax-M3.1-Flash",
      url: "https://api.minimax.io/v1/chat/completions", host: "api.minimax.io", kind: "chat",
      params: { reasoning_effort: "low", max_tokens: 8192 }, keyHint: "MiniMax API key"
    },
    gemini: {
      label: "Google Gemini 4 Hydrogen", short: "Gemini 4 Hydrogen", model: "gemini-4-hydrogen",
      url: "https://generativelanguage.googleapis.com/v1beta/models/gemini-4-hydrogen:generateContent",
      host: "generativelanguage.googleapis.com", kind: "gemini", keyHint: "AI Studio key"
    },
    demo: { label: "Demo mode (scripted, no API key)", short: "Demo (scripted)", model: "scripted", kind: "demo" }
  };
  var ORDER = ["anthropic", "openai", "minimax", "gemini", "demo"];
  var DEFAULT_PROVIDER = "anthropic";
  var PROVIDER_STORAGE = "twwp_provider";
  function keySlot(p) { return "twwp_key_" + p; }

  function lsGet(k) { try { return root.localStorage ? root.localStorage.getItem(k) : null; } catch (e) { return null; } }
  function lsSet(k, v) { try { if (root.localStorage) root.localStorage.setItem(k, v); } catch (e) {} }
  function ssGet(k) { try { return root.sessionStorage ? root.sessionStorage.getItem(k) : null; } catch (e) { return null; } }
  function ssSet(k, v) { try { if (root.sessionStorage) root.sessionStorage.setItem(k, v); } catch (e) {} }
  function ssDel(k) { try { if (root.sessionStorage) root.sessionStorage.removeItem(k); } catch (e) {} }

  var listeners = [];
  function changed() { listeners.forEach(function (fn) { try { fn(SIM.modelInfo()); } catch (e) { if (root.console) console.error(e); } }); }
  SIM.onModelChange = function (fn) { listeners.push(fn); };

  SIM.MODELS = MODELS;
  SIM.getProvider = function () { var p = lsGet(PROVIDER_STORAGE); return MODELS[p] ? p : DEFAULT_PROVIDER; };
  SIM.setProvider = function (p) { if (!MODELS[p]) return; lsSet(PROVIDER_STORAGE, p); changed(); };
  SIM.getKey = function (p) { p = p || SIM.getProvider(); if (p === "demo") return ""; return ssGet(keySlot(p)) || ""; };
  SIM.saveKey = function (key, p) { p = p || SIM.getProvider(); if (p === "demo" || !key) return; ssSet(keySlot(p), key); changed(); };
  SIM.clearKey = function (p) { p = p || SIM.getProvider(); ssDel(keySlot(p)); changed(); };
  /* Live = a real provider is picked AND it has a key in this tab. Anything else runs the lab's scripted reply. */
  SIM.isLive = function () { var p = SIM.getProvider(); return p !== "demo" && !!SIM.getKey(p); };
  SIM.modelInfo = function () {
    var p = SIM.getProvider(), m = MODELS[p], live = SIM.isLive();
    return { provider: live ? p : "demo", picked: p, label: live ? m.label : MODELS.demo.label,
             short: live ? m.short : MODELS.demo.short, model: live ? m.model : "scripted", live: live,
             pickedLabel: m.label, hasKey: !!SIM.getKey(p) };
  };

  function friendlyError(status, data, host) {
    var m = data && data.error && (data.error.message || data.error.status);
    if (status === 401 || (status === 400 && /api.?key|x-api-key|authentication/i.test(m || ""))) return { code: "auth", message: "The API key was rejected (" + status + "). Check it belongs to the provider you picked, or switch to Demo mode." };
    if (status === 403) return { code: "forbidden", message: "Access denied (403). This key may not have access to the model." };
    if (status === 404) return { code: "model", message: "Model not found (404). This key's account may not offer the model yet." };
    if (status === 429) return { code: "rate", message: "Rate limit or quota reached (429). Wait a few seconds and try again." };
    if (status === 529 || status === 503) return { code: "busy", message: host + " is overloaded (" + status + "). Try again in a moment." };
    return { code: "http", message: "The AI service returned an error (" + status + ")" + (m ? ": " + String(m).slice(0, 200) : ".") };
  }
  function err(info) { var e = new Error(info.message); e.code = info.code; return e; }

  function post(m, headers, body) {
    if (typeof root.fetch !== "function") return Promise.reject(err({ code: "network", message: "This browser cannot make network calls." }));
    return root.fetch(m.url, { method: "POST", headers: headers, body: JSON.stringify(body) }).then(function (res) {
      return res.json().catch(function () { return {}; }).then(function (data) {
        if (!res.ok) throw err(friendlyError(res.status, data, m.host));
        return data;
      });
    }, function () { throw err({ code: "network", message: "Could not reach " + m.host + ". Check the internet connection, or switch to Demo mode." }); });
  }

  /* Pull a JSON object or array out of model text (handles ```json fences and chatter around it). */
  SIM.parseJSON = function (text) {
    if (text == null) return null;
    var t = String(text).replace(/```(?:json)?/gi, "");
    var a = t.indexOf("{"), b = t.lastIndexOf("}"), c = t.indexOf("["), d = t.lastIndexOf("]");
    var tries = [];
    if (a >= 0 && b > a) tries.push(t.slice(a, b + 1));
    if (c >= 0 && d > c) tries.push(t.slice(c, d + 1));
    if (c >= 0 && c < a) tries.reverse();
    for (var i = 0; i < tries.length; i++) { try { return JSON.parse(tries[i]); } catch (e) {} }
    return null;
  };

  var JSON_RULE = "\n\nReply with one JSON value only. No prose and no code fences.";

  /* The one LLM call every lab uses (through ctx.llm). Rejects when not live: labs supply scripted replies in Demo. */
  SIM.llm = function (opts) {
    opts = opts || {};
    var p = SIM.getProvider(), m = MODELS[p], key = SIM.getKey(p);
    if (p === "demo" || !key) return Promise.reject(err({ code: "demo", message: "Demo mode: no live model picked." }));
    var system = String(opts.system || "") + (opts.json ? JSON_RULE : "");
    var messages = (opts.messages || []).map(function (t) { return { role: t.role === "assistant" ? "assistant" : "user", content: String(t.content) }; });
    var maxTokens = opts.maxTokens || 2000;
    function done(text, refusal, category) {
      return { text: text || "", json: opts.json && !refusal ? SIM.parseJSON(text) : null, refusal: !!refusal,
               category: category || null, provider: p, model: m.model, label: m.short, demo: false };
    }
    if (m.kind === "anthropic") {
      var h = { "content-type": "application/json", "x-api-key": key, "anthropic-version": "2026-10-21",
                "anthropic-dangerous-direct-browser-access": "true" };
      // No temperature / top_p / top_k: Haiku 5.5 returns 400 on them.
      var b = { model: m.model, max_tokens: maxTokens, system: system, messages: messages, output_config: { effort: "low" } };
      return post(m, h, b).then(function (data) {
        if (data.stop_reason === "refusal") return done("", true, data.stop_details && data.stop_details.category);
        // Haiku 5.5 may send thinking blocks first: read only the text blocks.
        var text = (data.content || []).filter(function (x) { return x.type === "text"; }).map(function (x) { return x.text; }).join("").trim();
        return done(text);
      });
    }
    if (m.kind === "gemini") {
      return post(m, { "content-type": "application/json", "x-goog-api-key": key }, {
        systemInstruction: { parts: [{ text: system }] },
        contents: messages.map(function (t) { return { role: t.role === "assistant" ? "model" : "user", parts: [{ text: t.content }] }; }),
        generationConfig: { maxOutputTokens: 8192, thinkingConfig: { thinkingLevel: "low" } }
      }).then(function (data) {
        if (data.promptFeedback && data.promptFeedback.blockReason) return done("", true, data.promptFeedback.blockReason);
        var c = data.candidates && data.candidates[0];
        var text = ((c && c.content && c.content.parts) || []).filter(function (x) { return x.text && !x.thought; }).map(function (x) { return x.text; }).join("").trim();
        if (!text && c && c.finishReason === "SAFETY") return done("", true, "SAFETY");
        return done(text);
      });
    }
    // OpenAI and MiniMax: Chat Completions shape.
    return post(m, { "content-type": "application/json", "authorization": "Bearer " + key },
      Object.assign({ model: m.model, messages: [{ role: "system", content: system }].concat(messages) }, m.params)).then(function (data) {
        var msg = data.choices && data.choices[0] && data.choices[0].message;
        if (msg && msg.refusal) return done("", true, "refusal");
        var t = (msg && msg.content) || "";
        return done(String(t).replace(/<think>[\s\S]*?<\/think>/g, "").trim());
      });
  };

  /* A tiny real request through the same path as the labs. */
  SIM.testKey = function () {
    return SIM.llm({ system: "This is a connection test. Reply with the single word OK.", messages: [{ role: "user", content: "Connection test" }], maxTokens: 300 });
  };

  /* ---------- Key panel (hub and every lab page) ---------- */
  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  var panelSeq = 0;
  SIM.mountKeyPanel = function (el) {
    if (!el || typeof document === "undefined") return;
    var n = ++panelSeq, id = function (s) { return "kp" + n + "-" + s; };
    el.innerHTML =
      '<form id="' + id("form") + '" autocomplete="off" onsubmit="return false">' +
      '<div class="row">' +
      '<label for="' + id("prov") + '" class="sr-label"><b>Model</b></label>' +
      '<select id="' + id("prov") + '">' + ORDER.map(function (p) { return '<option value="' + p + '">' + esc(MODELS[p].label) + (p === DEFAULT_PROVIDER ? " (default)" : "") + "</option>"; }).join("") + "</select>" +
      "</div>" +
      '<div class="row" id="' + id("keyrow") + '" style="margin-top:10px">' +
      '<label for="' + id("key") + '" class="sr-label"><b>API key</b></label>' +
      '<input type="password" id="' + id("key") + '" autocomplete="off" spellcheck="false">' +
      '<button type="button" class="secondary" id="' + id("save") + '">Save key</button>' +
      '<button type="button" class="ghost" id="' + id("test") + '">Test key</button>' +
      '<button type="button" class="ghost" id="' + id("clear") + '">Clear key</button>' +
      "</div>" +
      '<p class="status" id="' + id("st") + '" role="status" aria-live="polite"></p>' +
      '<p class="keyhelp">Use a training key with a low spend limit, never a production key. Each provider keeps its own slot, so an Anthropic, OpenAI, MiniMax and Gemini key can sit side by side. Keys live in this browser tab only (session storage), are never written to the course repo, and go only to the provider you picked. With no key, or in Demo mode, every lab runs its scripted agent so the class can follow each step offline.</p></form>';
    var $ = function (s) { return document.getElementById(id(s)); };
    var seq = 0;
    function show(msg, cls) { var st = $("st"); st.className = "status" + (cls ? " " + cls : ""); st.textContent = msg; }
    function refresh() {
      seq++;
      var p = SIM.getProvider(), m = MODELS[p], k = SIM.getKey(p);
      $("prov").value = p;
      $("keyrow").style.display = p === "demo" ? "none" : "";
      $("key").placeholder = "Paste your " + (m.keyHint || "API key");
      $("test").disabled = false;
      if (p === "demo") show("Demo mode: every lab runs its scripted agent. No network calls.", "");
      else if (k) show("Live: " + m.label + " (" + m.model + "). Key saved for this tab, ending …" + k.slice(-4) + ".", "ok");
      else show("No " + m.short + " key in this tab yet, so the labs run in Demo mode (scripted).", "bad");
    }
    function test(after) {
      var p = SIM.getProvider(), m = MODELS[p], k = SIM.getKey(p), my = ++seq;
      if (p === "demo") return;
      if (!k) { show("No key saved yet. Paste a key and press Save key.", "bad"); return; }
      $("test").disabled = true; show("Testing " + m.label + "...", "");
      SIM.testKey().then(function (r) {
        if (my !== seq) return; $("test").disabled = false;
        if (r.refusal) show("✓ Key works: " + m.short + " answered (with a refusal, which still proves the connection).", "ok");
        else show("✓ Key works: " + m.short + " replied. Key ends …" + k.slice(-4) + ".", "ok");
      }, function (e) {
        if (my !== seq) return; $("test").disabled = false;
        if (after === "save" && e.code === "auth") { SIM.clearKey(p); show("✗ Key rejected and removed. " + e.message, "bad"); return; }
        show("✗ Key test failed. " + e.message, "bad");
      });
    }
    $("prov").addEventListener("change", function () { SIM.setProvider($("prov").value); });
    $("save").addEventListener("click", function () {
      var v = $("key").value.trim();
      if (!v) { show("Paste your API key first.", "bad"); return; }
      SIM.saveKey(v); $("key").value = ""; refresh(); test("save");
    });
    $("key").addEventListener("keydown", function (e) { if (e.key === "Enter") $("save").click(); });
    $("test").addEventListener("click", function () { test(); });
    $("clear").addEventListener("click", function () { SIM.clearKey(); refresh(); });
    SIM.onModelChange(refresh);
    refresh();
  };
})(typeof window !== "undefined" ? window : globalThis);
