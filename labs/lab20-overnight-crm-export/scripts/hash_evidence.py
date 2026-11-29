#!/usr/bin/env python3
"""Usage: python3 scripts/hash_evidence.py data/ [--verify]
Chain of custody for case IR-2026-031. First run: writes outputs/evidence_manifest.csv with the SHA-256 and size
of every file in data/, and starts outputs/custody_log.csv. Later runs (or --verify): re-hash and compare.
A changed file prints TAMPERED: in a real case you stop, record it, and tell the IR lead.
Fictional data: Tidewren Wealth Planners. Python 3 standard library only."""
import csv, getpass, hashlib, os, sys
from datetime import datetime, timezone

CASE = "IR-2026-031"
MAN = os.path.join("outputs", "evidence_manifest.csv")
LOG = os.path.join("outputs", "custody_log.csv")


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(65536), b""):
            h.update(b)
    return h.hexdigest()


def log(action, detail):
    new = not os.path.exists(LOG)
    with open(LOG, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["case_id", "utc", "by", "action", "detail"])
        w.writerow([CASE, datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), who(), action, detail])


def who():
    try:
        return getpass.getuser()
    except Exception:
        return "learner"


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    d = sys.argv[1]
    os.makedirs("outputs", exist_ok=True)
    files = sorted(f for f in os.listdir(d) if os.path.isfile(os.path.join(d, f)) and not f.startswith("."))
    if "--verify" in sys.argv or os.path.exists(MAN):
        with open(MAN, encoding="utf-8", newline="") as f:
            want = {r["file"]: r["sha256"] for r in csv.DictReader(f)}
        bad = []
        for fn in sorted(want):
            p = os.path.join(d, fn)
            now = sha(p) if os.path.exists(p) else "MISSING"
            ok = now == want[fn]
            print(f"  {'OK      ' if ok else 'CHANGED '} {fn:28} {now[:16]}...")
            if not ok:
                bad.append(fn)
        extra = [f for f in files if f not in want]
        for fn in extra:
            print(f"  NEW      {fn:28} not in the manifest")
        log("verify", f"{len(want) - len(bad)}/{len(want)} match")
        if bad:
            print(f"RESULT: TAMPERED | {len(bad)} of {len(want)} files changed: {', '.join(bad)}")
        else:
            print(f"RESULT: VERIFIED | {len(want)}/{len(want)} files match the manifest" + (f" | {len(extra)} new file(s) not in it" if extra else ""))
        return
    utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(MAN, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["case_id", "file", "bytes", "sha256", "collected_utc", "collected_by"])
        for fn in files:
            p = os.path.join(d, fn)
            h = sha(p)
            w.writerow([CASE, fn, os.path.getsize(p), h, utc, who()])
            print(f"  {fn:28} {os.path.getsize(p):>6} bytes  sha256 {h}")
    log("collect", f"{len(files)} files hashed into {MAN}")
    print(f"RESULT: MANIFEST WRITTEN | {len(files)} files | SHA-256 | {MAN}")


if __name__ == "__main__":
    main()
