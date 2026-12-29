"""The agent loop: model <-> tools, with permissions, hooks, checkpoints,
context compaction, usage tracking, and artifact extraction.
"""
import json

from . import permissions
from .artifacts import extract_artifacts
from .context import compact_messages, estimate_tokens, expand_mentions
from .tools import TOOL_DEFINITIONS, execute_tool
from .ui import Spinner, diff_preview

SYSTEM_PROMPT = """You are FaithCode, a terminal coding agent working in the user's project.
You can read, write and edit files, search code, run shell commands, use git,
fetch URLs, delegate to subagents, and create documents, sheets and slides.
Work step by step: explore before editing, make the smallest correct change,
then verify (run tests/commands) when possible. Explain briefly what you did.
To create a previewable artifact (HTML/SVG/code/markdown), emit a fenced block:
```artifact:html title="Short title"
...content...
```
Never claim a file was changed unless a tool call succeeded."""


class Agent:
    def __init__(self, provider, tool_ctx, settings=None, hooks=None,
                 permission_mode="ask", approval=None, system_extra="",
                 mcp=None, usage=None, artifact_store=None, effort="medium",
                 depth=0, allowed_tools=None, on_event=None):
        self.provider = provider
        self.ctx = tool_ctx
        self.settings = settings or {}
        self.hooks = hooks
        self.permission_mode = permission_mode
        self.approval = approval  # callable(tool, args, preview) -> bool
        self.mcp = mcp
        self.usage = usage
        self.artifact_store = artifact_store
        self.effort = effort
        self.depth = depth
        self.allowed_tools = allowed_tools
        self.on_event = on_event or (lambda kind, text: None)
        system = SYSTEM_PROMPT
        if system_extra:
            system += "\n\n" + system_extra
        self.messages = [{"role": "system", "content": system}]
        self.tool_records = []
        self.stop_requested = False

    # ------------------------------------------------------------------ util
    def tool_definitions(self):
        defs = TOOL_DEFINITIONS
        if self.allowed_tools:
            defs = [d for d in defs
                    if d["function"]["name"] in self.allowed_tools]
        if self.depth >= 2:
            defs = [d for d in defs if d["function"]["name"] != "agent"]
        if self.mcp is not None and self.depth == 0:
            defs = defs + self.mcp.tool_definitions()
        return defs

    def context_percent(self):
        threshold = int(self.settings.get("compact_threshold_tokens") or 80000)
        return min(100.0, 100.0 * estimate_tokens(self.messages) / max(threshold, 1))

    def maybe_compact(self):
        threshold = int(self.settings.get("compact_threshold_tokens") or 80000)
        if estimate_tokens(self.messages) > threshold:
            self.messages = compact_messages(self.messages, provider=self.provider)
            self.on_event("info", "Context auto-compacted.")
            return True
        return False

    def compact(self):
        self.messages = compact_messages(self.messages, provider=self.provider,
                                         keep_last=4)

    # ------------------------------------------------------------------- run
    def run(self, prompt, expand=True):
        """One user turn. Returns the assistant's final text."""
        if expand and isinstance(prompt, str):
            prompt = expand_mentions(prompt, self.ctx.root)
        if self.hooks:
            allowed, message = self.hooks.run(
                "UserPromptSubmit", {"prompt": str(prompt)[:4000]})
            if not allowed:
                return message
        if self.ctx.checkpoints:
            self.ctx.checkpoints.begin_turn()
        self.messages.append({"role": "user", "content": prompt})
        self.maybe_compact()
        max_iter = int(self.settings.get("max_iterations") or 25)
        final = ""
        for _ in range(max_iter):
            if self.stop_requested:
                final = "Stopped by user."
                break
            with Spinner(f"{self.provider.name}:{self.provider.model}"):
                result = self.provider.chat(
                    self.messages, tools=self.tool_definitions(),
                    effort=self.effort)
            if self.usage:
                self.usage.record(result.get("_provider", self.provider.name),
                                  result.get("_model", self.provider.model),
                                  result.get("usage"))
            tool_calls = result.get("tool_calls") or []
            content = result.get("content") or ""
            assistant_msg = {"role": "assistant", "content": content}
            if tool_calls:
                assistant_msg["tool_calls"] = tool_calls
            self.messages.append(assistant_msg)
            if not tool_calls:
                final = content
                break
            for call in tool_calls:
                fn = call.get("function") or {}
                name = fn.get("name", "")
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except ValueError:
                    args = {}
                output = self._execute(name, args)
                self.tool_records.append({"tool": name, "args": args,
                                          "output": output[:1000]})
                self.messages.append({
                    "role": "tool", "tool_call_id": call.get("id", "call_1"),
                    "name": name, "content": output})
        else:
            final = (f"Stopped after {max_iter} tool iterations. "
                     "Ask me to continue if the task is not finished.")
        if self.artifact_store and final:
            final, _saved = extract_artifacts(final, self.artifact_store)
            self.messages[-1]["content"] = final
        if self.hooks:
            self.hooks.run("Stop", {"response": final[:2000]})
        return final

    def _execute(self, name, args):
        self.on_event("tool", f"{name}({json.dumps(args)[:160]})")
        if self.hooks:
            allowed, message = self.hooks.run(
                "PreToolUse", {"tool": name, "args": args})
            if not allowed:
                return message
        allowed, needs_approval, reason = permissions.check(
            self.permission_mode, name, args)
        if not allowed:
            return f"Error: {reason}"
        if needs_approval:
            preview = self._preview(name, args)
            if self.approval is None or not self.approval(name, args, preview):
                return ("Error: user did not approve this action. "
                        "Ask what they would prefer instead.")
        if name.startswith("mcp__") and self.mcp is not None:
            output = self.mcp.call(name, args)
        else:
            output = execute_tool(self.ctx, name, args)
        if self.hooks:
            self.hooks.run("PostToolUse",
                           {"tool": name, "args": args, "output": output[:2000]})
        return output

    def _preview(self, name, args):
        if name in ("write_file", "edit_file"):
            try:
                path = self.ctx.resolve(args.get("path", ""))
                old = path.read_text(encoding="utf-8", errors="replace") \
                    if path.exists() else ""
            except Exception:
                old = ""
            if name == "write_file":
                return diff_preview(args.get("path", ""), old,
                                    args.get("content", ""))
            return diff_preview(args.get("path", ""), old,
                                old.replace(args.get("old_text", ""),
                                            args.get("new_text", ""), 1))
        if name == "bash":
            return f"$ {args.get('command', '')}"
        return json.dumps(args, indent=1)[:1000]
