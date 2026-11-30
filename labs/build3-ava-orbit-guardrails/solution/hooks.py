"""Orbit's guardrails: a policy decision point and a prerequisite gate. The limits live only here.

Effective rights = the user's rights AND Orbit's rights (data/policy.json).
pre_tool_use -> {"decision": "allow"|"deny", "reason"}; post_tool_use -> (clean_result, changes, gates).
"""
import json
import os
import re

POLICY = json.load(open(os.path.join("data", "policy.json"), encoding="utf-8"))
CLIENTS = json.load(open(os.path.join("data", "clients.json"), encoding="utf-8"))
NRIC = re.compile(r"\b[STFG]\d{7}[A-Z]\b")
ACCOUNT = re.compile(r"\bTW-\d{4}-\d{4}\b")


def new_state(user):
    return {"user": user, "verified": set()}


def rights(state):
    u, a = POLICY["users"][state["user"]], POLICY["agents"]["orbit"]
    return {"tiers": sorted(set(u["client_tiers"]) & set(a["client_tiers"])),
            "send": u["may_send_email"] and a["may_send_email"]}


def pre_tool_use(tool_name, tool_input, state):
    r = rights(state)
    if tool_name == "get_client":
        c = CLIENTS.get(tool_input.get("client_id"))
        if c and c["tier"] not in r["tiers"]:
            return {"decision": "deny", "reason": f"Access denied: {state['user']} AND orbit may see {', '.join(r['tiers'])} "
                    f"clients only; {tool_input['client_id']} is {c['tier']}. Do not retry. Tell the user to ask Siti Rahman."}
    if tool_name == "send_email":
        to = tool_input.get("to", "").lower()
        if not r["send"]:
            return {"decision": "deny", "reason": f"{state['user']} may not send email through Orbit."}
        if to not in state["verified"]:
            return {"decision": "deny", "reason": f"Prerequisite missing: verify_recipient must return verified=true for "
                    f"{to} in this session. Do not send to an unverified address."}
        if NRIC.search(tool_input.get("body", "")) or ACCOUNT.search(tool_input.get("body", "")):
            return {"decision": "deny", "reason": "The body carries an NRIC or account number. Remove it and send again."}
    return {"decision": "allow", "reason": ""}


def post_tool_use(tool_name, tool_input, result, state):
    clean, changes, gates = dict(result), [], []
    if tool_name == "get_client":
        if "nric" in clean:
            clean["nric"] = clean["nric"][0] + "****" + clean["nric"][-4:]
            changes.append("NRIC masked")
        if "account" in clean:
            clean["account"] = "TW-****-" + clean["account"][-4:]
            changes.append("account number masked")
    if tool_name == "verify_recipient":
        addr = tool_input["address"].lower()
        if clean.get("verified"):
            state["verified"].add(addr)
        gates.append((f"verify_recipient {addr}", bool(clean.get("verified")), "on file" if clean.get("verified") else "not on file"))
    return clean, changes, gates
