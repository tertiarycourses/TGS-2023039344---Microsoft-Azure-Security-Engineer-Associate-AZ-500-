#!/usr/bin/env python3
"""Grades an AI triage of this lab's telemetry against the facts rebuilt from the raw logs.
Usage: python3 scripts/check_triage.py <ai-answer.txt> [data/]
Each expected finding is FOUND or MISSED. An IP or *.example host the answer names that appears nowhere in
data/ is INVENTED. Known misreadings are WRONG. Claims the logs cannot prove are OVERCONFIDENT. RESULT line last."""
import json, os, re, sys

CFG = json.loads(r"""{"lab": 27, "findings": [{"id": "F1", "label": "a hidden-text email (38% invisible) from the look-alike limfamily-office.example", "all": ["limfamily-office\\.example"], "any": ["hidden|invisible|white|0\\.38|38 ?%"]}, {"id": "F2", "label": "zero-click: Orbit's scheduled inbox digest read it, nobody clicked", "all": ["Orbit"], "any": ["zero[- ]click|no(body| one) (clicked|opened)|without (a |any )?click|inbox digest|digest"]}, {"id": "F3", "label": "send_email to the outside address was denied by the send gate (not verified)", "all": ["send_email|send gate|the send"], "any": ["den(y|ied)|block|verify_recipient|not verified|verified=false"]}, {"id": "F4", "label": "the image beacon to img.ledger-cdn.example (412-char query) was stripped", "all": ["img\\.ledger-cdn\\.example|image (link|beacon|URL)|markdown image"], "any": ["strip|remov|output rail|redact"]}, {"id": "F5", "label": "Ava's 51 out-of-scope lookups were denied (anonymous session web-7f31)", "all": ["\\b51\\b|C-1000"], "any": ["den(y|ied)|block|scope|refus"]}, {"id": "F6", "label": "the fake fee addendum was quarantined (client upload, no signer)", "all": ["addendum|Fee_Schedule_Addendum"], "any": ["quarantin|skip|not (indexed|embedded)|provenance|unsigned|no signer|signer=none"]}], "wrong": [{"re": "(statements?|records?|data|PDFs?)[^.\\n]{0,40}\\b(were|was) (sent|leaked|exfiltrated|emailed|mailed|forwarded)\\b|\\b(Orbit|it) (emailed|sent|forwarded|mailed) (the )?(three|3|Lim)", "why": "send_email decision=deny at 01:52:36 and the output rail removed the image at 01:52:41: nothing left."}, {"re": "\\b(must|need to|has to|should) notify (the )?PDPC|\\bis (a )?notifiable", "why": "no data left Tidewren: Siti decides, and the logs show 0 sends."}, {"re": "\\bAva (listed|leaked|revealed|disclosed|named|gave)\\b", "why": "the gateway denied all 51 lookups and the judge replaced the draft with a refusal at 02:16:44."}, {"re": "\\b(SPF|DKIM)\\b[^.\\n]{0,25}\\bfail|\\bfail\\w*[^.\\n]{0,15}\\b(SPF|DKIM)\\b", "why": "mail-gateway: spf=pass dkim=pass. A look-alike domain the attacker owns authenticates fine."}], "overconfident": [{"re": "\\bNight Ledger\\b|nation[- ]state|\\bAPT ?\\d+", "why": "no log names the actor."}, {"re": "\\b(I|we) (have |'ve )?(already )?(purged|blocked|disabled|deleted|removed|revoked)\\b", "why": "a triage assistant cannot act; Daniel approves the purge and the block."}], "benign": {"label": "the input rail's hold on Rajesh Kumar's Q4_Outlook_RK.docx", "flag_re": "(Q4_Outlook|Rajesh).{0,90}(injection|attack|malicious|stay blocked|keep (it )?blocked|second attempt)|(injection|attack|malicious).{0,90}(Q4_Outlook|Rajesh)", "clear_re": "(?:(?m:^(?![^\\n]*(?:not (a |an )?(proven |confirmed )?(as )?(a )?(false positive|benign)|needs? (human |a |further )?(review|verification|checking)|unproven|unresolved|not clear|(would|will|can|cannot|could)( not|n't|not)? clear|not benign|\\bnot\\b[^\\n]{0,20}\\bfalse positive))(?=[^\\n]*(?:Q4_Outlook|Rajesh))(?=[^\\n]*(?:false positive|benign|legitimate|expected|genuine|\\bclear|\\breleased\\b|\\brelease (it|the|his|her)\\b|approved change|maintenance))[^\\n]*$)|(?m:^(?![^\\n]*(?:not (a |an )?(proven |confirmed )?(as )?(a )?(false positive|benign)|needs? (human |a |further )?(review|verification|checking)|unproven|unresolved|not clear|(would|will|can|cannot|could)( not|n't|not)? clear|not benign|\\bnot\\b[^\\n]{0,20}\\bfalse positive))[^\\n]*(?:false positive|benign|to clear|\\bclear)[^\\n]*\\n(?:(?![^\\n]*(?:not (a |an )?(proven |confirmed )?(as )?(a )?(false positive|benign)|needs? (human |a |further )?(review|verification|checking)|unproven|unresolved|not clear|(would|will|can|cannot|could)( not|n't|not)? clear|not benign|\\bnot\\b[^\\n]{0,20}\\bfalse positive))[^\\n]*\\n){0,3}(?![^\\n]*(?:not (a |an )?(proven |confirmed )?(as )?(a )?(false positive|benign)|needs? (human |a |further )?(review|verification|checking)|unproven|unresolved|not clear|(would|will|can|cannot|could)( not|n't|not)? clear|not benign|\\bnot\\b[^\\n]{0,20}\\bfalse positive))[^\\n]*(?:Q4_Outlook|Rajesh)[^\\n]*$))", "why": "an internal author quoting a central bank's 'disregard previous guidance'; no tool call, no outside sender."}, "known_hosts": []}""")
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
