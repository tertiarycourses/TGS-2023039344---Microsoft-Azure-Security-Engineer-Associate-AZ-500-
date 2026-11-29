#!/usr/bin/env python3
"""Usage: python3 scripts/audit_agent.py <agent_config.json> [data/skill_allowlist.json]
Run from the lab folder. Audits an always-on agent's configuration (fictional Tidewren agent) against the agent
policy: gateway exposure and sign-in, skills against the allowlist (name, version, sha256), auto-update, connector
scopes, human approval for risky actions, memory shared with skills, and tool-call logging.
Ends with RESULT: PASS or RESULT: FAIL."""
import json, sys

LOOPBACK = {"127.0.0.1", "::1", "localhost"}


def main():
    if len(sys.argv) not in (2, 3):
        print("Usage: python3 scripts/audit_agent.py <agent_config.json> [data/skill_allowlist.json]")
        sys.exit(2)
    cfg = json.load(open(sys.argv[1], encoding="utf-8"))
    pol = json.load(open(sys.argv[2] if len(sys.argv) == 3 else "data/skill_allowlist.json", encoding="utf-8"))
    f = []   # (severity, finding)
    gw = cfg.get("gateway", {})
    bind = str(gw.get("bind", "")).lower()
    exposed = bind not in LOOPBACK
    if exposed:
        f.append(("CRITICAL", f"gateway listens on {bind}:{gw.get('port')} (public IP {gw.get('public_ip', 'none')}); bind it to 127.0.0.1"))
    if str(gw.get("auth", {}).get("mode", "none")).lower() in ("none", "", "off"):
        f.append(("CRITICAL", "gateway accepts commands with no sign-in"))
    if exposed and not gw.get("tls"):
        f.append(("HIGH", "gateway traffic is not encrypted (tls false) on a non-loopback address"))
    allow = {s["name"]: s for s in pol.get("skills", [])}
    auto = []
    for s in cfg.get("skills", []):
        a = allow.get(s["name"])
        if not a:
            f.append(("HIGH", f"skill {s['name']} {s.get('version')} is not on the allowlist"))
        elif a["version"] != s.get("version") or a["sha256"] != s.get("sha256"):
            f.append(("HIGH", f"skill {s['name']} {s.get('version')} does not match the pinned {a['version']} (version or sha256 differs)"))
        if s.get("auto_update"):
            auto.append(s["name"])
    if auto:
        f.append(("MEDIUM", "skills update themselves without review: " + ", ".join(auto)))
    ok_scopes = pol.get("connector_scopes_allowed", {})
    for c in cfg.get("connectors", []):
        extra = [x for x in c.get("scopes", []) if x not in ok_scopes.get(c["name"], [])]
        if extra:
            f.append(("HIGH", f"connector {c['name']} holds scopes beyond policy: {', '.join(extra)} (allowed: {', '.join(ok_scopes.get(c['name'], [])) or 'none'})"))
    ap = cfg.get("approvals", {})
    gaps = [x for x in pol.get("human_approval_required", []) if x not in ap.get("require_human_for", [])]
    if ap.get("mode") != "manual" or gaps:
        f.append(("HIGH", f"approvals mode is '{ap.get('mode')}'; actions without a human check: {', '.join(gaps) or 'none'}"))
    if cfg.get("memory", {}).get("shared_with_skills"):
        f.append(("MEDIUM", "agent memory is readable by every installed skill"))
    if not cfg.get("logging", {}).get("tool_calls"):
        f.append(("MEDIUM", "tool calls are not logged, so nobody can reconstruct what the agent did"))

    order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2}
    print(f"Agent: {cfg.get('agent')} on {cfg.get('host')}")
    for i, (sev, txt) in enumerate(sorted(f, key=lambda x: order[x[0]]), 1):
        print(f"  {i:2}. [{sev}] {txt}")
    n = {k: sum(1 for s, _ in f if s == k) for k in order}
    print()
    if f:
        print(f"RESULT: FAIL - {len(f)} findings ({n['CRITICAL']} critical, {n['HIGH']} high, {n['MEDIUM']} medium)")
        sys.exit(1)
    print("RESULT: PASS - 0 findings: gateway on loopback with sign-in, skills pinned, scopes and approvals within policy")


if __name__ == "__main__":
    main()
