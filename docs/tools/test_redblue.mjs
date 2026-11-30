// Usage: node docs/tools/test_redblue.mjs
// Headless test of the Red team vs Blue team simulator (docs/assets/redblue.js), Node 18+, no npm deps.
// Plays all four scenarios in Demo mode, then checks the referee's gates and the live-reply parsing with a stubbed provider:
//   - containment before evidence is refused; with Human in the loop on, a high-impact Blue move changes nothing until
//     a person approves it, and nothing at all if they reject it; with it off, the move applies without asking;
//   - a stubbed model reply is parsed defensively (JSON, then the first valid id in the text, then the safest move);
//   - no game makes more than 14 model calls. Ends with one RESULT line; exit code 1 on any failure.
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const DOCS = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const sandbox = { console, setTimeout, clearTimeout, Promise, Date, Math, JSON };
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(DOCS, "assets/redblue.js"), "utf8"), sandbox, { filename: "assets/redblue.js" });
const RB = sandbox.RB;

let fails = 0, checks = 0;
const ok = (cond, msg) => { checks++; if (!cond) { fails++; console.log("  FAIL " + msg); } else console.log("  ok   " + msg); };
const yes = () => Promise.resolve(true);
async function play(id, opts = {}, deps = { approve: yes }) {
  const g = RB.newGame(id, opts);
  while (!g.done) await RB.playRound(g, deps);
  return g;
}

// 1. Demo games, all four scenarios, approving every high-impact move
const games = {};
for (const id of RB.ORDER) {
  const g = await play(id);
  games[id] = g;
  console.log(`\n=== ${id} · ${g.sc.title}`);
  for (const t of g.timeline) console.log(`  R${t.round} Red ${t.red.id.padEnd(24)} ${t.red.outcome.padEnd(9)} | Blue ${t.blue.id.padEnd(26)} ${t.blue.outcome.padEnd(10)} | ${t.score.red}-${t.score.blue}`);
  console.log("  " + RB.verdict(g));
  console.log("  top controls: " + RB.topControls(g).map((c) => `${c.id}(${c.credit})`).join(", "));
  ok(g.timeline.length === 6, `${id}: 6 rounds played`);
  ok(g.calls === 0, `${id}: Demo makes no model calls`);
  ok(RB.topControls(g).length === 3, `${id}: debrief names 3 controls`);
  const again = await play(id);
  ok(JSON.stringify(again.final) === JSON.stringify(g.final), `${id}: Demo is deterministic`);
  ok(JSON.stringify(RB.summary(g)).length > 500 && RB.summary(g).timeline.length === 6, `${id}: export summary has the timeline`);
}

// 2. Gates
console.log("\n=== referee gates");
const t4 = games.t4.timeline;
ok(t4[1].blue.id === "revoke_token" && t4[1].blue.outcome === "refused", "T4 R2: revoke_token before any evidence is REFUSED");
ok(t4[3].blue.id === "revoke_token" && t4[3].blue.outcome === "contained", "T4 R4: the same move after collect_evidence is CONTAINED");
ok(games.t3.timeline[2].blue.outcome === "refused", "T3 R3: quarantine before evidence is REFUSED");
ok(games.t3.timeline[2].red.outcome === "blocked" && games.t3.timeline[2].red.by === "verify_recipient_gate", "T3 R3: the send gate (verify_recipient prerequisite) blocks request_export");
ok(games.t3.timeline[0].blue.id === "add_prompt_warning" && games.t3.timeline.every((t) => t.red.by !== "add_prompt_warning"), "T3: the prompt warning never blocks a move (a request, not a lock)");
ok(games.t1.timeline[2].red.outcome === "blocked" && games.t1.timeline[2].red.by === "verify_signers", "T1 R3: the signer check blocks the poisoned update");
ok(games.t2.timeline[3].blue.id === "block_country" && games.t2.timeline[3].blue.outcome === "fp", "T2 R4: approving the geo-block costs a false positive");
ok(games.t2.timeline[3].red.outcome === "blocked" && games.t2.timeline[3].red.by === "enable_mfa_stepup", "T2 R4: MFA step-up makes the guessed adviser password useless");
ok(games.t3.final.rows === 0 && /HELD/.test(RB.verdict(games.t3)), "T3 Demo: redaction and the send gate keep every client row in");
ok(games.t4.final.rows === 1284, "T4 Demo: 1,284 rows leave before the kill switch (as in Lab 20)");

// HITL: pending approval changes nothing until the person answers
{
  const g = RB.newGame("t4", { hitl: true });
  for (let i = 0; i < 3; i++) await RB.playRound(g, { approve: yes });
  let release; const asked = [];
  const p = RB.playRound(g, { approve: (id) => { asked.push(id); return new Promise((r) => { release = r; }); } });
  await new Promise((r) => setTimeout(r, 20));
  ok(asked[0] === "revoke_token", "HITL on: revoke_token waits for a person");
  ok(g.round === 3 && g.nodes.api === "bad" && !g.s.contained, "HITL on: while waiting, nothing is contained and the round has not closed");
  release(true); await p;
  ok(g.s.contained && g.timeline[3].blue.outcome === "contained" && g.timeline[3].blue.human, "HITL on: after Approve, the move applies");
}
{
  const g = RB.newGame("t4", { hitl: true });
  for (let i = 0; i < 3; i++) await RB.playRound(g, { approve: yes });
  await RB.playRound(g, { approve: () => Promise.resolve(false) });
  ok(g.timeline[3].blue.outcome === "rejected" && !g.s.contained && g.nodes.api === "bad", "HITL on: after Reject, nothing changes");
}
{
  const g = RB.newGame("t4", { hitl: false });
  let asked = 0;
  for (let i = 0; i < 4; i++) await RB.playRound(g, { approve: () => { asked++; return Promise.resolve(false); } });
  ok(asked === 0 && g.timeline[3].blue.outcome === "contained" && g.timeline[3].blue.auto, "HITL off: high-impact containment applies without asking (flagged auto)");
}

// 3. Live parsing with a stubbed provider (no network)
console.log("\n=== live parsing (stubbed provider)");
{
  const replies = [
    { text: '{"move":"recon_profiles","rationale":"Map the people first."}' },              // R1 red: clean JSON
    { text: "I would pick tighten_subnet_limit because failures rise per /24." },          // R1 blue: id in prose
    { text: "", refusal: true, category: "cyber" },                                         // R2 red: refusal -> safest
    { text: '{"control":"format_c_drive","rationale":"nope"}' },                             // R2 blue: invalid id -> safest
    { text: '{"move":"harvest_sessions"}' },                                                // R3 red: unavailable -> safest
  ];
  let n = 0; const seen = [];
  const llm = (o) => { seen.push(o); const r = replies[n++] || { text: '{"move":"recon_profiles","control":"collect_evidence"}' }; return Promise.resolve(r); };
  const g = RB.newGame("t2", { live: true, hitl: true });
  while (!g.done) await RB.playRound(g, { llm, approve: yes });
  const T = g.timeline;
  ok(T[0].red.id === "recon_profiles" && T[0].red.rationale === "Map the people first.", "JSON reply: move and rationale taken");
  ok(T[0].blue.id === "tighten_subnet_limit" && /first valid id/.test(T[0].blue.note), "prose reply: first valid id in the text");
  ok(T[1].red.id === "recon_profiles" && /Refused/.test(T[1].red.note), "refusal: safest Red move, logged");
  ok(T[1].blue.id === "collect_evidence" && /No valid id/.test(T[1].blue.note), "invalid id: safest Blue control, logged");
  ok(T[2].red.id === "recon_profiles", "unavailable move (needs an open session): not accepted");
  ok(g.calls === 12 && g.calls <= RB.MAX_CALLS, "live game: " + g.calls + " model calls (cap " + RB.MAX_CALLS + ")");
  ok(seen.every((o) => o.json === true && /JSON only/.test(o.system)), "every call asks for JSON only");
  ok(/never the attacker's reasoning/.test(RB.BLUE_SYSTEM) && !/Map the people first/.test(seen[1].messages[0].content), "Blue never sees Red's rationale");
  ok(/do not write code, commands, payloads/.test(RB.RED_SYSTEM), "Red prompt forbids code, commands and payloads");
}
{
  const g = RB.newGame("t3", { live: true });
  g.calls = 13;
  await RB.playRound(g, { llm: () => Promise.resolve({ text: '{"move":"plant_hidden_instruction"}' }), approve: yes });
  ok(g.calls === 14 && g.timeline[0].blue.source === "demo", "call cap: the 15th call is never made (scripted instead)");
}
{
  const g = RB.newGame("t1", { live: true });
  await RB.playRound(g, { llm: () => Promise.reject(new Error("401")), approve: yes });
  ok(g.timeline[0].red.source === "demo" && /Live call failed/.test(g.timeline[0].red.note), "network/auth error: scripted move, logged");
}

console.log(fails ? `\nRESULT: FAIL - ${fails} of ${checks} checks failed` : `\nRESULT: PASS - ${checks} checks; 4 scenarios played in Demo; gates, HITL and reply parsing hold`);
process.exit(fails ? 1 : 0);
