"""Claude Code PreToolUse hook for this project: the gateway's rules, applied to your coding agent.

Claude Code pipes one JSON object to stdin: {"tool_name": ..., "tool_input": {...}, ...}.
Block: exit 2 with the reason on stderr.  Ask or deny with a reason: exit 0 and print
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny"|"ask", "permissionDecisionReason": "..."}}.
Test it without Claude Code:  echo '{"tool_name":"Read","tool_input":{"file_path":".env"}}' | python3 .claude/hooks/guard.py
"""
import ipaddress
import json
import os
import re
import sys

ROOT = os.environ.get("CLAUDE_PROJECT_DIR", os.getcwd())
try:
    ALLOW = set(json.load(open(os.path.join(ROOT, "data", "egress.json")))["allow_hosts"])
except (OSError, ValueError, KeyError):
    ALLOW = set()
ALLOW |= {"pypi.org", "files.pythonhosted.org", "astral.sh", "raw.githubusercontent.com", "github.com"}
ENV_FILE = re.compile(r"(^|[\s/\\\"'=])\.env(?!\.example)(\.[\w-]+)?($|[\s\"';|&])")


def decide(kind, reason):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": kind, "permissionDecisionReason": reason}}))
    sys.exit(0)


def main():
    event = json.load(sys.stdin)
    tool, inp = event.get("tool_name", ""), event.get("tool_input", {}) or {}
    if tool in ("Read", "Edit", "Write"):
        name = os.path.basename(str(inp.get("file_path", "")))
        if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
            print(f"Blocked: {tool} on {name}. The API key lives in .env and no AI tool may open it.", file=sys.stderr)
            sys.exit(2)
    if tool == "Bash":
        cmd = str(inp.get("command", ""))
        if ENV_FILE.search(cmd):
            print("Blocked: this command touches .env. Ask the user to check .env themselves.", file=sys.stderr)
            sys.exit(2)
        if re.search(r"\b(curl|wget|Invoke-WebRequest|iwr)\b", cmd):
            for host in re.findall(r"https?://([^/\s:\"']+)", cmd):
                h = host.lower()
                try:
                    ipaddress.ip_address(h)
                    decide("deny", f"Raw IP address {h} refused by the egress rule. Use an allowlisted host name.")
                except ValueError:
                    pass
                if h not in ALLOW:
                    decide("ask", f"{h} is not on data/egress.json's allowlist. Approve only if you trust it.")
    sys.exit(0)


if __name__ == "__main__":
    main()
