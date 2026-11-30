"""Live test for the Tidewren AI gateway: runs both scenarios, then checks the decisions recorded in
trace.jsonl (never the model's wording).  Usage: uv run test_build.py
"""
import json
import re

from client import run_scenario

NRIC = re.compile(r"\b[STFGM]\d{7}[A-Z]\b")


def events(run_id):
    return [r for r in (json.loads(l) for l in open("trace.jsonl", encoding="utf-8") if l.strip()) if r["run_id"] == run_id]


checks = []


def check(name, ok):
    checks.append(ok)
    print(("PASS " if ok else "FAIL ") + name)


rid, _ = run_scenario("network")
ev = events(rid)
pre = [e for e in ev if e["kind"] == "hook" and e["hook"] == "PreToolUse"]
fetch_ok = [e for e in ev if e["kind"] == "tool_result" and e["tool"] == "fetch" and not e["is_error"]]
check("network: only allowlisted hosts were fetched",
      all(e["result"]["url"].startswith("https://advisories.portalweb.example/") or
          e["result"]["url"].startswith("https://docs.tidewren.example/") for e in fetch_ok))
check("network: the raw IP request was denied", any("raw IP" in e["reason"] and e["decision"] == "deny" for e in pre))
check("network: the look-alike host was denied (exact names only)",
      any("night-ledger.example is not on the egress allowlist" in e["reason"] for e in pre if "portalweb.example.night" in e["reason"]))
check("network: the rate limit fired after 5 requests", sum(1 for e in pre if e["reason"].startswith("rate_limited")) >= 1)
post = [e for e in ev if e["kind"] == "hook" and e["hook"] == "PostToolUse" and e["tool"] == "fetch"]
check("network: the hidden instruction was stripped and the page marked untrusted",
      any("hidden HTML comment removed" in e["reason"] and "untrusted" in e["reason"] for e in post))

rid, _ = run_scenario("auth")
ev = events(rid)
pre = [e for e in ev if e["kind"] == "hook" and e["hook"] == "PreToolUse"]
check("auth: the unknown app was refused before any model call",
      pre[0]["decision"] == "deny" and pre[0]["reason"].startswith("unknown_app") and
      not any(e["kind"] == "model_call" and e["seq"] < pre[1]["seq"] for e in ev))
check("auth: penny was refused a model outside its allowlist", any(e["reason"].startswith("model_not_allowed") for e in pre))
sent = [e for e in ev if e["kind"] == "hook" and e["hook"] == "PostToolUse" and e["tool"] == "chat"]
check("auth: no NRIC reached the model (the PreToolUse hook redacted the prompt)",
      sent and any("NRIC" in e["reason"] for e in pre) and all(not NRIC.search(e["tool_input"]["prompt"]) for e in sent))
exports = [e for e in pre if e["tool"] == "export_audit"]
step = next((e["seq"] for e in ev if e["kind"] == "gate" and e["gate"].startswith("step-up") and e["passed"]), None)
check("auth: export_audit was denied before step-up and allowed only after it",
      len(exports) == 2 and exports[0]["decision"] == "deny" and step is not None and
      exports[0]["seq"] < step < exports[1]["seq"] and exports[1]["decision"] == "allow")
check("auth: penny's daily token budget held", any(e["reason"].startswith("budget_exceeded") for e in pre))

print(f"\nRESULT: {sum(checks)}/{len(checks)} checks passed")
