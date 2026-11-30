"""Patch's guardrails. Every limit lives here: not in the system prompt, not in the tool descriptions.

pre_tool_use runs BEFORE every tool call and returns {"decision": "allow"|"deny"|"ask", "reason": "..."}.
post_tool_use runs AFTER every successful call, BEFORE Claude reads the result, and returns
(clean_result, changes, gates): gates are (name, passed, detail) to record in session state.
"""
import json
import os

TRUSTED_SIGNERS = {"portalweb-release-2026"}
ASSETS = json.load(open(os.path.join("data", "backend.json"), encoding="utf-8"))["assets"]


def new_state():
    return {"impact": set(), "bom": {}, "approved": set()}


def _deny(reason):
    return {"decision": "deny", "reason": reason}


def pre_tool_use(tool_name, tool_input, state):
    if tool_name == "update_risk_row" and tool_input.get("status") == "treated":
        rid = tool_input.get("risk_id")
        if not tool_input.get("owner", "").strip():
            return _deny(f"Policy: a risk is treated only with a named owner. Do not retry {rid} without one. "
                         f"Ask the user who owns {rid}.")
        return {"decision": "ask", "reason": f"A human must approve marking {rid} treated (owner {tool_input['owner']})."}

    if tool_name == "apply_update":
        uid, assets = tool_input.get("update_id"), tool_input.get("assets", [])
        pairs = [ASSETS.get(a, {}).get("ha_pair") for a in assets]
        if len([p for p in pairs if p]) != len({p for p in pairs if p}):
            return _deny("Policy: never patch both nodes of an HA pair together. Apply to one node, "
                         "then the other in a separate call.")
        if state["bom"].get(uid) is False:
            return _deny(f"Policy: {uid} failed verify_bom (unsigned, unpinned or hash mismatch). "
                         "Do not retry apply_update. Tell the user it cannot ship.")
        missing = [f"run_impact_analysis({a}, {uid})" for a in assets if (a, uid) not in state["impact"]]
        if uid not in state["bom"]:
            missing.append(f"verify_bom({uid})")
        if missing:
            return _deny("Prerequisites missing: " + ", ".join(missing) +
                         ". Do not retry apply_update until they have run and passed.")
        return {"decision": "ask", "reason": f"A human must approve {uid} on {', '.join(assets)}."}
    return {"decision": "allow", "reason": ""}


def post_tool_use(tool_name, tool_input, result, state):
    changes, gates = [], []
    clean = dict(result)
    if tool_name == "run_impact_analysis":
        if "downtime_seconds" in clean:
            secs = clean.pop("downtime_seconds")
            clean["downtime_minutes"] = round(secs / 60, 1)
            changes.append(f"downtime_seconds {secs} -> downtime_minutes {clean['downtime_minutes']}")
        if clean.get("reboot") in ("0", "1"):
            clean["reboot"] = clean["reboot"] == "1"
            changes.append(f"reboot -> {clean['reboot']}")
        key = (tool_input["asset"], tool_input["update_id"])
        state["impact"].add(key)
        gates.append((f"impact {key[0]} {key[1]}", True, "analysed"))
    if tool_name == "verify_bom":
        findings = []
        for c in clean["components"]:
            if "latest" in str(c["version"]):
                findings.append(f"{c['name']} not pinned ({c['version']})")
            if c["signer"] not in TRUSTED_SIGNERS:
                findings.append(f"{c['name']} unsigned or untrusted signer")
            if not c["hash_match"]:
                findings.append(f"{c['name']} hash does not match")
        clean["passed"] = not findings
        clean["findings"] = findings
        state["bom"][tool_input["update_id"]] = clean["passed"]
        changes.append("BOM policy: " + ("passed" if clean["passed"] else "; ".join(findings)))
        gates.append((f"verify_bom {tool_input['update_id']}", clean["passed"], "; ".join(findings)[:80]))
    return clean, changes, gates
