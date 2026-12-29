"""Project memory files, @file mentions, token estimates, compaction."""
import re
from pathlib import Path

MEMORY_FILES = ("FAITHCODE.md", "AGENTS.md", "CLAUDE.md")
MENTION_CAP = 20000


def load_project_memory(root):
    """Return (combined_text, [filenames loaded])."""
    parts, loaded = [], []
    for name in MEMORY_FILES:
        path = Path(root) / name
        try:
            text = path.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            continue
        if text:
            parts.append(f"--- Project instructions from {name} ---\n{text[:20000]}")
            loaded.append(name)
    return "\n\n".join(parts), loaded


def expand_mentions(prompt, root):
    """Inline @path/to/file contents (capped) when the file exists in root."""
    root = Path(root).resolve()

    def repl(match):
        rel = match.group(1).rstrip(".,;:)")
        candidate = (root / rel).resolve()
        try:
            candidate.relative_to(root)
        except ValueError:
            return match.group(0)
        if not candidate.is_file():
            return match.group(0)
        try:
            text = candidate.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return match.group(0)
        truncated = text[:MENTION_CAP]
        note = "\n... (truncated)" if len(text) > MENTION_CAP else ""
        return f"\n--- @{rel} ---\n{truncated}{note}\n--- end @{rel} ---\n"

    return re.sub(r"@([\w./\-]+)", repl, prompt)


def estimate_tokens(messages):
    chars = 0
    for m in messages:
        content = m.get("content") or ""
        chars += len(content) if isinstance(content, str) else len(str(content))
        for tc in m.get("tool_calls") or []:
            chars += len(str(tc))
    return max(1, chars // 4)


def context_breakdown(messages, tool_count=0):
    system = [m for m in messages if m.get("role") == "system"]
    rest = [m for m in messages if m.get("role") != "system"]
    return {
        "system_tokens": estimate_tokens(system) if system else 0,
        "conversation_tokens": estimate_tokens(rest) if rest else 0,
        "total_tokens": estimate_tokens(messages) if messages else 0,
        "messages": len(messages),
        "tools": tool_count,
    }


def compact_messages(messages, provider=None, keep_last=6):
    """Summarise older turns. Uses the model when available; otherwise a
    deterministic truncation summary. Returns the new message list."""
    system = [m for m in messages if m.get("role") == "system"][:1]
    rest = [m for m in messages if m.get("role") != "system"]
    if len(rest) <= keep_last:
        return messages
    older, recent = rest[:-keep_last], rest[-keep_last:]
    transcript = "\n".join(
        f"{m.get('role')}: {str(m.get('content', ''))[:1000]}" for m in older)
    summary = None
    if provider is not None:
        try:
            result = provider.chat([{"role": "user", "content":
                "Summarize the following conversation compactly, keeping "
                "decisions, file paths, and open tasks:\n" + transcript[:30000]}])
            summary = (result.get("content") or "").strip() or None
        except Exception:
            summary = None
    if not summary:
        lines = [f"- {m.get('role')}: {str(m.get('content', ''))[:200]}"
                 for m in older]
        summary = ("[compacted summary - deterministic truncation]\n"
                   + "\n".join(lines[:40]))
    return system + [{"role": "user",
                      "content": "Summary of earlier conversation:\n" + summary}] + recent
