"""Cross-session user memory (~/.faithcode/memory.md) and style presets."""
import os
from pathlib import Path

STYLES = {
    "concise": "Style: be concise. Short answers, minimal preamble, "
               "code and commands over explanation.",
    "detailed": "Style: be detailed. Explain reasoning, trade-offs, and "
                "next steps; teach as you go.",
    "normal": "",
}


def memory_path():
    override = os.environ.get("FAITHCODE_HOME")
    base = Path(override) if override else Path.home() / ".faithcode"
    return base / "memory.md"


def read_memory():
    try:
        return memory_path().read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def remember(text):
    path = memory_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(f"- {text.strip()}\n")
    return str(path)


def style_text(name_or_path):
    """Preset name, or a path to a custom style/instructions file."""
    if name_or_path in STYLES:
        return STYLES[name_or_path]
    path = Path(name_or_path).expanduser()
    if path.is_file():
        return "Style instructions:\n" + path.read_text(
            encoding="utf-8", errors="replace")[:8000]
    raise ValueError(f"Unknown style {name_or_path!r}. Use concise, detailed, "
                     "normal, or a path to a style file.")
