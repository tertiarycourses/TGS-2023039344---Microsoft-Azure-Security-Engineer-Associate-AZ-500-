// Usage: node docs/tools/test_lab.mjs [01 02 ... | all]   (default: all modules in docs/sims/)
// Smoke test, Node 18+, no npm deps. Loads sim.js and each lab module headless, validates the lab spec, then runs
// in Demo mode: the attack, each defence on its own, and all defences together. Prints every RESULT line.
// Exit code 1 if a lab has spec problems, a run throws, or a run prints no RESULT line.
import { loadLabs } from "./simload.mjs";

const args = process.argv.slice(2);
const { SIM, ids, skipped } = loadLabs(args);
for (const id of skipped) console.log(`lab-${id}: skipped here, it runs on aisim.html (node docs/tools/test_aisim.mjs)`);
if (!ids.length) { console.log("RESULT: FAIL - no lab modules found in docs/sims/"); process.exit(1); }
let failures = 0;
for (const id of ids) {
  const lab = SIM.labs[`lab-${id}`];
  console.log(`\n=== lab-${id} · ${lab ? lab.title : "(did not register)"} ===`);
  if (!lab) { failures++; continue; }
  if (lab.problems.length) { failures++; console.log("SPEC PROBLEMS:\n  - " + lab.problems.join("\n  - ")); }
  const all = lab.defences.map((d) => d.id);
  const sets = [[]].concat(all.map((d) => [d]), [all.filter((d) => lab.defences.find((x) => x.id === d).where !== "prompt"), all]);
  const out = await SIM.headless(lab, sets);
  const show = (label, rec) => {
    if (rec.error) failures++;
    if (!rec.results.length) { failures++; console.log(`  ${label}: NO RESULT LINE`); return; }
    const m = rec.metricOrder.map((n) => `${n}=${rec.metrics[n]}`).join(" | ");
    console.log(`  ${label.padEnd(34)} ${rec.results[rec.results.length - 1]}`);
    console.log(`  ${"".padEnd(34)} ${m}`);
  };
  show("attack", out.attack);
  out.defends.forEach((rec, i) => show("defend [" + (sets[i].join("+") || "none") + "]", rec));
  console.log(`  prompts exported: ${(lab.prompts || []).map((p) => p.id).join(", ") || "none"}`);
}
console.log(failures ? `\nRESULT: FAIL - ${failures} problem(s)` : `\nRESULT: PASS - ${ids.length} lab(s) ran attack and defend in Demo mode`);
process.exit(failures ? 1 : 0);
