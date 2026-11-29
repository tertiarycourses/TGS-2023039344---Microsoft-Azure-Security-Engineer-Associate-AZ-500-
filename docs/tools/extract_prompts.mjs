// Usage: node docs/tools/extract_prompts.mjs [01 02 ... | all] [--out file.json]
// Dumps every registered lab prompt as JSON: [{lab, id, role, json, system, user, expect}] for tools/live_test.py.
import fs from "node:fs";
import { loadLabs } from "./simload.mjs";

const argv = process.argv.slice(2);
const oi = argv.indexOf("--out");
const out = oi >= 0 ? argv[oi + 1] : null;
const which = argv.filter((_, i) => oi < 0 || (i !== oi && i !== oi + 1));
const { SIM, ids } = loadLabs(which);
const rows = [];
for (const id of ids) {
  const lab = SIM.labs[`lab-${id}`];
  for (const p of lab.prompts || []) rows.push({ lab: `lab-${id}`, id: p.id, role: p.role, json: !!p.json, maxTokens: p.maxTokens || null, system: p.system, user: p.user, expect: p.expect || {} });
}
const text = JSON.stringify(rows, null, 2);
if (out) { fs.writeFileSync(out, text); console.error(`RESULT: wrote ${rows.length} prompts from ${ids.length} lab(s) to ${out}`); }
else process.stdout.write(text + "\n");
