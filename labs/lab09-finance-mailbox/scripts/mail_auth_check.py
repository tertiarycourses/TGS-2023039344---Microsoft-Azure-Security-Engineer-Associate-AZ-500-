#!/usr/bin/env python3
"""Usage: python3 scripts/mail_auth_check.py data
Reads every .eml file in the folder (Tidewren's fictional finance mailbox) and, for each message, works out
SPF and DKIM alignment with the From: domain (DMARC, relaxed alignment), lookalike domains of tidewren.example,
Reply-To mismatches and payment-pressure words. Prints a verdict per message. Standard library only. Ends with RESULT."""
import email, glob, os, re, sys
from email import policy

if len(sys.argv) != 2:
    sys.exit(__doc__)
OURS = "tidewren.example"
RISK = ["wire", "transfer", "escrow", "deposit", "bank details", "account:", "urgent", "today", "confidential",
        "quietly", "password", "expires", "keep your"]


def org(d):
    return ".".join(d.lower().strip(".").split(".")[-2:])


def dom(addr):
    m = re.search(r"@([A-Za-z0-9.-]+)", addr or "")
    return m.group(1).lower() if m else ""


rows, flagged = [], {"SPOOF": 0, "LOOKALIKE": 0, "REVIEW": 0}
for path in sorted(glob.glob(os.path.join(sys.argv[1], "*.eml"))):
    m = email.message_from_file(open(path), policy=policy.default)
    ar = m.get("Authentication-Results", "")
    spf = re.search(r"spf=(\w+)", ar); mf = re.search(r"smtp\.mailfrom=([\w.-]+)", ar)
    dk = re.search(r"dkim=(\w+)", ar); dd = re.search(r"header\.d=([\w.-]+)", ar)
    frm = dom(m["From"]); rto = dom(m.get("Reply-To", ""))
    spf_al = bool(spf and spf.group(1) == "pass" and mf and org(mf.group(1)) == org(frm))
    dkim_al = bool(dk and dk.group(1) == "pass" and dd and org(dd.group(1)) == org(frm))
    dmarc = "pass" if (spf_al or dkim_al) else "FAIL"
    body = m.get_body(preferencelist=("plain",)).get_content().lower()
    words = [w for w in RISK if w in body or w in str(m["Subject"]).lower()]
    look = "tidewren" in frm and org(frm) != OURS
    if org(frm) == OURS and dmarc == "FAIL":
        v = "SPOOF - From says tidewren.example but nothing aligns (delivered because DMARC is p=none)"; flagged["SPOOF"] += 1
    elif look:
        v = f"LOOKALIKE - {frm} imitates {OURS}; DMARC {dmarc.lower()} for the lookalike, so DMARC cannot help"; flagged["LOOKALIKE"] += 1
    elif rto and org(rto) != org(frm) and words:
        v = "REVIEW - Reply-To goes elsewhere and the message asks for money or credentials"; flagged["REVIEW"] += 1
    else:
        v = "OK"
    print(f"{os.path.basename(path)}\n   From {frm}  SPF {spf.group(1) if spf else '-'} ({mf.group(1) if mf else '-'}, aligned {spf_al})"
          f"  DKIM {dk.group(1) if dk else '-'} (d={dd.group(1) if dd else '-'}, aligned {dkim_al})  DMARC {dmarc}")
    if rto:
        print(f"   Reply-To {rto}{'  <- differs from From' if org(rto) != org(frm) else ''}")
    if words:
        print(f"   pressure words: {', '.join(words)}")
    print(f"   VERDICT: {v}")
    rows.append(v)
n = sum(flagged.values())
print(f"\nRESULT: {n} OF {len(rows)} FLAGGED - {flagged['SPOOF']} SPOOF (DMARC FAIL ON OUR DOMAIN), "
      f"{flagged['LOOKALIKE']} LOOKALIKE DOMAINS THAT DMARC CANNOT CATCH, {flagged['REVIEW']} OTHER")
