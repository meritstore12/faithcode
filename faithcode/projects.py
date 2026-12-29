"""Projects: unlimited local projects (no Pro-style cap), each with custom
instructions + a knowledge folder auto-loaded into context. Export/import
as zip is the sharing/collaboration path (send the zip to a teammate).
"""
import json
import re
import time
import zipfile
from pathlib import Path

from .artifacts import slugify

KNOWLEDGE_CAP = 30000


class ProjectStore:
    """Projects live in <root>/.faithcode/projects/<slug>/."""

    def __init__(self, root):
        self.root = Path(root)
        self.dir = self.root / ".faithcode" / "projects"
        self.active_file = self.root / ".faithcode" / "active_project.txt"

    def create(self, name, instructions=""):
        slug = slugify(name)
        folder = self.dir / slug
        (folder / "knowledge").mkdir(parents=True, exist_ok=True)
        meta = {"name": name, "slug": slug, "created": time.time()}
        (folder / "project.json").write_text(json.dumps(meta, indent=1),
                                             encoding="utf-8")
        (folder / "instructions.md").write_text(
            instructions or f"# {name}\n\nCustom instructions for this project.\n",
            encoding="utf-8")
        return meta

    def list(self):
        out = []
        if self.dir.exists():
            for meta_file in sorted(self.dir.glob("*/project.json")):
                try:
                    out.append(json.loads(meta_file.read_text(encoding="utf-8")))
                except (OSError, ValueError):
                    continue
        return out

    def get(self, slug):
        folder = self.dir / slugify(slug)
        try:
            return json.loads((folder / "project.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def delete(self, slug):
        import shutil
        folder = self.dir / slugify(slug)
        if not folder.exists():
            return False
        shutil.rmtree(folder)
        if self.active() == slugify(slug):
            self.set_active(None)
        return True

    def set_active(self, slug):
        self.active_file.parent.mkdir(parents=True, exist_ok=True)
        if slug:
            self.active_file.write_text(slugify(slug), encoding="utf-8")
        elif self.active_file.exists():
            self.active_file.unlink()

    def active(self):
        try:
            slug = self.active_file.read_text(encoding="utf-8").strip()
            return slug if self.get(slug) else None
        except OSError:
            return None

    def context_text(self, slug=None):
        """Custom instructions + knowledge files, capped."""
        slug = slug or self.active()
        if not slug:
            return ""
        folder = self.dir / slugify(slug)
        parts = []
        try:
            instructions = (folder / "instructions.md").read_text(
                encoding="utf-8", errors="replace").strip()
            if instructions:
                parts.append(f"--- Project instructions ({slug}) ---\n{instructions}")
        except OSError:
            pass
        knowledge = folder / "knowledge"
        total = 0
        if knowledge.exists():
            for f in sorted(knowledge.rglob("*")):
                if not f.is_file() or total >= KNOWLEDGE_CAP:
                    continue
                try:
                    text = f.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                chunk = text[:KNOWLEDGE_CAP - total]
                total += len(chunk)
                parts.append(f"--- Project knowledge: {f.name} ---\n{chunk}")
        return "\n\n".join(parts)

    def export_zip(self, slug, dest):
        folder = self.dir / slugify(slug)
        if not folder.exists():
            raise ValueError(f"No project {slug!r}")
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(folder.rglob("*")):
                if f.is_file():
                    z.write(f, f.relative_to(self.dir))
        return str(dest)

    def import_zip(self, src):
        with zipfile.ZipFile(src) as z:
            names = z.namelist()
            # Zip-slip guard: only plain relative paths inside projects dir.
            for name in names:
                if name.startswith(("/", "\\")) or ".." in Path(name).parts:
                    raise ValueError(f"Unsafe path in zip: {name}")
            self.dir.mkdir(parents=True, exist_ok=True)
            z.extractall(self.dir)
        slugs = sorted({Path(n).parts[0] for n in names if "/" in n})
        return slugs[0] if slugs else None
