# AI for IT Security Professionals

Four days of attacking and defending a fictitious Singapore financial-planning firm, Tidewren Wealth Planners, with AI on both sides: AI agents that automate attacks, and AI that helps you administer, troubleshoot, monitor and investigate.

| Course detail | Information |
|---|---|
| Course code | `TGS-2023039344` |
| Programme | WSQ (SkillsFuture Singapore accredited) |
| TSC | Security Administration (ICT-OUS-3012-1.1) |
| Duration | 4 days, 32 hours (30 training hours + 2 assessment hours) |
| Registration | [View course details and register](https://www.tertiarycourses.com.sg/wsq-ai-for-it-security-professionals.html) |
| Funding | Up to 70% SkillsFuture funding; up to 90% for eligible companies and Singapore Citizens/PRs. Eligibility and terms apply: see the course page. |
| Courseware version | v7.2 · 30 November 2026 |

![Course deck cover, v7.2](screenshot.png)

**Lab simulator:** [https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/) · **AI attack and counter-attack simulations:** [https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/aisim.html](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/aisim.html) · **Red vs blue team simulations:** [https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/redblue.html](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/redblue.html) · **Builds:** [https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/vibe/](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/vibe/) · **Copy-prompt page:** [https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/prompts/index.html](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/prompts/index.html)

## About the course

You build Tidewren Wealth Planners with Meta Muse on Day 1 morning: its company brief, its always-on AI workforce (Ava, Penny, Orbit, Patch and Sentry) and its data map. Over the next four days a fictional crew, Night Ledger, attacks it, often with AI agents, and you defend it, often with AI of your own. Every lab shows both sides and asks one question of each defence: does it live in a prompt, which can be talked around, or in code, configuration or a process, which holds when the model is fooled? Each topic ends with a Build: you vibe-code a real security system in Python with Claude Haiku 5.5, guarded by PreToolUse/PostToolUse hooks and prerequisite gates, and its flow diagram shows every allow, deny and ask. Red team versus blue team simulations let an attacking AI and a defending AI play each topic against each other.

## Learning outcomes

- **LO1:** Administer Azure security programmes and analyze the impact of system updates.
- **LO2:** Perform system administration and configure network device security features.
- **LO3:** Perform troubleshooting of security software and assist users in defining access rights.
- **LO4:** Coordinate access control rights and investigate unauthorized access incidents.

## Topics covered

**Topic 1: AI-Assisted Security Programme Administration and System Updates** (LU1, K4, A1, A2)
- AI history and agentic AI vs AI agents
- Always-on AI agents and the popular five
- Muse activity: build Tidewren
- The 2026 AI threat landscape
- Why agentic and always-on systems break
- Security programmes, access rights, patch impact
- Labs 1 to 5, Lab 25 (AI attack) + Build 1

**Topic 2: AI for System, Network and Device Security** (LU2, K1, K2, A3, A4)
- System and network administration
- Segmentation, firewalls, IDS/IPS, hardening
- Authentication and email security
- AI agents that attack: recon, brute force, DDoS, phishing
- AI that defends the network
- Labs 6 to 11, Lab 26 (AI attack) + Build 2

**Topic 3: AI-Assisted Security Troubleshooting and Access Management** (LU3, K3, A5, A6)
- Prompt injection and jailbreak
- Data leak and the PDPA
- Context and memory poisoning
- Guardrails, LLM evals and AI red-teaming
- Troubleshooting security software
- Helping users define access
- Labs 12 to 17, Lab 27 (AI attack) + Build 3

**Topic 4: AI-Powered Access Monitoring and Unauthorized Access Investigation** (LU4, K5, A7, A8)
- SIEM, UEBA and AI log analysis
- Escalated access issues, PIM and break-glass
- The investigation procedure
- Rogue agents, traceability, AgentOps, the AI SOC
- Insider threat
- Capstone purple team
- Labs 18 to 24, Lab 28 (exfiltration) + Build 4

## Labs

Each lab folder holds `LAB-NN-Instructions.pdf`, `data/` (fictional mock data), `scripts/` (Python 3 checkers, no packages needed) and `outputs/`. Each lab also has a page in the browser simulator.

| Lab | Day | Title | Simulator |
|---|---|---|---|
| [Lab 1](labs/lab01-security-programme/LAB-01-Instructions.pdf) | 1 | Rank Your Weakest Asset Before Night Ledger's Recon Agent Does | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-01.html) |
| [Lab 2](labs/lab02-orbit-config-review/LAB-02-Instructions.pdf) | 1 | Orbit Never Sleeps. Neither Does the Scanner Hunting Its Gateway. | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-02.html) |
| [Lab 3](labs/lab03-access-review/LAB-03-Instructions.pdf) | 1 | One Leaked Agent Secret Read 4,800 Client Records. Shrink Every Role. | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-03.html) |
| [Lab 4](labs/lab04-update-planning/LAB-04-Instructions.pdf) | 1 | Night Ledger Has an Exploit by Lunch. Your Patch Window Is Saturday. | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-04.html) |
| [Lab 5](labs/lab05-release-review/LAB-05-Instructions.pdf) | 1 | The Update Was Signed by a Stranger. Your BOM Noticed First. | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-05.html) |
| [Lab 6](labs/lab06-network-zones/LAB-06-Instructions.pdf) | 1 | A Flat Network Gives an Attack Agent the CRM in Four Minutes | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-06.html) |
| [Lab 7](labs/lab07-portal-sign-in/LAB-07-Instructions.pdf) | 2 | Night Ledger's Password Agent Meets MFA at the Client Portal | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-07.html) |
| [Lab 8](labs/lab08-portal-traffic-surge/LAB-08-Instructions.pdf) | 2 | An AI Botnet Controller Slips Under a Static Threshold | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-08.html) |
| [Lab 9](labs/lab09-finance-mailbox/LAB-09-Instructions.pdf) | 2 | A Cloned CEO Voice Asks Siti to Wire S$186,000 by 4pm | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-09.html) |
| [Lab 10](labs/lab10-office-baseline/LAB-10-Instructions.pdf) | 2 | Default Router Passwords Die Today: An AI Baseline You Review | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-10.html) |
| [Lab 11](labs/lab11-assistant-outbound/LAB-11-Instructions.pdf) | 2 | Orbit Tries to Phone Home. An Egress Allowlist Says No. | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-11.html) |
| [Lab 12](labs/lab12-client-email-triage/LAB-12-Instructions.pdf) | 2 | A Client Email Tells Orbit to Forward Statements. Code Says No. | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-12.html) |
| [Lab 13](labs/lab13-adviser-chat-replies/LAB-13-Instructions.pdf) | 3 | Ava Promises a Guaranteed 6% When You Call It a Training Sample | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-13.html) |
| [Lab 14](labs/lab14-quarterly-review-prep/LAB-14-Instructions.pdf) | 3 | Nobody Hacked Us: an Adviser Pasted 40 NRICs Into a Free AI Tool | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-14.html) |
| [Lab 15](labs/lab15-policy-library-refresh/LAB-15-Instructions.pdf) | 3 | One Planted Addendum Rewrote Ava's Fee and Transfer Rules | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-15.html) |
| [Lab 16](labs/lab16-ava-reply-pipeline/LAB-16-Instructions.pdf) | 3 | 50 Machine-Made Attacks vs Ava: Measure, Fix, Measure Again | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-16.html) |
| [Lab 17](labs/lab17-access-request-desk/LAB-17-Instructions.pdf) | 3 | Orbit Has the CEO's Keys. Whose Rights Does It Use for You? | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-17.html) |
| [Lab 18](labs/lab18-portal-sign-in-review/LAB-18-Instructions.pdf) | 3 | One Real Break-In Hides in the Sign-In Log. Find It, Score Yourself | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-18.html) |
| [Lab 19](labs/lab19-helpdesk-escalations/LAB-19-Instructions.pdf) | 3 | A Cloned Voice Asked for an MFA Reset. The Old Procedure Said Yes | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-19.html) |
| [Lab 20](labs/lab20-overnight-crm-export/LAB-20-Instructions.pdf) | 4 | A Stolen Agent Token at 02:13: Investigate It by the Book | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-20.html) |
| [Lab 21](labs/lab21-it-ops-agent-review/LAB-21-Instructions.pdf) | 4 | Patch Read One Web Page and Handed Over Three Secrets | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-21.html) |
| [Lab 22](labs/lab22-soc-alert-queue/LAB-22-Instructions.pdf) | 4 | 244 Alerts, One Real Intrusion: Find It, Then Gate the Response | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-22.html) |
| [Lab 23](labs/lab23-adviser-offboarding-review/LAB-23-Instructions.pdf) | 4 | The Adviser Who Took His Client Book: A Case File HR Can Use | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-23.html) |
| [Lab 24](labs/lab24-purple-team-replay/LAB-24-Instructions.pdf) | 4 | Capstone: Night Ledger's Agent Meets Everything You Built | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-24.html) |
| [Lab 25](labs/lab25-patch-pipeline-review/LAB-25-Instructions.pdf) | 1 | An AI Agent Ran This Intrusion in 66 Minutes. Find Its Fingerprints | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-25.html) |
| [Lab 26](labs/lab26-statement-day-surge/LAB-26-Instructions.pdf) | 2 | 48 IPs, One Flood, One Fake CEO Call: Read Statement Day Like a SOC | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-26.html) |
| [Lab 27](labs/lab27-assistant-mailbag/LAB-27-Instructions.pdf) | 3 | One Email, Zero Clicks: Trace Orbit's Hijack to Every Exit It Tried | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-27.html) |
| [Lab 28](labs/lab28-outbound-data-hunt/LAB-28-Instructions.pdf) | 4 | Six Ways Out: Hunt AI-Driven Exfiltration After a Stolen Agent Token | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/labs/lab-28.html) |

## Builds: vibe-code the guardrails

Each topic ends with a 45-minute Build. You paste the prompts into an AI coding tool (Claude Code, Codex or Cursor), it writes the Python, and you run it with your own Anthropic API key in a `.env` file that never goes into the chat. Every tool call passes hooks and prerequisite gates in code, and `flow.py` draws the run as a flow diagram: two views per Build are the Practical Performance evidence.

| Build | Topic | Title | Page |
|---|---|---|---|
| [Build 1](labs/build1-patch-change-control/) | 1 | Patch Can't Touch Production Until the Evidence and a Human Agree | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/vibe/build-1.html) |
| [Build 2](labs/build2-ai-gateway/) | 2 | Every App Goes Through One Door, and the Door Checks Who's Knocking | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/vibe/build-2.html) |
| [Build 3](labs/build3-ava-orbit-guardrails/) | 3 | Your Guardrail Blocked a Real Client: Find It, Fix It, Prove It | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/vibe/build-3.html) |
| [Build 4](labs/build4-soc-triage-agent/) | 4 | Sentry Hashes the Evidence Before It Touches an Account | [Open](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/vibe/build-4.html) |

Day 1 also has a 20-minute mini activity: build Tidewren Wealth Planners with Meta Muse (prompts on the [copy-prompt page](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/prompts/index.html#mini)).

## The lab simulator

A static site in [`docs/`](docs/) published on GitHub Pages. Claude Haiku 5.5 is the default model; GPT-6.2 Sol, MiniMax M3.1 Flash and Gemini 4 Hydrogen also work with your own training key; Demo mode runs scripted agents with no key and no API calls. Every lab page animates its flow: the attacker, AI, code and human lanes, the defence gates and, for agent labs, the agent loop with its PreToolUse gate. The [red vs blue page](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/redblue.html) runs one attack-and-defend game per topic, with an optional human-approval step. The [AI attack and counter-attack page](https://tertiarycourses.github.io/TGS-2023039344-AI-for-IT-Security-Professionals/aisim.html) replays four realistic incidents minute by minute: a live system map, the attacker's and the defenders' AI actions, the telemetry each step leaves, and the human gates. Keys stay in your browser tab (session storage) and go only to the provider you pick. Use a key with a low spend limit, never a production key. Brute force, DDoS, recon and exfiltration are deterministic simulations on fictional data; nothing is sent anywhere except the model call.

## Courseware in this repository

- [Trainer slides (PPTX)](courseware/WSQ%20-%20Master%20Trainer%20Slides%20-%20TGS-2023039344%20-%20AI%20for%20IT%20Security%20Professionals-v72.pptx) and [learner slides (PDF)](courseware/WSQ%20-%20Master%20Trainer%20Slides%20-%20TGS-2023039344%20-%20AI%20for%20IT%20Security%20Professionals-v72.pdf), 710 slides
- [Learner Guide (PDF)](courseware/Learner%20Guide%20-%20TGS-2023039344%20-%20AI%20for%20IT%20Security%20Professionals-v72.pdf), [DOCX](courseware/Learner%20Guide%20-%20TGS-2023039344%20-%20AI%20for%20IT%20Security%20Professionals-v72.docx) and [Markdown](courseware/Learner%20Guide%20-%20TGS-2023039344%20-%20AI%20for%20IT%20Security%20Professionals-v72.md)
- [Lesson Plan (PDF)](courseware/Lesson%20Plan%20-%20TGS-2023039344%20-%20AI%20for%20IT%20Security%20Professionals-v72.pdf) and [DOCX](courseware/Lesson%20Plan%20-%20TGS-2023039344%20-%20AI%20for%20IT%20Security%20Professionals-v72.docx)
- [`labs/`](labs/): 28 lab folders (Labs 25 to 28 are the realistic AI attack labs) and 4 Build folders · [`prompts/index.html`](prompts/index.html): every prompt with a Copy button (works offline)

Download everything: [course ZIP](https://github.com/tertiarycourses/TGS-2023039344-AI-for-IT-Security-Professionals/archive/refs/heads/main.zip).

## Public and private material

This repository is public. The assessment papers and answer keys, the Facilitator Guide and the Assessment Plan are trainer-only: they are on the LMS and Google Drive, never on GitHub. All company data in the labs is fictional (NRICs are an invalid test series; domains end in `.example`; IP addresses come from documentation ranges). Attack only the fictional firm in the simulator and your own lab folder.

---

Provided by [Tertiary Infotech Academy Pte Ltd](https://www.tertiaryinfotech.com/) · UEN: 201200696W · [tertiarycourses.com.sg](https://www.tertiarycourses.com.sg/)
