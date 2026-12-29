"""Permission modes (plan / ask / auto) and a dangerous-command denylist."""
import re

MODES = ("plan", "ask", "auto")

# Tools that mutate state and therefore need approval in `ask` mode,
# and are blocked outright in `plan` mode.
MUTATING_TOOLS = {"write_file", "edit_file", "bash"}

_DANGEROUS = [
    r"\brm\s+(-[a-zA-Z]*\s+)*(/|/\*|~|\$HOME)(\s|$)",
    r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*\s+/(etc|usr|var|bin|boot|home|root)\b",
    r"\bmkfs(\.\w+)?\b",
    r"\bdd\b[^|]*\bof=/dev/",
    r"\b(shutdown|reboot|halt|poweroff)\b",
    r":\(\)\s*\{\s*:\|:&\s*\}\s*;",
    r"\bchmod\s+(-R\s+)?777\s+/(\s|$)",
    r">\s*/dev/(sd|nvme|hd)",
    r"\bformat\s+[a-zA-Z]:",
]

_READONLY_BASH = re.compile(
    r"^\s*(ls|pwd|cat|head|tail|wc|echo|which|whoami|date|"
    r"git\s+(status|diff|log|branch|show)|grep|find|rg|python3?\s+--version)\b"
)


def dangerous_command(command):
    """Return the matched pattern if `command` is on the denylist, else None."""
    for pat in _DANGEROUS:
        if re.search(pat, command or ""):
            return pat
    return None


def is_readonly_bash(command):
    cmd = (command or "").strip()
    # Chained/piped commands are not treated as read-only.
    if any(tok in cmd for tok in (";", "&&", "||", ">", "|")):
        return False
    return bool(_READONLY_BASH.match(cmd))


def check(mode, tool_name, args):
    """Return (allowed: bool, needs_approval: bool, reason: str)."""
    if tool_name == "bash":
        bad = dangerous_command(args.get("command", ""))
        if bad:
            return False, False, (
                "Blocked by FaithCode's dangerous-command denylist "
                f"(matched /{bad}/). Run it yourself if you really mean it."
            )
    if mode == "plan":
        if tool_name in ("write_file", "edit_file"):
            return False, False, "Plan mode is read-only: writes are blocked. Use /auto or /ask to allow edits."
        if tool_name == "bash" and not is_readonly_bash(args.get("command", "")):
            return False, False, "Plan mode is read-only: only read-only bash commands are allowed."
        return True, False, ""
    if mode == "ask" and tool_name in MUTATING_TOOLS:
        # Read-only bash does not need a prompt.
        if tool_name == "bash" and is_readonly_bash(args.get("command", "")):
            return True, False, ""
        return True, True, ""
    return True, False, ""  # auto, or a read-only tool
