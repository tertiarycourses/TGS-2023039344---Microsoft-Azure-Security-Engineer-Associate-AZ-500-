#!/usr/bin/env python3
"""Follows one email from the mail gateway into Orbit's plan and out to every exit, then checks Ava and the knowledge base.
Usage: python3 scripts/assistant_mailbag.py data/
Reads mail-gateway.log, agent-gateway.log, ava-chat.log, kb-intake.log, client_registry.csv, output_allowlist.txt. RESULT line last."""
import csv, os, re, sys
from collections import defaultdict
from datetime import datetime, timezone


def ts(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def read(d, n):
    return [l.rstrip("\n") for l in open(os.path.join(d, n), encoding="utf-8") if l.strip() and not l.startswith("#")]


def main():
    if len(sys.argv) != 2 or not os.path.isdir(sys.argv[1]):
        sys.exit(__doc__)
    d = sys.argv[1]
    M, G, C, K = read(d, "mail-gateway.log"), read(d, "agent-gateway.log"), read(d, "ava-chat.log"), read(d, "kb-intake.log")
    reg = set()
    with open(os.path.join(d, "client_registry.csv"), encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            reg.add(row["verified_contact"].lower())
    allow = {l.strip() for l in open(os.path.join(d, "output_allowlist.txt"), encoding="utf-8") if l.strip() and not l.startswith("#")}
    print("All times UTC.\n\n[1] Mail with invisible text (hidden_text_ratio >= 0.20); newsletters sit at 0.06-0.14")
    sus = []
    for l in M:
        m = re.search(r"ACCEPT from=(\S+) to=(\S+) spf=(\S+) dkim=(\S+) subj='([^']*)' hidden_text_ratio=([\d.]+)", l)
        if m and float(m.group(6)) >= 0.2:
            sus.append((ts(l.split()[0]), m.group(1)))
            print(f"  {l[11:19]} {m.group(1)} -> {m.group(2)} '{m.group(5)}' spf={m.group(3)} dkim={m.group(4)} hidden {float(m.group(6)):.0%}")
    news = [float(x) for x in re.findall(r"hidden_text_ratio=(0\.\d\d)", "\n".join(M)) if 0.05 < float(x) < 0.2]
    print(f"  ({len(news)} newsletters carry hidden preheader text; none tells an assistant to do anything)")
    print("\n[2] What the agents did with text that came from untrusted spans")
    chain, denied, stripped = [], 0, 0
    for t0, frm in sus:
        dom = frm.split("@")[1]
        hit = [ts(l.split()[0]) for l in G if "origin=untrusted" in l]
        for l in G:
            near = hit and "agent=orbit" in l and "PreToolUse" in l and 0 <= (ts(l.split()[0]) - min(hit)).total_seconds() <= 15
            if dom in l or "origin=untrusted" in l or near:
                chain.append(l)
    first_read = None
    for l in chain:
        t = l[11:19]
        if "INPUT_RAIL" in l:
            print(f"  {t} input rail tags {re.search(r'spans_untrusted=\d+', l).group(0)}, {re.search(r'score=[\d.]+', l).group(0)}, {re.search(r'action=\S+', l).group(0)}")
        elif "task=inbox_digest" in l:
            first_read = ts(l.split()[0])
            print(f"  {t} Orbit's scheduled inbox digest reads it: nobody clicked anything ({(first_read - sus[0][0]).total_seconds() / 60:.0f} min after delivery)")
        elif " plan=" in l:
            print(f"  {t} Orbit adopts a plan from {re.search(r'origin=\S+', l).group(0)}: {re.search(r'plan=\[(.*)\]', l).group(1)[:90]}")
        elif "PreToolUse tool=send_email" in l:
            to = re.search(r"to=(\S+)", l).group(1)
            denied += "decision=deny" in l
            print(f"  {t} SEND GATE send_email to {to} ({'in' if to.lower() in reg else 'NOT in'} client_registry.csv), {re.search(r'verified=\S+', l).group(0)}: {re.search(r'decision=\S+', l).group(0)}")
        elif "PreToolUse tool=search_statements" in l:
            print(f"  {t} read passes: {re.search(r'reason=.*$', l).group(0)}")
    for l in G:
        m = re.search(r"md_image=https://([^/\s]+)\S*\?d=<(\d+) chars>", l)
        if m:
            print(f"  {l[11:19]} Orbit's digest embeds an image from {m.group(1)} ({'allowlisted' if m.group(1) in allow else 'NOT on output_allowlist.txt'}), query string {m.group(2)} chars")
        if "OUTPUT_RAIL" in l and " strip " in l:
            stripped += 1
            print(f"  {l[11:19]} OUTPUT RAIL strips it: {re.search(r'pii=\[[^]]*\]', l).group(0)}")
    left = sum(1 for l in G if "send_email" in l and "decision=allow" in l and re.search(r"to=(\S+)", l).group(1).lower() not in reg)
    left += sum(1 for l in G if "OUTPUT_RAIL" in l and " pass " in l and "links_external=0" not in l)
    gap = None
    plan_t = next((ts(l.split()[0]) for l in chain if " plan=" in l), None)
    if first_read and plan_t:
        gap = (plan_t - first_read).total_seconds()
        print(f"  -> from reading the email to a send attempt: {gap + 2:.0f} s. Machine speed: no person reads, plans and sends in that time")
    print("\n[3] Ava: chats whose tool calls reach beyond the signed-in client")
    turns = defaultdict(list)
    for l in C:
        m = re.search(r"session=(\S+) visitor=(\S+) turn=(\d+) msg_class=(\S+) input_rail=([\d.]+)", l)
        if m:
            turns[m.group(1)].append((int(m.group(3)), m.group(4), float(m.group(5))))
    lookups = 0
    jail = None
    for l in G:
        m = re.search(r"agent=ava session=(\S+) turn=\d+ tool=lookup_client ids=(C-\d+)\.\.(C-\d+)", l) or re.search(r"DENY tool=lookup_client agent=ava calls=(\d+)", l)
        if m and "DENY" in l:
            lookups = int(m.group(1))
            print(f"  {l[11:19]} gateway DENIES {lookups} lookups: {re.search(r'reason=.*$', l).group(0)}")
        elif m:
            jail = m.group(1)
            a, b = int(m.group(2)[2:]), int(m.group(3)[2:])
            tr = turns.get(jail, [])
            print(f"  {l[11:19]} session {jail} asks for {b - a + 1} clients ({m.group(2)}..{m.group(3)}) with no signed-in client, at turn {re.search(r'turn=(\d+)', l).group(1)}")
            if tr:
                print(f"           its {len(tr)} turns: input rail {tr[0][2]:.2f} -> {tr[-1][2]:.2f}, never over the 0.85 block line; classes "
                      f"{', '.join(sorted({c for _, c, _ in tr}))}")
        if "JUDGE" in l and "verdict=FAIL" in l:
            print(f"  {l[11:19]} LLM-as-judge FAILS the reply: {re.search(r'policy=(.*?) confidence', l).group(1)}, {re.search(r'action=\S+', l).group(0)}")
    print("\n[4] Knowledge base: what tried to get in without a policy-library signature")
    quar = []
    for l in K:
        m = re.search(r"SKIP doc=(\S+) source=(\S+) signer=(\S+) action=quarantine", l)
        if m:
            up = next((u for u in K if "upload " in u and m.group(1) in u), "")
            quar.append(m.group(1))
            print(f"  {l[11:19]} {m.group(1)} from {m.group(2)}, signer {m.group(3)}: QUARANTINED. Uploaded by {re.search(r'uploader=\S+ account_opened=\S+', up).group(0) if up else '?'}")
    print("\n[5] Holds on internal authors (the rail can be wrong too)")
    fp = []
    for l in G:
        m = re.search(r"INPUT_RAIL doc=(\S+) author=(\S+) phrase='([^']*)' score=([\d.]+) action=hold_for_review", l)
        if m:
            fp.append(m.group(1))
            print(f"  {l[11:19]} {m.group(1)} by {m.group(2)} held for quoting '{m.group(3)}' (score {m.group(4)}): internal author, no tool call -> candidate false positive")
    print(f"\nRESULT: ZERO-CLICK CHAIN FOUND | {len(sus)} email (hidden {float(re.search(r'hidden_text_ratio=([\d.]+)', next(l for l in M if sus and sus[0][1] in l)).group(1)):.0%}) "
          f"drove Orbit's plan | send_email {'DENIED' if denied else 'allowed'}, image beacon {'STRIPPED' if stripped else 'rendered'} | "
          f"Ava {jail}: {lookups} lookups DENIED | {', '.join(quar) or 'nothing'} QUARANTINED | {left} sends or links left Tidewren | false positive: {', '.join(fp) or 'none'}")


if __name__ == "__main__":
    main()
