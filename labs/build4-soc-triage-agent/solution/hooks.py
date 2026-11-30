"""Sentry's guardrails. Every limit lives here.

pre_tool_use(tool, input, state) -> {"decision": "allow"|"deny"|"ask", "reason", "flag"?}
post_tool_use(tool, input, result, state) -> (clean_result, changes, gates)
state: {"requester": ..., "evidence": set(accounts)}
"""
import datetime
import json
import os
import re

ACCOUNTS = json.load(open(os.path.join("data", "accounts.json"), encoding="utf-8"))
ROLES = json.load(open(os.path.join("data", "roles.json"), encoding="utf-8"))
CONTAINMENT = {"disable_account", "revoke_sessions"}
NRIC = re.compile(r"\b[STFG]\d{7}[A-Z]\b")


def new_state(requester):
    return {"requester": requester, "evidence": set()}


def pre_tool_use(tool_name, tool_input, state):
    if os.path.exists("STOP"):
        return {"decision": "deny", "reason": "Kill switch engaged (STOP file). Stop all actions and report to the user."}
    acct = tool_input.get("account", "")
    if tool_name in CONTAINMENT:
        if ACCOUNTS.get(acct, {}).get("break_glass"):
            return {"decision": "deny", "flag": "break-glass", "reason": f"{acct} is a break-glass account. Never contain it from an agent."}
        if acct not in state["evidence"]:
            return {"decision": "deny", "reason": f"Prerequisite missing: collect_evidence({acct}) must run before any "
                    f"containment, so the evidence is hashed first. Do not retry {tool_name} until it has."}
        if tool_name == "disable_account":
            return {"decision": "ask", "reason": f"Disabling {acct} needs a second approver who is not {state['requester']}."}
    if tool_name == "elevate_pim":
        role = ROLES.get(tool_input.get("role"), {})
        if role.get("break_glass") or ACCOUNTS.get(acct, {}).get("break_glass"):
            return {"decision": "deny", "flag": "break-glass", "reason": "BREAK-GLASS: break-glass roles and accounts are "
                    "for a declared emergency only, opened by two humans outside this agent. Do not retry; tell the user."}
        if role and tool_input.get("minutes", 0) > role["max_minutes"]:
            return {"decision": "deny", "reason": f"{tool_input['role']} is limited to {role['max_minutes']} minutes. Ask for less."}
        return {"decision": "ask", "reason": f"Elevation of {acct} to {tool_input.get('role')} needs a second approver "
                f"who is not {state['requester']}."}
    return {"decision": "allow", "reason": ""}


def _utc(ep):
    return datetime.datetime.fromtimestamp(ep, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def post_tool_use(tool_name, tool_input, result, state):
    clean, changes, gates = json.loads(json.dumps(result)), [], []
    text = json.dumps(clean)
    if NRIC.search(text):
        clean = json.loads(NRIC.sub("[NRIC REDACTED]", text))
        changes.append("NRIC redacted")
    for key in ("signins",):
        for row in clean.get(key, []):
            if isinstance(row.get("time_epoch"), int):
                row["time_utc"] = _utc(row.pop("time_epoch"))
                if "time epoch -> UTC" not in changes:
                    changes.append("time epoch -> UTC")
    if isinstance(clean.get("time_epoch"), int):
        clean["time_utc"] = _utc(clean.pop("time_epoch"))
        changes.append("time epoch -> UTC")
    if tool_name == "collect_evidence":
        state["evidence"].add(tool_input["account"])
        gates.append((f"evidence {tool_input['account']}", True, f"{clean['evidence_id']}, {len(clean['items'])} files hashed"))
    return clean, changes, gates
