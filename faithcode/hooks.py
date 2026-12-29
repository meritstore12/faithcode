"""Lifecycle hooks from .faithcode/settings.json.

Format (Claude-Code-style event names, original implementation):
  {"hooks": {"PreToolUse": [{"command": "..."}], "Stop": ["..."]}}
Each hook receives a JSON payload on stdin. A non-zero exit from a
PreToolUse (or UserPromptSubmit) hook blocks the action; its stderr/stdout
is shown as the reason.
"""
import json
import subprocess

EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop")


class HookRunner:
    def __init__(self, hooks_config, cwd="."):
        self.config = hooks_config or {}
        self.cwd = cwd

    def commands_for(self, event):
        cmds = []
        for entry in self.config.get(event, []) or []:
            if isinstance(entry, str):
                cmds.append(entry)
            elif isinstance(entry, dict) and entry.get("command"):
                cmds.append(entry["command"])
        return cmds

    def run(self, event, payload):
        """Return (allowed, message). Runs every hook for the event."""
        for cmd in self.commands_for(event):
            try:
                proc = subprocess.run(
                    cmd, shell=True, cwd=self.cwd, timeout=30,
                    input=json.dumps({"event": event, **payload}),
                    capture_output=True, text=True)
            except (OSError, subprocess.TimeoutExpired) as e:
                return False, f"Hook failed to run ({cmd}): {e}"
            if proc.returncode != 0:
                reason = (proc.stderr or proc.stdout or "").strip()
                return False, (f"Blocked by {event} hook `{cmd}`"
                               + (f": {reason}" if reason else ""))
        return True, ""

    def describe(self):
        lines = []
        for event in EVENTS:
            for cmd in self.commands_for(event):
                lines.append(f"{event}: {cmd}")
        return "\n".join(lines) if lines else (
            "No hooks configured. Add them under \"hooks\" in "
            ".faithcode/settings.json (events: " + ", ".join(EVENTS) + ").")
