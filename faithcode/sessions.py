"""Session persistence under .faithcode/sessions/<id>.json"""
import json
import time
import uuid
from pathlib import Path


class SessionStore:
    def __init__(self, root):
        self.dir = Path(root) / ".faithcode" / "sessions"

    def new_id(self):
        return time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]

    def save(self, session_id, messages, provider="", model="", title=""):
        self.dir.mkdir(parents=True, exist_ok=True)
        data = {"id": session_id, "provider": provider, "model": model,
                "title": title, "updated": time.time(), "messages": messages}
        (self.dir / f"{session_id}.json").write_text(
            json.dumps(data, indent=1), encoding="utf-8")
        return session_id

    def load(self, session_id):
        path = self.dir / f"{session_id}.json"
        if not path.exists():
            matches = sorted(self.dir.glob(f"{session_id}*.json")) if self.dir.exists() else []
            if not matches:
                return None
            path = matches[-1]
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def latest(self):
        items = self.list()
        return self.load(items[-1]["id"]) if items else None

    def list(self):
        out = []
        if self.dir.exists():
            for f in sorted(self.dir.glob("*.json"), key=lambda p: p.stat().st_mtime):
                try:
                    d = json.loads(f.read_text(encoding="utf-8"))
                    first_user = next((m.get("content", "") for m in d.get("messages", [])
                                       if m.get("role") == "user"), "")
                    out.append({"id": d["id"], "updated": d.get("updated", 0),
                                "provider": d.get("provider", ""),
                                "model": d.get("model", ""),
                                "title": d.get("title") or str(first_user)[:60],
                                "messages": len(d.get("messages", []))})
                except (OSError, ValueError, KeyError):
                    continue
        return out
