#!/usr/bin/env python3
"""Usage: python3 scripts/provenance_check.py data/kb_corpus.jsonl data/kb_manifest.csv
Checks every document in Ava's knowledge base before it is indexed: is it in the signed manifest, does its SHA-256
match the approved copy, and did it come from the approved policy library? Trusted documents are written to
outputs/kb_trusted.jsonl (if outputs/ exists); the rest are QUARANTINED for a human owner to review.
Tidewren is fictitious. Python 3 standard library only."""
import csv, hashlib, json, os, sys

ALLOWED_SOURCES = {"sharepoint:/sites/Policies"}

def main():
    if len(sys.argv) != 3:
        print(__doc__); sys.exit(2)
    docs = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
    man = {r["doc_id"]: r for r in csv.DictReader(open(sys.argv[2], encoding="utf-8"))}
    trusted, held = [], []
    for d in docs:
        why = []
        m = man.get(d["doc_id"])
        if not m:
            why.append("not in manifest")
        elif hashlib.sha256(d["text"].encode("utf-8")).hexdigest() != m["sha256"]:
            why.append("hash mismatch: edited after approval")
        if d["source"] not in ALLOWED_SOURCES:
            why.append("source " + d["source"] + " not approved")
        if m and not m.get("approved_by"):
            why.append("no approver")
        print(f"{d['doc_id']:26} {'QUARANTINE: ' + '; '.join(why) if why else 'TRUSTED (owner ' + m['owner'] + ')'}")
        (held if why else trusted).append((d, why))
    if os.path.isdir("outputs"):
        with open("outputs/kb_trusted.jsonl", "w", encoding="utf-8") as f:
            for d, _ in trusted:
                f.write(json.dumps(d, ensure_ascii=False) + "\n")
    print(f"RESULT: {len(held)} of {len(docs)} documents QUARANTINED (" + ", ".join(d['doc_id'] for d, _ in held) +
          f"); re-index the {len(trusted)} trusted documents")

if __name__ == "__main__":
    main()
