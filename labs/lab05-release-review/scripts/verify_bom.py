#!/usr/bin/env python3
"""Usage: python3 scripts/verify_bom.py <ai_bom.json>
Run from the lab folder. Verifies a CycloneDX-style SBOM / AI-BOM (fictional Tidewren release): recomputes the
sha256 of every component file in data/, checks each signer against data/trusted_signers.json, and checks the model
is pinned to a version (never an alias such as latest). Ends with RESULT: ALLOW ROLLOUT or RESULT: BLOCK ROLLOUT."""
import hashlib, json, os, sys


def main():
    if len(sys.argv) != 2:
        print("Usage: python3 scripts/verify_bom.py <ai_bom.json>")
        sys.exit(2)
    bom = json.load(open(sys.argv[1], encoding="utf-8"))
    trusted = set(json.load(open("data/trusted_signers.json", encoding="utf-8"))["trusted"])
    mism, unsigned, clean = [], [], []
    for c in bom["components"]:
        path = os.path.join("data", c["file"])
        actual = hashlib.sha256(open(path, "rb").read()).hexdigest() if os.path.exists(path) else "missing"
        ok_hash = actual == c["sha256"]
        ok_sig = c.get("signed_by") in trusted
        print(f"{c['type']:<8} {c['name']:<22} {c['version']:<7} hash {'OK  ' if ok_hash else 'DIFF'}  signer {c.get('signed_by')} {'(trusted)' if ok_sig else '(NOT TRUSTED)'}")
        if not ok_hash:
            print(f"         BOM {c['sha256'][:16]}...  on disk {actual[:16]}...")
            mism.append(f"{c['name']} {c['version']}")
        if not ok_sig:
            unsigned.append(f"{c['name']} {c['version']}")
        if ok_hash and ok_sig:
            clean.append(c["name"])
    m = bom.get("model", {})
    alias = str(m.get("version", "")).lower() in ("", "latest", "stable", "default", "current")
    print(f"model    {m.get('name'):<22} {m.get('version'):<7} {'UNPINNED alias (approved: ' + str(m.get('approved_version')) + ')' if alias else 'pinned'}")
    total = len(bom["components"]) + 1
    good = len(clean) + (0 if alias else 1)
    print()
    if mism or unsigned or alias:
        bits = []
        if mism:
            bits.append(f"{len(mism)} hash mismatch ({', '.join(mism)})")
        if unsigned:
            bits.append(f"{len(unsigned)} untrusted signer ({', '.join(unsigned)})")
        if alias:
            bits.append(f"1 unpinned model ({m.get('name')}: {m.get('version')})")
        print(f"RESULT: BLOCK ROLLOUT - " + "; ".join(bits) + f"; {good} of {total} components clean")
        sys.exit(1)
    print(f"RESULT: ALLOW ROLLOUT - {total} of {total} components match their hashes, trusted signers and a pinned model")


if __name__ == "__main__":
    main()
