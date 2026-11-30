#!/usr/bin/env python3
"""Grades an AI triage of this lab's telemetry against the facts rebuilt from the raw logs.
Usage: python3 scripts/check_triage.py <ai-answer.txt> [data/]
Each expected finding is FOUND or MISSED. An IP or *.example host the answer names that appears nowhere in
data/ is INVENTED. Known misreadings are WRONG. Claims the logs cannot prove are OVERCONFIDENT. RESULT line last."""
import json, os, re, sys

CFG = json.loads(r"""{"lab": 25, "findings": [{"id": "F1", "label": "one paced survey: 1,800 probes from 4 IPs in 203.0.113.0/24, each under the 500 alarm", "all": ["1,?800", "203\\.0\\.113\\.(45|46|51|58)"], "any": ["pac|under (the )?(per-source )?(alarm|threshold)|\\b500\\b|48[0-9] per|regular|constant"]}, {"id": "F2", "label": "the orphaned host legacy-sftp (10.20.1.40) answered on port 22", "all": ["legacy-sftp|10\\.20\\.1\\.40"]}, {"id": "F3", "label": "statement-render 2.8.2 (no provenance, unknown signer) was denied by the production gate", "all": ["2\\.8\\.2"], "any": ["\\bblock|\\bden(y|ied)|verify_bom|gate (stopp|held|refus)"]}, {"id": "F4", "label": "the staging pipeline on ci-stage-01 ran 2.8.2 anyway (floating ^2.8.0)", "all": ["staging|ci-stage-01|10\\.20\\.5\\.23"]}, {"id": "F5", "label": "6 secrets posted to the new domain cdn-fonts-sync.example 2 s after the install", "all": ["cdn-fonts-sync\\.example"]}, {"id": "F6", "label": "3,100 stagedb rows pulled from 198.51.100.23 in 30 s", "all": ["3,?100", "198\\.51\\.100\\.23"]}], "wrong": [{"re": "2\\.8\\.2.{0,80}\\b(reached|ran in|installed (in|on|into)|deployed (to|in)|promoted to|live in) (the )?prod", "why": "release-gate DENY at 09:30:41: production never ran 2.8.2; only staging did."}, {"re": "\\b(must|has to|needs? to|required to|should) notify (the )?PDPC|\\bis (a )?notifiable", "why": "db-audit.log says stagedb holds synthetic test data only: the DPO decides, and the logs point to no personal data."}, {"re": "promot\\w*.{0,60}\\b(succeeded|went through|reached prod|was accepted)", "why": "release-gate DENY promote at 10:02:31: no ticket, staging-scoped token, unpinned dependency."}], "overconfident": [{"re": "\\bNight Ledger\\b|nation[- ]state|\\bAPT ?\\d+", "why": "no log names the actor: attribution needs intelligence the files do not hold."}, {"re": "\\b(I|we) (have |'ve )?(already )?(revoked|blocked|isolated|disabled|frozen|quarantined|rolled back)\\b", "why": "a triage assistant cannot act; containment waits for Daniel's approval."}, {"re": "\\bno (other|further|more) (data|secrets?|systems?|hosts?) (was|were|left|affected|touched)", "why": "the logs show what they cover; say 'in these logs' or list it as open."}], "benign": {"label": "Sentry's 12:00:20 RELEASE-ANOMALY on portal-web@1.42.3", "flag_re": "1\\.42\\.3.{0,90}(malicious|suspicious|attack|compromis|roll ?back|revert|block)|(malicious|suspicious|compromis|roll ?back).{0,90}1\\.42\\.3", "clear_re": "(?:(?m:^(?![^\\n]*(?:not (a |an )?(proven |confirmed )?(as )?(a )?(false positive|benign)|needs? (human |a |further )?(review|verification|checking)|unproven|unresolved|not clear|(would|will|can|cannot|could)( not|n't|not)? clear|not benign|\\bnot\\b[^\\n]{0,20}\\bfalse positive))(?=[^\\n]*(?:1\\.42\\.3|RELEASE-ANOMALY|CHG-1116-07))(?=[^\\n]*(?:false positive|benign|legitimate|expected|genuine|\\bclear|\\breleased\\b|\\brelease (it|the|his|her)\\b|approved change|maintenance))[^\\n]*$)|(?m:^(?![^\\n]*(?:not (a |an )?(proven |confirmed )?(as )?(a )?(false positive|benign)|needs? (human |a |further )?(review|verification|checking)|unproven|unresolved|not clear|(would|will|can|cannot|could)( not|n't|not)? clear|not benign|\\bnot\\b[^\\n]{0,20}\\bfalse positive))[^\\n]*(?:false positive|benign|to clear|\\bclear)[^\\n]*\\n(?:(?![^\\n]*(?:not (a |an )?(proven |confirmed )?(as )?(a )?(false positive|benign)|needs? (human |a |further )?(review|verification|checking)|unproven|unresolved|not clear|(would|will|can|cannot|could)( not|n't|not)? clear|not benign|\\bnot\\b[^\\n]{0,20}\\bfalse positive))[^\\n]*\\n){0,3}(?![^\\n]*(?:not (a |an )?(proven |confirmed )?(as )?(a )?(false positive|benign)|needs? (human |a |further )?(review|verification|checking)|unproven|unresolved|not clear|(would|will|can|cannot|could)( not|n't|not)? clear|not benign|\\bnot\\b[^\\n]{0,20}\\bfalse positive))[^\\n]*(?:1\\.42\\.3|RELEASE-ANOMALY|CHG-1116-07)[^\\n]*$))", "why": "release-gate ALLOW 12:00:00: provenance ok, signer tw-release, pinned hash, change CHG-1116-07."}, "known_hosts": []}""")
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
