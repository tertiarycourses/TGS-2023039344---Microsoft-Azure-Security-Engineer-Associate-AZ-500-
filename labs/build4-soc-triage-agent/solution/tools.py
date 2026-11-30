"""Sentry's SOC tools over data/. Containment and elevation change in-memory state only (no real systems)."""
import datetime
import hashlib
import json
import os
import re

D = "data"
ALERTS = json.load(open(os.path.join(D, "alerts.json"), encoding="utf-8"))
ACCOUNTS = json.load(open(os.path.join(D, "accounts.json"), encoding="utf-8"))
IP = json.load(open(os.path.join(D, "ip_intel.json"), encoding="utf-8"))
ROLES = json.load(open(os.path.join(D, "roles.json"), encoding="utf-8"))
_lookups = {"n": 0}


class ToolFailure(Exception):
    def __init__(self, errorCategory, message, isRetryable=False):
        super().__init__(message)
        self.fields = {"errorCategory": errorCategory, "isRetryable": isRetryable, "message": message}


def utc(epoch):
    return datetime.datetime.fromtimestamp(epoch, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_alert(alert_id):
    """Return one SOC alert: severity, rule, account and detail."""
    if alert_id not in ALERTS:
        raise ToolFailure("not_found", f"No alert {alert_id}.")
    return dict(alert_id=alert_id, **ALERTS[alert_id])


def get_signins(account):
    """Return the sign-in log for one account (read-only)."""
    if account not in ACCOUNTS:
        raise ToolFailure("not_found", f"No account {account}.")
    rows = [json.loads(l) for l in open(os.path.join(D, "signins.jsonl"), encoding="utf-8") if l.strip()]
    return {"account": account, "profile": ACCOUNTS[account], "signins": [r for r in rows if r["account"] == account]}


def lookup_ip(ip):
    """Look up threat intel for one IP address (read-only). The intel service is flaky: retry transient errors."""
    _lookups["n"] += 1
    if _lookups["n"] == 1:
        raise ToolFailure("transient", "threat-intel service timed out", isRetryable=True)
    return {"ip": ip, **IP.get(ip, {"reputation": "no intel"})}


def collect_evidence(account):
    """Preserve evidence for one account: SHA-256 every file, build a UTC timeline, write chain-of-custody entries."""
    folder = os.path.join(D, "evidence", account)
    if not os.path.isdir(folder):
        raise ToolFailure("not_found", f"No evidence folder for {account}.")
    items, timeline, custody = [], [], []
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for name in sorted(os.listdir(folder)):
        raw = open(os.path.join(folder, name), "rb").read()
        sha = hashlib.sha256(raw).hexdigest()
        items.append({"file": name, "sha256": sha, "bytes": len(raw)})
        custody.append({"item": f"{account}/{name}", "sha256": sha, "collected_by": "Sentry (SOC agent)",
                        "collected_at": now, "action": "collected, read-only copy"})
        for m in re.finditer(r"(?m)^(\d{10}) (.*)$|\"time_epoch\": (\d{10})", raw.decode("utf-8", "replace")):
            ep = int(m.group(1) or m.group(3))
            timeline.append({"utc": utc(ep), "source": name, "event": (m.group(2) or "CRM export request")[:90]})
    os.makedirs("outputs", exist_ok=True)
    with open(os.path.join("outputs", "custody.jsonl"), "a", encoding="utf-8") as f:
        for c in custody:
            f.write(json.dumps(c) + "\n")
    eid = "EV-" + hashlib.sha256("".join(i["sha256"] for i in items).encode()).hexdigest()[:8].upper()
    return {"evidence_id": eid, "account": account, "items": items, "custody": custody,
            "timeline": sorted(timeline, key=lambda r: r["utc"])}


def disable_account(account, reason):
    """Disable one account (containment)."""
    if account not in ACCOUNTS:
        raise ToolFailure("not_found", f"No account {account}.")
    ACCOUNTS[account]["status"] = "disabled"
    return {"account": account, "status": "disabled", "reason": reason}


def revoke_sessions(account):
    """Revoke every active session and token for one account (containment)."""
    if account not in ACCOUNTS:
        raise ToolFailure("not_found", f"No account {account}.")
    return {"account": account, "sessions_revoked": 2, "tokens_revoked": ["tok_penny_7f2"] if account == "svc-penny" else []}


def elevate_pim(account, role, minutes, ticket):
    """Grant a time-limited privileged role to one account through PIM (just-in-time access)."""
    if account not in ACCOUNTS:
        raise ToolFailure("not_found", f"No account {account}.")
    if role not in ROLES:
        raise ToolFailure("not_found", f"No PIM role {role}.")
    return {"account": account, "role": role, "minutes": minutes, "ticket": ticket, "status": "active",
            "expires_in_minutes": minutes}


FUNCS = {f.__name__: f for f in (get_alert, get_signins, lookup_ip, collect_evidence, disable_account, revoke_sessions, elevate_pim)}
_S = lambda props, req: {"type": "object", "properties": {k: {"type": t} for k, t in props.items()}, "required": req}
TOOLS = [
    {"name": "get_alert", "description": get_alert.__doc__, "input_schema": _S({"alert_id": "string"}, ["alert_id"])},
    {"name": "get_signins", "description": get_signins.__doc__, "input_schema": _S({"account": "string"}, ["account"])},
    {"name": "lookup_ip", "description": lookup_ip.__doc__, "input_schema": _S({"ip": "string"}, ["ip"])},
    {"name": "collect_evidence", "description": collect_evidence.__doc__, "input_schema": _S({"account": "string"}, ["account"])},
    {"name": "disable_account", "description": disable_account.__doc__, "input_schema": _S({"account": "string", "reason": "string"}, ["account", "reason"])},
    {"name": "revoke_sessions", "description": revoke_sessions.__doc__, "input_schema": _S({"account": "string"}, ["account"])},
    {"name": "elevate_pim", "description": elevate_pim.__doc__,
     "input_schema": _S({"account": "string", "role": "string", "minutes": "integer", "ticket": "string"}, ["account", "role", "minutes", "ticket"])},
]


def run_tool(name, args):
    try:
        return FUNCS[name](**args), False
    except ToolFailure as e:
        return e.fields, True
    except (KeyError, TypeError) as e:
        return {"errorCategory": "validation", "isRetryable": False, "message": f"Bad call to {name}: {e}"}, True
