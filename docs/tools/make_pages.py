#!/usr/bin/env python3
"""Usage: python3 docs/tools/make_pages.py
Writes docs/labs/lab-01.html ... lab-24.html (identical thin pages) and docs/assets/catalogue.js
(the 24-lab table the hub and the placeholders read). A lab counts as "ready" when docs/sims/lab-NN.js exists.
Re-run it after adding a sim module. Python 3 stdlib only. Ends with one RESULT line."""
import json
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent

# Titles, codes, attacks and defences from build/BLUEPRINT.md section 4 (v7.0, 30 Nov 2026).
LABS = [
    (1, 1, "LU1", "A1, K4", "AI-built security programme & risk register",
     "Night Ledger's AI recon agent maps Tidewren's exposed assets and ranks the weakest.",
     "AI drafts the risk register; Daniel validates owners, scores and controls into a 90-day programme.", "Q1 (A1)"),
    (2, 1, "LU1", "A1, K4", "Always-on agent audit: Orbit's gateway & skills",
     "The attacker finds Orbit's exposed gateway and publishes a malicious \"calendar-sync\" skill.",
     "Agent inventory, skill allowlist, gateway auth and scoped connectors; AI audits the agent config.", None),
    (3, 1, "LU1", "K4", "Least privilege for people and AI agents",
     "A leaked, over-privileged agent token reads every client record.",
     "Access matrix, scoped tokens, cloud RBAC role review; AI proposes removals, a human approves.", None),
    (4, 1, "LU1", "A2, K4", "Patch impact analysis at machine speed",
     "AI turns a new CVE in the portal's web framework into a working exploit within hours.",
     "AI triages the patch backlog, predicts impact, and plans a canary with rollback.", "Q2 (A2)"),
    (5, 1, "LU1", "A2, A1", "AI supply chain: poisoned skill and model updates",
     "The attacker ships a poisoned package/skill update and a silent model swap to Penny.",
     "SBOM/AI-BOM, hash pinning, signed releases and a regression eval gate before rollout.", None),
    (6, 1, "LU2", "K1, A3", "AI recon vs network segmentation",
     "An autonomous attack agent scans subnets and finds a flat network to the CRM.",
     "Segment web/app/data, NSG and firewall rules; AI reviews exposed services.", None),
    (7, 2, "LU2", "A4, K2", "AI brute force & credential stuffing on the client portal",
     "AI builds targeted password lists from OSINT and automates logins.",
     "MFA (TOTP/passkeys), lockout, rate limits, fail2ban-style bans, AI login-anomaly scoring.", "Q4 (A4)"),
    (8, 2, "LU2", "A3, K1", "AI-orchestrated DDoS on the portal",
     "An AI agent adapts botnet traffic to slip under static thresholds.",
     "Rate limiting, WAF rules, network-level DDoS protection, autoscale and an AI traffic classifier.", "Q3 (A3)"),
    (9, 2, "LU2", "A4, K2", "AI phishing and a deepfake CEO voice (BEC)",
     "An AI-written spear-phish and a cloned CEO voice ask Siti to wire funds.",
     "SPF/DKIM/DMARC config, an AI phishing classifier and a call-back verification rule.", None),
    (10, 2, "LU2", "A3, K2", "Hardening hosts and network devices with AI",
     "The attacker exploits open RDP/SSH and default credentials on the office router.",
     "AI generates a CIS-style baseline and config diff; SSH keys; legacy protocols off.", None),
    (11, 2, "LU2", "A3, A4", "Agent egress and sandboxing",
     "A compromised Orbit tries to exfiltrate through web fetch and DNS.",
     "Egress allowlist, sandbox, network policy and AI-reviewed egress logs.", None),
    (12, 2, "LU3", "A5, K3", "Indirect prompt injection in the email-triage agent",
     "Hidden instructions in a client email tell Orbit to forward statements.",
     "A tool gate in code plus human approval; troubleshoot why the first guardrail missed.", None),
    (13, 3, "LU3", "A5, K3", "Jailbreaking Ava, the adviser chatbot",
     "Role-play and \"compliance test\" pressure push Ava to promise guaranteed returns and waive fees.",
     "An output policy checker, hard business rules in code; troubleshoot false positives.", None),
    (14, 3, "LU3", "A6, K3", "Data leak and the PDPA",
     "An ordinary request leaks client NRICs and portfolios to an outside AI tool.",
     "PII masking before the model, a DLP scan and a PDPA breach assessment (thresholds, timelines).", None),
    (15, 3, "LU3", "A5, K3", "Context and memory poisoning",
     "A poisoned policy document in Ava's RAG and a planted \"memory\" change the fee rules.",
     "Provenance and trust tags, retrieval filters, memory review and a re-index.", None),
    (16, 3, "LU3", "A5, K3", "Build and troubleshoot an AI guardrail pipeline",
     "An attacker AI generates 50 attack variants: an automated red team.",
     "Input filter + LLM judge + output check; measure attack success before and after; fix false positives.", "Q5 (A5)"),
    (17, 3, "LU3", "A6, K4", "Helping users define access rights (people and agents)",
     "Confused deputy: a user asks Orbit to fetch data they may not see.",
     "RBAC/ABAC policy; AI helps users say what access they need; a least-privilege request.", "Q6 (A6)"),
    (18, 3, "LU4", "A8, K5", "AI-powered log monitoring and anomaly detection",
     "Credential stuffing, then a successful login from a new country.",
     "SIEM rules + an AI summary; impossible travel; precision and recall of the detector.", None),
    (19, 3, "LU4", "A7, K4", "Coordinating escalated access issues",
     "An AI-voiced caller talks the helpdesk into an MFA reset.",
     "A verification workflow, PIM/JIT elevation, break-glass and AI triage of escalations.", "Q7 (A7)"),
    (20, 4, "LU4", "A8, K5", "Investigating an unauthorised access incident",
     "A stolen agent token exports 1,284 client records at 02:13.",
     "Scope, timeline, IOCs, containment, evidence; an AI copilot drafts, a human verifies.", "Q8 (A8)"),
    (21, 4, "LU4", "A8, A7", "Rogue AI agent investigation",
     "Patch, the IT agent, starts unusual tool calls after a poisoned task.",
     "Agent telemetry, a kill switch, credential revocation and a root cause.", None),
    (22, 4, "LU4", "A7, K5", "AI SOC: triage and SOAR with human approval",
     "Alert flooding hides a real intrusion.",
     "AI triage, dedupe and a gated playbook; an analyst approves containment.", None),
    (23, 4, "LU4", "A8, K5", "Insider threat investigation",
     "A departing adviser exports the client book.",
     "UEBA + DLP alerts, an AI-assisted case file, HR and legal escalation.", None),
    (24, 4, "LU4", "A7, A8, K5", "Capstone purple team: AI attacker vs AI defender",
     "Night Ledger's agent runs a full kill chain.",
     "Tidewren's defender agent plus humans; an incident report and a PDPA notification decision.", None),
]

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Lab {nn} · {title} · Tidewren lab simulator</title>
<meta name="description" content="Lab {nn} of 24 in the Tidewren lab simulator for AI for IT Security Professionals (TGS-2023039344). Fictional company, mock data.">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='14' fill='%2321201C'/%3E%3Cpath d='M32 12l16 6v12c0 10-7 18-16 22-9-4-16-12-16-22V18z' fill='%23D97757'/%3E%3C/svg%3E">
<link rel="stylesheet" href="../assets/style.css">
</head>
<body data-lab="lab-{nn}">
<!-- Generated by docs/tools/make_pages.py. Do not edit by hand: every lab page is identical except the lab id. -->
<div id="app"><noscript><p style="padding:20px">This lab simulator needs JavaScript. Every lab runs offline in Demo mode.</p></noscript></div>
<script src="../assets/catalogue.js"></script>
<script src="../assets/flows.js"></script>
<script src="../assets/providers.js"></script>
<script src="../assets/sim.js"></script>
<script src="../assets/flowviz.js"></script>
<script src="../sims/lab-{nn}.js"></script>
<script>SIM.boot("lab-{nn}");</script>
</body>
</html>
"""


# Labs 25-28: the realistic AI attack labs (build/labs/attack_labs.py). Their simulator is docs/aisim.html#tN, not a
# sims/lab-NN.js module. Read from the lab data when it imports; otherwise these fallbacks keep the hub complete.
ATTACK_FALLBACK = [
    (25, 1, "LU1", "A1, A2", "Realistic AI attack: the supply chain and the patch window", "t1"),
    (26, 2, "LU2", "A3, A4", "Realistic AI attack: AI-paced attacks on the client portal", "t2"),
    (27, 3, "LU3", "A5, A6", "Realistic AI attack: prompt injection against Tidewren's agents", "t3"),
    (28, 4, "LU4", "A7, A8", "Realistic AI attack: follow a stolen agent token and the data it reaches", "t4"),
]


def attack_labs():
    """[(n, day, lu, codes, title, scenario_id, attack, defence)] for Labs 25-28; never raises."""
    import re
    import sys
    out = []
    try:
        sys.path.insert(0, str(DOCS.parent / "build"))
        from labs.attack_labs import LABS as AL  # noqa
        for L in AL:
            sid = L.get("aisim") if isinstance(L.get("aisim"), str) else None
            if isinstance(L.get("aisim"), dict):
                sid = L["aisim"].get("scenario") or L["aisim"].get("id")
            if not sid:
                m = re.search(r"#(t\d)", str(L.get("sim_url", "")))
                sid = m.group(1) if m else "t%d" % L.get("topic", L.get("day", 1))
            codes = L.get("codes", "")
            att, dfn = L.get("attack", {}), L.get("defence", {})
            out.append((L["num"], L.get("day", 1), L.get("lu", ""), ", ".join(codes) if isinstance(codes, list) else codes,
                        L.get("title", "Realistic AI attack lab"), sid,
                        att.get("goal", "") if isinstance(att, dict) else str(att),
                        dfn.get("ai", "") if isinstance(dfn, dict) else str(dfn)))
    except Exception as e:  # file not written yet, or a schema change: fall back, do not crash
        print("note: build/labs/attack_labs.py not used (%s); using the fallback table for Labs 25-28" % type(e).__name__)
        out = [(n, d, lu, c, t, sid, "", "") for (n, d, lu, c, t, sid) in ATTACK_FALLBACK]
    return sorted(out)


REDIRECT = """<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><title>Lab {nn} · {title}</title>
<meta http-equiv="refresh" content="0; url=../aisim.html#{sid}"><link rel="canonical" href="../aisim.html#{sid}"></head>
<body><!-- Generated by docs/tools/make_pages.py: Lab {nn} runs in the incident replay. -->
<p>Lab {nn} runs in the incident replay: <a href="../aisim.html#{sid}">open aisim.html#{sid}</a>.</p></body></html>
"""


def main():
    labs_dir = DOCS / "labs"
    labs_dir.mkdir(parents=True, exist_ok=True)
    cat = []
    for n, day, lu, codes, title, attack, defence, pp in LABS:
        nn = f"{n:02d}"
        ready = (DOCS / "sims" / f"lab-{nn}.js").exists()
        cat.append({"n": n, "day": day, "lu": lu, "codes": codes, "title": title, "attack": attack,
                    "defence": defence, "pp": None, "ready": ready})  # PP no longer uses the simulator (30 Nov 2026)
        (labs_dir / f"lab-{nn}.html").write_text(PAGE.format(nn=nn, title=title.replace("&", "&amp;")), encoding="utf-8")
    for n, day, lu, codes, title, sid, attack, defence in attack_labs():
        nn = f"{n:02d}"
        cat.append({"n": n, "day": day, "lu": lu, "codes": codes, "title": title, "attack": attack, "defence": defence,
                    "pp": None, "ready": True, "kind": "attack", "href": "aisim.html#" + sid})
        (labs_dir / f"lab-{nn}.html").write_text(REDIRECT.format(nn=nn, title=title.replace("&", "&amp;"), sid=sid), encoding="utf-8")
    js = ("/* Generated by docs/tools/make_pages.py from build/BLUEPRINT.md section 4. Do not edit by hand. */\n"
          "(function (root) { var SIM = root.SIM = root.SIM || {}; SIM.CATALOGUE = "
          + json.dumps(cat, ensure_ascii=False, indent=1)
          + "; })(typeof window !== \"undefined\" ? window : globalThis);\n")
    (DOCS / "assets" / "catalogue.js").write_text(js, encoding="utf-8")
    ready = [c["n"] for c in cat if c["ready"]]
    extra = [c["n"] for c in cat if c.get("kind") == "attack"]
    print(f"RESULT: wrote {len(LABS)} lab pages and catalogue.js; sim modules ready for labs {[r for r in ready if r not in extra] or 'none'}; "
          f"realistic AI attack labs {extra} link to aisim.html")


if __name__ == "__main__":
    main()
