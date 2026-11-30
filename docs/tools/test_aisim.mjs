// Usage: node docs/tools/test_aisim.mjs
// Headless test of the incident replay (docs/aisim.html): loads assets/aisim-data.js and assets/aisim.js with no DOM.
// For every scenario: it loads, plays to the end following the record, every applied effect sets the asset state the
// data says, human gates pause until answered, "Attack only" replays red events and ends on the without_defence numbers,
// and a What-if Reject at a containment gate raises the counters that grow while the attacker runs. Ends with one RESULT line.
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const DOCS = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const sandbox = { console, setTimeout, clearTimeout, Promise, Date, Math, JSON };
vm.createContext(sandbox);
for (const f of ["assets/aisim-data.js", "assets/aisim.js"]) vm.runInContext(fs.readFileSync(path.join(DOCS, f), "utf8"), sandbox, { filename: f });
const { AS, AISIM } = sandbox;

let fails = 0, checks = 0;
const ok = (c, m) => { checks++; if (!c) { fails++; console.log("  FAIL " + m); } else console.log("  ok   " + m); };
const num = (v) => typeof v === "number" && isFinite(v);
console.log(`data: ${AISIM.meta.exported_from || "?"} (${AISIM.meta.version || "no version"})`);
ok(AISIM.scenarios.map((s) => s.id).join(",") === "t1,t2,t3,t4", "four scenarios t1..t4");

for (const sc of AISIM.scenarios) {
  console.log(`\n=== ${sc.id} · ${sc.title} (${sc.timeline.length} events)`);
  // 1. plays to the end following the record; states transition as the data says
  const run = AS.newRun(sc, {});
  let gates = 0, stateOK = true, guard = 0;
  while (!run.done && guard++ < 5000) {
    const before = run.i;
    const r = AS.next(run);
    if (r.gate) {
      gates++;
      ok(run.i === before && run.pending && run.log.length === before, `gate at event ${before + 1} (${r.ev.actor}) pauses the replay`);
      const r2 = AS.next(run);
      ok(r2.gate && run.i === before, `gate at event ${before + 1} stays paused until answered`);
      AS.decide(run, AS.recordChoice(r.ev) === "approved");
    }
    const e = run.log[run.log.length - 1];
    if (e && e.ev.effect && !e.suppressed && run.states[e.ev.effect.asset] !== e.ev.effect.state && run.log.length === run.i) {
      // a later event in the same step cannot overwrite, so this must match
      stateOK = false;
    }
  }
  ok(run.done && run.log.length === sc.timeline.length, "plays to the end: " + run.log.length + " events");
  ok(stateOK, "each applied effect sets the asset state from the data");
  const lastState = {};
  sc.timeline.forEach((e) => { if (e.effect) lastState[e.effect.asset] = e.effect.state; });
  ok(Object.keys(lastState).every((a) => run.states[a] === lastState[a]), "final asset states match the last effect per asset");
  const lastMetric = {};
  sc.timeline.forEach((e) => Object.entries(e.metrics || {}).forEach(([k, v]) => { if (num(v)) lastMetric[k] = v; }));
  const c = AS.counters(run);
  ok(Object.keys(lastMetric).every((k) => c[k] === lastMetric[k]), "final counters equal the last recorded metrics");
  const expectGates = sc.timeline.filter((e, i) => AS.isGate(sc.timeline, i)).length;
  ok(gates === expectGates && gates > 0, `${gates} human gate(s) paused the replay`);
  ok(run.choices.every((x) => x.agreed), "following the record: every choice matches");

  // 2. attack only
  const ao = AS.playAll(AS.newRun(sc, { attackOnly: true }));
  const wo = sc.without_defence;
  ok(ao.events.every((e) => e.side === "red") && ao.events.length === sc.timeline.filter((e) => e.side === "red").length, "attack only replays red events only");
  const aoo = AS.outcome(ao);
  ok(Object.keys(wo).every((k) => aoo[k] === wo[k]), "attack only ends on the without_defence outcome: " + JSON.stringify(aoo));
  ok(JSON.stringify(Object.fromEntries(Object.keys(sc.with_defence).map((k) => [k, AS.outcome(run)[k]]))) === JSON.stringify(sc.with_defence), "record replay ends on the with_defence outcome");
  ok(ao.choices.length === 0, "attack only has no human gates");
  ok(Object.values(ao.states).every((s) => !["blocked", "contained", "recovered"].includes(s)), "attack only leaves no system blocked, contained or recovered");

  // 3. what if: reject the first containment gate
  const bad = AS.badKeys(sc), grow = Object.keys(AS.growth(sc));
  const wi = AS.newRun(sc, { whatIf: true });
  let rejected = false;
  AS.playAll(wi, (ev, r) => {
    const rec = AS.recordChoice(ev) === "approved";
    if (!rejected && rec && AS.containmentAt(r.events, r.pending.i)) { rejected = true; return false; }
    return rec;
  });
  const wic = AS.counters(wi), wio = AS.outcome(wi), wis = sc.with_defence;
  const ch = wi.choices.find((x) => x.whatIf);
  ok(ch && ch.learner === "rejected" && !ch.agreed, "what if: the first approved containment gate was rejected and scored as differing (" + (ch ? ch.clock + " " + ch.actor : "none") + ")");
  if ((bad.length || grow.length) && ch && ch.whatIf) {
    const upC = grow.filter((k) => wic[k] > c[k]), upO = bad.filter((k) => wio[k] > wis[k]);
    ok(upC.length + upO.length > 0, "what if Reject raises " + [...upC.map((k) => `${k} ${c[k]}→${wic[k]}`), ...upO.map((k) => `${k} ${wis[k]}→${wio[k]}`)].join(", "));
    ok(bad.every((k) => wio[k] <= Math.max(wo[k], wis[k])), "what if outcome stays at or under the without_defence ceiling");
    ok(wi.log.some((e) => e.suppressed), "what if: the rejected containment step did not happen");
  } else ok(true, "what if: first gate is not a containment step or no counter grows; nothing to compare");
  // record mode: the same Reject does not change the replay
  const rm = AS.playAll(AS.newRun(sc, {}), (() => { let f = true; return (ev) => { if (f) { f = false; return false; } return true; }; })());
  ok(JSON.stringify(AS.counters(rm)) === JSON.stringify(c), "record mode: a Reject is scored but the replay still follows the data");
  ok(AS.summary(wi).events.length === sc.timeline.length && AS.summary(wi).your_choices.length >= 1, "export summary carries events and choices");
  // 4. exfiltration channels (Lab 28 / t4 when the data supports it)
  const chans = AS.channelList(sc);
  if (chans.length) {
    const touched = chans.filter((ch) => sc.timeline.some((e) => AS.channelOf(sc, e) === ch.id));
    ok(touched.every((ch) => run.chan[ch.id] !== "quiet"), `channels: ${chans.length} listed, every channel with events changes state (${JSON.stringify(run.chan)})`);
    ok(touched.filter((ch) => sc.timeline.some((e) => e.side === "red" && AS.channelOf(sc, e) === ch.id)).every((ch) => ao.chan[ch.id] === "leaking"), "channels: with no defences every attempted channel leaks");
    ok(touched.some((ch) => ["blocked", "stopped"].includes(run.chan[ch.id])), "channels: the defended record blocks or stops at least one channel");
  } else console.log("  (no exfiltration channels in this scenario)");
}
console.log(fails ? `\nRESULT: FAIL - ${fails} of ${checks} checks failed` : `\nRESULT: PASS - ${checks} checks; 4 scenarios replayed, gates, attack-only and what-if hold`);
process.exit(fails ? 1 : 0);
