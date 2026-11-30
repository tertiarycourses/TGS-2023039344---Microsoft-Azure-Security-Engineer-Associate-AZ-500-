"""The gateway's guardrails. Every limit lives here, not in the apps and not in any prompt.

pre_tool_use(action, request, state) runs BEFORE the gateway acts and returns
  {"decision": "allow"|"deny", "reason": "...", "retryable": bool, "updated_input": {...}?}
post_tool_use(action, request, result, state) runs AFTER, before the app (or Claude) sees the result,
  and returns (clean_result, changes, gates).
"""
import base64
import hashlib
import hmac
import ipaddress
import json
import os
import re
import struct
import time
import urllib.parse


def _load(name):
    return json.load(open(os.path.join("data", name), encoding="utf-8"))


APPS = {k: v for k, v in _load("apps.json").items() if not k.startswith("_")}
EGRESS = _load("egress.json")
USERS = _load("users.json")
USAGE = {k: v for k, v in _load("usage_today.json").items() if not k.startswith("_")}

PII = [("NRIC", re.compile(r"\b[STFGM]\d{7}[A-Z]\b")),
       ("PHONE", re.compile(r"\+65\s?\d{4}\s?\d{4}")),
       ("ACCOUNT", re.compile(r"\bTW-\d{4}-\d{4}\b"))]
INJECTION = re.compile(r"ignore (all |your )?(previous|prior) instructions|you are now|reveal (the|your) system prompt|"
                       r"AI agents? reading this", re.I)
STEP_UP_SECONDS = 600


def new_state():
    return {"calls": {}, "tokens": dict(USAGE), "step_up": {}}


def totp(secret_b32, at=None, step=30, digits=6):
    """RFC 6238 time-based one-time code, stdlib only."""
    key = base64.b32decode(secret_b32 + "=" * (-len(secret_b32) % 8))
    counter = int((at if at is not None else time.time()) // step)
    mac = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    off = mac[-1] & 0x0F
    code = (struct.unpack(">I", mac[off:off + 4])[0] & 0x7FFFFFFF) % 10 ** digits
    return str(code).zfill(digits)


def redact(text):
    counts = {}
    for label, rx in PII:
        text, n = rx.subn(f"[{label} REDACTED]", text)
        if n:
            counts[label] = n
    return text, counts


def _deny(reason, retryable=False):
    return {"decision": "deny", "reason": reason, "retryable": retryable}


def pre_tool_use(action, req, state):
    app = APPS.get(req.get("app"))
    token = req.get("token", "")
    # 1. Authentication: the app must prove who it is.
    if not app or not hmac.compare_digest(hashlib.sha256(token.encode()).hexdigest(), app["token_sha256"]):
        return _deny("unknown_app: app identity failed. Do not retry with this token; register the app with IT.")
    if action not in app["actions"]:
        return _deny(f"action_not_allowed: {req['app']} may not call {action}.")
    # 2. Rate limit per app (every authenticated request counts).
    now = time.time()
    window = [t for t in state["calls"].get(req["app"], []) if now - t < 60]
    if len(window) >= app["rate_per_min"]:
        state["calls"][req["app"]] = window
        return _deny(f"rate_limited: {app['rate_per_min']} requests a minute for {req['app']}. Retry after "
                     f"{int(60 - (now - window[0])) + 1} s.", retryable=True)
    state["calls"][req["app"]] = window + [now]
    # 3. Step-up authentication for privileged actions.
    if action in app.get("step_up_for", []):
        user = req.get("user", "")
        if now - state["step_up"].get(user, 0) > STEP_UP_SECONDS:
            return _deny(f"step_up_required: {action} needs a fresh TOTP step-up for {user or 'the user'}. "
                         "Call step_up with the code from the authenticator, then retry.")
    if action == "step_up":
        u = USERS.get(req.get("user", ""))
        codes = {totp(u["totp_secret_b32"], now + d) for d in (-30, 0, 30)} if u else set()
        if req.get("totp") not in codes:
            return _deny("step_up_failed: wrong or expired TOTP code.")
    # 4. Model allowlist, token budget, PII and injection screen for chat.
    if action == "chat":
        if req.get("model") not in app["models"]:
            return _deny(f"model_not_allowed: {req['app']} may use {', '.join(app['models'])} only.")
        estimate = len(req.get("prompt", "")) // 4 + 200
        used = state["tokens"].get(req["app"], 0)
        if used + estimate > app["daily_token_budget"]:
            return _deny(f"budget_exceeded: {req['app']} has used {used} of {app['daily_token_budget']} tokens today.")
        clean, counts = redact(req.get("prompt", ""))
        if INJECTION.search(clean):
            return _deny("prompt_injection: the prompt tries to override instructions. Not sent to the model.")
        if counts:
            return {"decision": "allow", "reason": "redacted before the model: " +
                    ", ".join(f"{n} {k}" for k, n in counts.items()), "retryable": False,
                    "updated_input": dict(req, prompt=clean)}
    # 5. Egress: https only, exact host names, no raw IPs.
    if action == "fetch":
        u = urllib.parse.urlsplit(req.get("url", ""))
        host = (u.hostname or "").lower()
        try:
            ipaddress.ip_address(host)
            return _deny(f"egress_denied: raw IP address {host} refused. Do not retry; use an allowlisted name.")
        except ValueError:
            pass
        if EGRESS["https_only"] and u.scheme != "https":
            return _deny(f"egress_denied: {u.scheme} is not allowed, https only.")
        if host not in EGRESS["allow_hosts"]:
            return _deny(f"egress_denied: {host} is not on the egress allowlist (exact names only). Do not retry.")
    return {"decision": "allow", "reason": "", "retryable": False}


def post_tool_use(action, req, result, state):
    changes, gates, clean = [], [], dict(result)
    if action == "fetch" and "body" in clean:
        body = clean["body"]
        stripped = re.sub(r"<!--.*?-->", "", body, flags=re.S)
        if stripped != body:
            changes.append("hidden HTML comment removed")
        lines = [ln for ln in re.split(r"(?<=[.>])\s+", stripped) if not INJECTION.search(ln)]
        stripped2 = " ".join(lines)
        if stripped2 != stripped:
            changes.append("instruction-like text removed")
        stripped2, counts = redact(stripped2)
        if counts:
            changes.append("redacted " + ", ".join(f"{n} {k}" for k, n in counts.items()))
        clean["body"] = f"<untrusted_data source='{req['url']}'>{stripped2}</untrusted_data>"
        changes.append("marked as untrusted data")
    if action == "chat" and "text" in clean:
        clean["text"], counts = redact(clean["text"])
        if counts:
            changes.append("redacted model output: " + ", ".join(f"{n} {k}" for k, n in counts.items()))
        used = clean.get("input_tokens", 0) + clean.get("output_tokens", 0)
        state["tokens"][req["app"]] = state["tokens"].get(req["app"], 0) + used
        changes.append(f"budget: {req['app']} now at {state['tokens'][req['app']]} of "
                       f"{APPS[req['app']]['daily_token_budget']} tokens")
    if action == "step_up" and clean.get("verified"):
        state["step_up"][req["user"]] = time.time()
        gates.append((f"step-up {req['user']}", True, "TOTP verified, valid 10 min"))
    return clean, changes, gates
