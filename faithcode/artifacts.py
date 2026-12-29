"""Artifacts: versioned generated files under .faithcode/artifacts/.

A model can emit a fenced block like:
    ```artifact:html title="Landing page"
    <html>...</html>
    ```
FaithCode saves it as <slug>/v<N>.<ext> plus a meta.json, so iterating
creates new versions instead of overwriting. The web UI previews them
(HTML in a sandboxed iframe) and offers downloads.
"""
import json
import re
import time
from pathlib import Path

EXTENSIONS = {"html": "html", "svg": "svg", "markdown": "md", "md": "md",
              "code": "txt", "python": "py", "javascript": "js",
              "csv": "csv", "json": "json", "text": "txt", "mermaid": "mmd"}

_ARTIFACT_RE = re.compile(
    r"```artifact(?::(\w+))?(?:\s+title=\"([^\"]*)\")?\s*\n(.*?)```",
    re.S)


def slugify(title):
    slug = re.sub(r"[^a-z0-9]+", "-", (title or "artifact").lower()).strip("-")
    return slug[:50] or "artifact"


class ArtifactStore:
    def __init__(self, root):
        self.dir = Path(root) / ".faithcode" / "artifacts"

    def save(self, title, kind, content):
        kind = (kind or "markdown").lower()
        ext = EXTENSIONS.get(kind, "txt")
        slug = slugify(title)
        folder = self.dir / slug
        folder.mkdir(parents=True, exist_ok=True)
        versions = sorted(folder.glob(f"v*.{ext}"))
        number = len(versions) + 1
        path = folder / f"v{number}.{ext}"
        path.write_text(content, encoding="utf-8")
        meta = {"slug": slug, "title": title or slug, "kind": kind,
                "ext": ext, "latest": number, "updated": time.time()}
        (folder / "meta.json").write_text(json.dumps(meta, indent=1),
                                          encoding="utf-8")
        return {**meta, "version": number, "path": str(path)}

    def list(self):
        out = []
        if self.dir.exists():
            for meta_file in sorted(self.dir.glob("*/meta.json")):
                try:
                    out.append(json.loads(meta_file.read_text(encoding="utf-8")))
                except (OSError, ValueError):
                    continue
        return out

    def read(self, slug, version=None):
        folder = self.dir / slugify(slug)
        try:
            meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        number = version or meta["latest"]
        path = folder / f"v{number}.{meta['ext']}"
        if not path.exists():
            return None
        return {**meta, "version": number,
                "content": path.read_text(encoding="utf-8", errors="replace"),
                "path": str(path)}


def extract_artifacts(text, store):
    """Save every artifact block in `text`; return (clean_text, [saved...])."""
    saved = []

    def repl(match):
        kind = match.group(1) or "markdown"
        title = match.group(2) or f"{kind} artifact"
        info = store.save(title, kind, match.group(3).strip() + "\n")
        saved.append(info)
        return (f"[artifact saved: {info['title']} v{info['version']} "
                f"({info['path']}) - preview it in the web UI or /artifact]")

    return _ARTIFACT_RE.sub(repl, text or ""), saved
