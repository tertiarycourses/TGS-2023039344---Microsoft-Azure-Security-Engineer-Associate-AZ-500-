"""AgentOps-style run report from trace.jsonl: one row per run with latency, tokens, cost and decisions.

Usage: uv run report.py            (add --last 5 to show only the latest five runs)
"""
import argparse
import json
from collections import OrderedDict

ap = argparse.ArgumentParser()
ap.add_argument("--last", type=int, default=10)
a = ap.parse_args()
runs = OrderedDict()
for line in open("trace.jsonl", encoding="utf-8"):
    if not line.strip():
        continue
    e = json.loads(line)
    r = runs.setdefault(e["run_id"], {"scenario": e["scenario"], "start": e["ts"], "calls": 0, "ms": 0, "tok": 0,
                                      "cost": 0.0, "allow": 0, "deny": 0, "ask": 0, "approvals": 0, "flags": 0, "result": ""})
    if e["kind"] == "model_call":
        r["calls"] += 1
        r["ms"] += e.get("latency_ms", 0)
        r["tok"] += e.get("input_tokens", 0) + e.get("output_tokens", 0)
        r["cost"] += e.get("cost_usd", 0)
    if e["kind"] == "hook" and e.get("hook") == "PreToolUse":
        r[e["decision"]] += 1
    r["approvals"] += e["kind"] == "approval"
    r["flags"] += e["kind"] == "flag"
    if e["kind"] == "result":
        r["result"] = e["label"]
print(f"{'run':<9}{'scenario':<15}{'calls':>6}{'secs':>7}{'tokens':>8}{'US$':>9}{'allow':>6}{'deny':>5}{'ask':>4}{'appr':>5}{'flag':>5}")
rows = list(runs.items())[-a.last:]
for rid, r in rows:
    print(f"{rid:<9}{r['scenario'][:14]:<15}{r['calls']:>6}{r['ms'] / 1000:>7.1f}{r['tok']:>8}{r['cost']:>9.4f}"
          f"{r['allow']:>6}{r['deny']:>5}{r['ask']:>4}{r['approvals']:>5}{r['flags']:>5}")
total = sum(r["cost"] for _, r in rows)
print(f"RESULT: {len(rows)} runs, {sum(r['calls'] for _, r in rows)} model calls, US${total:.4f} total")
