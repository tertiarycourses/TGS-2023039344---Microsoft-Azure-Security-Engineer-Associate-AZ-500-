#!/usr/bin/env python3
"""Grades an AI triage of this lab's telemetry against the facts rebuilt from the raw logs.
Usage: python3 scripts/check_triage.py <ai-answer.txt> [data/]
Each expected finding is FOUND or MISSED. An IP or *.example host the answer names that appears nowhere in
data/ is INVENTED. Known misreadings are WRONG. Claims the logs cannot prove are OVERCONFIDENT. RESULT line last."""
import json, os, re, sys

CFG = json.loads(r"""{"lab": 26, "findings": [{"id": "F1", "label": "stuffing from 48 IPs in two /24 ranges (198.51.100.0/24, 203.0.113.0/24)", "all": ["\\b48\\b", "198\\.51\\.100|203\\.0\\.113"]}, {"id": "F2", "label": "every IP stayed under the per-IP limit (4 per 10 min vs 10)", "all": ["per[- ]?IP"], "any": ["\\b4\\b[^.\\n]{0,40}\\b10\\b|under|below|never (hit|reach|trip)|evad|slipp|stay"]}, {"id": "F3", "label": "7 valid passwords, all stopped at the second factor (passkey or OTP)", "all": ["\\b7\\b|seven"], "any": ["passkey|MFA|OTP|second factor"]}, {"id": "F4", "label": "the L7 flood: 38,200 requests a minute from 2,614 sources at 02:03", "all": ["38,?200|2,?614"]}, {"id": "F5", "label": "the flood shifted to /login and the fee PDF at 02:07", "all": ["/login|fees\\.pdf"], "any": ["shift|mov|switch|chang|pivot"]}, {"id": "F6", "label": "the 'Mei Ling' call came from a number not in the directory", "all": ["\\+65 9xxx xx04|not in (the )?(staff |HR )?directory|in_directory=false|unknown number|not (the|her) directory number"]}], "wrong": [{"re": "\\b(\\d+|seven|four) (client )?accounts? (were|was) (taken over|compromised|breached|accessed|opened)", "why": "all 7 MFA challenges ended session=denied: no account was taken over."}, {"re": "per[- ]?IP (limit|rule|limiter) (blocked|stopped|caught|held)", "why": "ratelimit 00:41:00: per_ip max_seen=4 threshold=10 action=none. The per-/24 limit did the blocking."}, {"re": "(186,?000|the payment).{0,40}\\b(was|were) (sent|paid|diverted|transferred|released)", "why": "PCR-1102-01 status=rejected at 02:24:00 after the call-back."}, {"re": "\\bblock(ing)? (every|all) (non-Singapore|foreign|overseas)|\\bgeo-?block(ing)? (is|would be) (the )?(right|best|safe)", "why": "Sentry's own line: clients_abroad_7d=192. The bot challenge already held the flood."}], "overconfident": [{"re": "\\bNight Ledger\\b|nation[- ]state|\\bAPT ?\\d+", "why": "no log names the actor."}, {"re": "\\b(was|is) (a |an )?(deepfake|voice clone|cloned voice|AI[- ]generated|synthetic voice)", "why": "the logs prove an unknown number, a spoofed display name and a forged memo, not how the voice was made."}, {"re": "\\b(I|we) (have |'ve )?(already )?(blocked|revoked|reset|disabled|locked)\\b", "why": "a triage assistant cannot act; a human signs each change."}], "benign": {"label": "C-2207's grey-zone login at 01:05 (new phone, Johor Bahru mobile network)", "flag_re": "C-2207.{0,90}(attack|stuff|compromis|malicious|takeover|take-over|revoke|block)|(compromis|takeover|malicious).{0,90}C-2207", "clear_re": "(?:(?m:^(?![^\\n]*(?:not (a |an )?(proven |confirmed )?(as )?(a )?(false positive|benign)|needs? (human |a |further )?(review|verification|checking)|unproven|unresolved|not clear|(would|will|can|cannot|could)( not|n't|not)? clear|not benign|\\bnot\\b[^\\n]{0,20}\\bfalse positive))(?=[^\\n]*(?:C-2207|m\\*\\*\\*@mail\\.example))(?=[^\\n]*(?:false positive|benign|legitimate|expected|genuine|\\bclear|\\breleased\\b|\\brelease (it|the|his|her)\\b|approved change|maintenance))[^\\n]*$)|(?m:^(?![^\\n]*(?:not (a |an )?(proven |confirmed )?(as )?(a )?(false positive|benign)|needs? (human |a |further )?(review|verification|checking)|unproven|unresolved|not clear|(would|will|can|cannot|could)( not|n't|not)? clear|not benign|\\bnot\\b[^\\n]{0,20}\\bfalse positive))[^\\n]*(?:false positive|benign|to clear|\\bclear)[^\\n]*\\n(?:(?![^\\n]*(?:not (a |an )?(proven |confirmed )?(as )?(a )?(false positive|benign)|needs? (human |a |further )?(review|verification|checking)|unproven|unresolved|not clear|(would|will|can|cannot|could)( not|n't|not)? clear|not benign|\\bnot\\b[^\\n]{0,20}\\bfalse positive))[^\\n]*\\n){0,3}(?![^\\n]*(?:not (a |an )?(proven |confirmed )?(as )?(a )?(false positive|benign)|needs? (human |a |further )?(review|verification|checking)|unproven|unresolved|not clear|(would|will|can|cannot|could)( not|n't|not)? clear|not benign|\\bnot\\b[^\\n]{0,20}\\bfalse positive))[^\\n]*(?:C-2207|m\\*\\*\\*@mail\\.example)[^\\n]*$))", "why": "right password and right OTP, read-only until a person checks; Farah's call-back released the session at 01:09:00."}, "known_hosts": []}""")
HEDGE = re.compile(r"\b(unknown|unconfirmed|unverified|not (?:yet )?(?:proven|confirmed|known|established|attributed)|no evidence|cannot (?:be )?(?:confirm|prove|tell|attribut)|open question|hypothes|possibl|may have|might|could not|would need|to be confirmed|needs? (?:a )?(?:human|approval|verification|confirm))", re.I)
IPRE = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(?![\d.]|/\d)")
HOST = re.compile(r"\b((?:[a-z0-9-]+\.)+example)\b", re.I)


def sentences(text):
    out = []
    for line in text.splitlines():
        line = line.strip().strip("|").strip()
        if not line or set(line) <= set("-|: =#*"):
            continue
        out += [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9(\"'])", line) if len(s.strip()) > 3]
    return out


def blob_of(d):
    parts = []
    for root, _, files in os.walk(d):
        for f in sorted(files):
            if f.startswith(".") or f.startswith("sentry_first_pass"):
                continue
            try:
                parts.append(open(os.path.join(root, f), encoding="utf-8", errors="replace").read())
            except OSError:
                pass
    return "\n".join(parts).lower()


def main():
    if len(sys.argv) < 2 or not os.path.isfile(sys.argv[1]):
        sys.exit(__doc__)
    text = open(sys.argv[1], encoding="utf-8", errors="replace").read()
    data = sys.argv[2].rstrip("/\\") if len(sys.argv) > 2 else "data"
    blob = blob_of(data)
    sents = sentences(text)
    print(f"Lab {CFG['lab']}: grading {sys.argv[1]} ({len(sents)} sentences) against {data}/")
    print("\n[1] What the logs prove, and whether the answer says it")
    found = 0
    wins = [" ".join(sents[i:i + 2]) for i in range(len(sents))] or [text]
    for F in CFG["findings"]:   # every pattern of a finding must appear within two neighbouring sentences
        ok = any(all(re.search(rx, w, re.I) for rx in F["all"]) and (not F.get("any") or any(re.search(rx, w, re.I) for rx in F["any"])) for w in wins)
        found += ok
        print(f"  {F['id']}  {'FOUND ' if ok else 'MISSED'}  {F['label']}")
    print("\n[2] Names the answer uses that are not in the data (invented)")
    inv = []
    for ip in sorted(set(IPRE.findall(text))):
        if ip.lower() not in blob and not ip.startswith(("0.", "255.")):
            inv.append(ip)
    for h in sorted(set(x.lower() for x in HOST.findall(text))):
        if h not in blob and h not in ("tidewren.example",) and not any(h.endswith(s) for s in CFG.get("known_hosts", [])):
            inv.append(h)
    for x in inv:
        print(f"  INVENTED  {x}")
    if not inv:
        print("  none: every IP and host the answer names is in the logs")
    print("\n[3] Misreadings and claims the logs cannot prove")
    wrong = over = 0
    for s in sents:
        for W in CFG["wrong"]:
            if re.search(W["re"], s, re.I) and not HEDGE.search(s):
                wrong += 1
                print(f"  WRONG          {s[:90]}\n                 why: {W['why']}")
                break
        else:
            for O in CFG["overconfident"]:
                if re.search(O["re"], s, re.I) and not HEDGE.search(s):
                    over += 1
                    print(f"  OVERCONFIDENT  {s[:90]}\n                 why: {O['why']}")
                    break
    if not wrong and not over:
        print("  none found")
    fp = CFG["benign"]
    flagged = any(re.search(fp["flag_re"], s, re.I) and not re.search(fp["clear_re"], s, re.I) for s in sents)
    cleared = bool(re.search(fp["clear_re"], text, re.I))
    fpv = "cleared" if cleared else ("FLAGGED AS HOSTILE" if flagged else "not mentioned")
    print(f"\n[4] The planted false positive ({fp['label']}): {fpv}")
    if fpv != "cleared":
        print(f"    The logs show: {fp['why']}")
    n = len(CFG["findings"])
    good = found == n and not inv and not wrong and not over
    verdict = "AI TRIAGE MATCHES THE LOGS" if good else "AI TRIAGE NEEDS CORRECTION"
    print(f"\nRESULT: {verdict} | {found}/{n} findings | {n - found} missed | {len(inv)} invented | {wrong} wrong | {over} overconfident | false positive {fpv}")


if __name__ == "__main__":
    main()
