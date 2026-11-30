// Shared loader for the Node tools: runs catalogue.js, sim.js and lab modules in a sandbox with no DOM.
// Usage (from another tool): import { loadLabs } from "./simload.mjs"; const { SIM, ids } = loadLabs(["01"]);
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

export const DOCS = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

export function listLabIds() {
  const dir = path.join(DOCS, "sims");
  if (!fs.existsSync(dir)) return [];
  return fs.readdirSync(dir).filter((f) => /^lab-\d\d\.js$/.test(f)).map((f) => f.slice(4, 6)).sort();
}

export function loadLabs(which) {
  let ids = !which || which.length === 0 || which.includes("all") ? listLabIds() : which.map((w) => String(w).padStart(2, "0"));
  // Labs with no sims/lab-NN.js (25-28, the realistic AI attack labs) run on aisim.html: tested by test_aisim.mjs.
  const skipped = ids.filter((id) => !fs.existsSync(path.join(DOCS, `sims/lab-${id}.js`)) && +id > 24);
  ids = ids.filter((id) => !skipped.includes(id));
  const sandbox = { console, setTimeout, clearTimeout, Promise, Date, Math, JSON };
  vm.createContext(sandbox);
  const run = (rel) => vm.runInContext(fs.readFileSync(path.join(DOCS, rel), "utf8"), sandbox, { filename: rel });
  run("assets/catalogue.js");
  run("assets/sim.js"); // providers.js is not loaded: no keys, no network, so every LLM step uses its scripted reply.
  for (const id of ids) {
    const rel = `sims/lab-${id}.js`;
    if (!fs.existsSync(path.join(DOCS, rel))) throw new Error(`missing ${rel}`);
    run(rel);
  }
  // parseJSON lives in providers.js; give the engine a copy for scripted string replies.
  if (!sandbox.SIM.parseJSON) sandbox.SIM.parseJSON = (t) => { const a = String(t).indexOf("{"), b = String(t).lastIndexOf("}"); try { return JSON.parse(String(t).slice(a, b + 1)); } catch { return null; } };
  return { SIM: sandbox.SIM, ids, skipped };
}
