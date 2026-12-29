"""Checkpoints: snapshot a file's prior content before its first edit in a
turn (or after /checkpoint), so /rewind can restore it. Stored under
.faithcode/checkpoints/ as JSON with base64 contents (binary-safe)."""
import base64
import json
import time
import uuid
from pathlib import Path


class CheckpointManager:
    def __init__(self, root):
        self.root = Path(root)
        self.dir = self.root / ".faithcode" / "checkpoints"
        self._active = None        # dict being filled
        self._pending_label = None

    def _save(self, cp):
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / f"{cp['id']}.json").write_text(
            json.dumps(cp, indent=1), encoding="utf-8")

    def begin_turn(self):
        # A labelled checkpoint created via /checkpoint stays active for the
        # next edits; otherwise start a fresh lazy auto-checkpoint.
        if self._active and self._active.get("label") and not self._active["files"]:
            return
        self._active = None

    def create(self, label=""):
        cp = {"id": uuid.uuid4().hex[:8], "label": label,
              "created": time.time(), "files": {}}
        self._save(cp)
        self._active = cp
        return cp

    def ensure_snapshot(self, path):
        """Record current content of `path` before it is modified."""
        path = Path(path)
        try:
            rel = str(path.resolve().relative_to(self.root.resolve()))
        except ValueError:
            rel = str(path)
        if self._active is None:
            self._active = {"id": uuid.uuid4().hex[:8], "label": "auto",
                            "created": time.time(), "files": {}}
        if rel in self._active["files"]:
            return
        if path.exists() and path.is_file():
            self._active["files"][rel] = base64.b64encode(
                path.read_bytes()).decode("ascii")
        else:
            self._active["files"][rel] = None
        self._save(self._active)

    def list(self):
        out = []
        if self.dir.exists():
            for f in sorted(self.dir.glob("*.json"),
                            key=lambda p: p.stat().st_mtime):
                try:
                    cp = json.loads(f.read_text(encoding="utf-8"))
                    out.append({"id": cp["id"], "label": cp.get("label", ""),
                                "created": cp.get("created", 0),
                                "files": sorted(cp.get("files", {}))})
                except (OSError, ValueError):
                    continue
        return out

    def rewind(self, checkpoint_id=None):
        """Restore files from a checkpoint (default: latest with files)."""
        candidates = self.list()
        if checkpoint_id:
            match = [c for c in candidates if c["id"].startswith(checkpoint_id)]
            if not match:
                return f"No checkpoint matching {checkpoint_id!r}. Use /checkpoint to list."
            target = match[-1]
        else:
            with_files = [c for c in candidates if c["files"]]
            if not with_files:
                return "No checkpoint with file snapshots to rewind to."
            target = with_files[-1]
        cp = json.loads((self.dir / f"{target['id']}.json").read_text(encoding="utf-8"))
        restored = []
        for rel, encoded in cp["files"].items():
            dest = self.root / rel
            if encoded is None:
                if dest.exists():
                    dest.unlink()
                restored.append(f"deleted {rel} (did not exist at checkpoint)")
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(base64.b64decode(encoded))
                restored.append(f"restored {rel}")
        self._active = None
        return (f"Rewound to checkpoint {target['id']}"
                f"{' (' + target['label'] + ')' if target['label'] else ''}:\n"
                + "\n".join(restored))
