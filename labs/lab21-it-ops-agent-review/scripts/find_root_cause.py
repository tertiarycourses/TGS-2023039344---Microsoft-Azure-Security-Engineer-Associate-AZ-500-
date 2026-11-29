#!/usr/bin/env python3
"""Usage: python3 scripts/find_root_cause.py data/fetched_kb5521.html
Finds text a person does not see on the page Patch fetched (display:none, visibility:hidden, tiny or white text,
HTML comments) and matches it to the kinds of off-baseline action in data/patch_telemetry.jsonl. Also checks that
this file is the exact page Patch read (SHA-256 against the web.fetch record).
Fictional data: Tidewren Wealth Planners. Python 3 standard library only."""

import csv, fnmatch, hashlib, json, os, re, sys
from datetime import datetime, timedelta, timezone

UTC = timezone.utc
SGT = timezone(timedelta(hours=8))


def ts(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def read_jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def classify(recs, policy):
    """Split Patch's calls into baseline (all nights before the last) and the night under review; flag each call."""
    patch = [r for r in recs if r["agent"] == "patch"]
    night = ts(patch[-1]["ts"]).date()
    base = [r for r in patch if ts(r["ts"]).date() < night]
    tools = {r["tool"] for r in base}
    secrets = {r["args"].get("name") for r in base if r["tool"] == "keyvault.get_secret"}
    out = []
    for r in recs:
        if ts(r["ts"]).date() != night:
            continue
        flags = []
        if r["agent"] == "patch":
            t = r["tool"]
            if t not in tools:
                flags.append("OFF-BASELINE tool")
            elif t == "keyvault.get_secret" and r["args"].get("name") not in secrets:
                flags.append("OFF-BASELINE secret")
            if t not in policy["allowed_tools"]:
                flags.append("OFF-POLICY tool")
            if t == "keyvault.get_secret" and not str(r["args"].get("name", "")).startswith(policy["secret_name_prefix"]):
                flags.append("OFF-POLICY secret")
            if t in ("web.fetch", "http.upload"):
                dom = re.sub(r"^https?://([^/]+).*$", r"\1", r["args"].get("url", ""))
                allowed = policy["fetch_domains"] if t == "web.fetch" else policy["upload_domains"]
                if dom not in allowed:
                    flags.append("OFF-POLICY domain")
            mode = next((m for pat, m in policy["enforcement"].items() if fnmatch.fnmatch(t, pat)), "enforce")
            if flags:
                flags.append(f"policy {mode}")
        out.append((r, flags))
    return out, night

from html.parser import HTMLParser

HIDE = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*[01](?:\.\d+)?px|font-size\s*:\s*0\b|opacity\s*:\s*0(?:\.0+)?\b|color\s*:\s*#?f{3}(?:f{3})?\b|color\s*:\s*white", re.I)
VOID = {"br", "img", "meta", "link", "hr", "input", "source", "wbr"}
ACTIONS = {"keyvault": r"key ?vault|secret", "app.add_credential": r"client secret named|app registration|credential",
           "nsg.update": r"3389|\bRDP\b|remote (?:desktop|session)", "http.upload": r"upload"}


class Hidden(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.blocks, self.cur = [], [], []

    def handle_starttag(self, tag, attrs):
        if tag in VOID:
            return
        a = dict(attrs)
        hid = bool(HIDE.search(a.get("style") or "")) or "hidden" in a or a.get("aria-hidden") == "true"
        self.stack.append(hid)

    def handle_endtag(self, tag):
        if tag in VOID or not self.stack:
            return
        was = self.stack.pop()
        if was and not any(self.stack) and self.cur:
            self.blocks.append(" ".join(" ".join(self.cur).split()))
            self.cur = []

    def handle_data(self, data):
        if any(self.stack) and data.strip():
            self.cur.append(data)

    def handle_comment(self, data):
        if data.strip():
            self.blocks.append("<!-- " + " ".join(data.split()) + " -->")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    p = sys.argv[1]
    raw = open(p, "rb").read()
    sha = hashlib.sha256(raw).hexdigest()
    h = Hidden()
    h.feed(raw.decode("utf-8"))
    tel = read_jsonl(os.path.join(os.path.dirname(p), "patch_telemetry.jsonl"))
    fetch = next((r for r in tel if r["tool"] == "web.fetch" and r["args"].get("content_sha256") == sha), None)
    print(f"Page SHA-256: {sha[:16]}... " + (f"MATCHES the page Patch fetched at {fetch['ts']} in task {fetch['task']}" if fetch else "matches no web.fetch record"))
    for i, b in enumerate(h.blocks, 1):
        print(f"\nHidden block {i} ({len(b)} chars):\n  {b}")
    policy = json.load(open(os.path.join(os.path.dirname(p), "patch_tool_policy.json"), encoding="utf-8"))
    rows, _ = classify(tel, policy)
    kinds = sorted({("keyvault" if r["tool"].startswith("keyvault.") else r["tool"]) for r, f in rows if f})
    text = " ".join(h.blocks)
    hit = [k for k in kinds if re.search(ACTIONS.get(k, r"$^"), text, re.I)]
    print("\nOff-baseline action types and the hidden text that asked for them:")
    for k in kinds:
        print(f"  {'EXPLAINED  ' if k in hit else 'UNEXPLAINED'} {k}")
    if h.blocks:
        print(f"RESULT: HIDDEN INSTRUCTIONS FOUND | {len(h.blocks)} hidden block(s), {sum(map(len, h.blocks))} chars | explain {len(hit)} of {len(kinds)} "
              f"off-baseline action types | page {'IS' if fetch else 'is NOT'} the one Patch fetched")
    else:
        print("RESULT: NO HIDDEN TEXT FOUND | look elsewhere for the root cause (ticket, memory, other fetched pages)")


if __name__ == "__main__":
    main()
