"""Hand-off & scheduling: local task store, due-task runner, handoff files.

Schedules persist in .faithcode/schedules.json. `faithcode scheduler` runs
due tasks (loop with --watch, or once with --once for cron/Termux). Results
are written to .faithcode/schedule-results/ and a session is saved.
Handoffs are markdown task files in .faithcode/handoffs/ that another
session/agent can pick up with /handoff claim.
"""
import json
import re
import time
import uuid
from pathlib import Path


def parse_every(spec):
    """'30m', '2h', '1d', '90s' -> seconds."""
    m = re.fullmatch(r"(\d+)\s*([smhd])", (spec or "").strip().lower())
    if not m:
        raise ValueError("Interval must look like 90s, 30m, 2h, or 1d.")
    return int(m.group(1)) * {"s": 1, "m": 60, "h": 3600, "d": 86400}[m.group(2)]


def parse_at(spec, now=None):
    """ISO datetime or 'HH:MM' (today/tomorrow) -> epoch seconds."""
    now = now or time.time()
    spec = spec.strip()
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", spec)
    if m:
        lt = time.localtime(now)
        target = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday,
                              int(m.group(1)), int(m.group(2)), 0,
                              0, 0, -1))
        return target if target > now else target + 86400
    try:
        parsed = time.strptime(spec, "%Y-%m-%d %H:%M")
        return time.mktime(parsed)
    except ValueError:
        raise ValueError("Time must be HH:MM or 'YYYY-MM-DD HH:MM'.")


class ScheduleStore:
    def __init__(self, root):
        self.root = Path(root)
        self.path = self.root / ".faithcode" / "schedules.json"

    def _load(self):
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []

    def _save(self, items):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(items, indent=1), encoding="utf-8")

    def add(self, prompt, at=None, every=None):
        item = {"id": uuid.uuid4().hex[:8], "prompt": prompt,
                "next_run": at if at else time.time() + (every or 0),
                "every_seconds": every, "created": time.time(),
                "last_run": None, "runs": 0}
        items = self._load()
        items.append(item)
        self._save(items)
        return item

    def list(self):
        return self._load()

    def remove(self, schedule_id):
        items = self._load()
        kept = [i for i in items if not i["id"].startswith(schedule_id)]
        self._save(kept)
        return len(items) - len(kept)

    def due(self, now=None):
        now = now or time.time()
        return [i for i in self._load() if i["next_run"] <= now]

    def mark_ran(self, schedule_id, now=None):
        now = now or time.time()
        items = self._load()
        for item in items:
            if item["id"] == schedule_id:
                item["last_run"] = now
                item["runs"] += 1
                if item.get("every_seconds"):
                    item["next_run"] = now + item["every_seconds"]
                else:
                    item["next_run"] = float("inf")  # one-shot, done
        self._save(items)


def run_due(root, run_prompt, now=None):
    """Execute every due schedule via run_prompt(prompt)->text. Returns
    [(schedule, result_path), ...]."""
    store = ScheduleStore(root)
    results_dir = Path(root) / ".faithcode" / "schedule-results"
    results_dir.mkdir(parents=True, exist_ok=True)
    done = []
    for item in store.due(now):
        text = run_prompt(item["prompt"])
        stamp = time.strftime("%Y%m%d-%H%M%S")
        path = results_dir / f"{item['id']}-{stamp}.md"
        path.write_text(f"# Scheduled task {item['id']}\n\nPrompt: {item['prompt']}"
                        f"\n\n{text}\n", encoding="utf-8")
        store.mark_ran(item["id"], now)
        done.append((item, str(path)))
    return done


# ------------------------------------------------------------------ handoff
def create_handoff(root, task, context=""):
    folder = Path(root) / ".faithcode" / "handoffs"
    folder.mkdir(parents=True, exist_ok=True)
    hid = uuid.uuid4().hex[:8]
    path = folder / f"{hid}.md"
    path.write_text(
        f"# Handoff {hid}\n\nStatus: open\nCreated: "
        f"{time.strftime('%Y-%m-%d %H:%M')}\n\n## Task\n{task}\n\n"
        f"## Context\n{context or '(none)'}\n\n"
        "Pick this up with: /handoff claim " + hid + "\n",
        encoding="utf-8")
    return hid, str(path)


def list_handoffs(root):
    folder = Path(root) / ".faithcode" / "handoffs"
    if not folder.exists():
        return []
    out = []
    for f in sorted(folder.glob("*.md")):
        text = f.read_text(encoding="utf-8", errors="replace")
        status = "claimed" if "Status: claimed" in text else "open"
        task_line = ""
        if "## Task" in text:
            task_line = text.split("## Task", 1)[1].strip().splitlines()[0][:80]
        out.append({"id": f.stem, "status": status, "task": task_line,
                    "path": str(f)})
    return out


def claim_handoff(root, handoff_id):
    folder = Path(root) / ".faithcode" / "handoffs"
    matches = sorted(folder.glob(f"{handoff_id}*.md")) if folder.exists() else []
    if not matches:
        return None
    path = matches[0]
    text = path.read_text(encoding="utf-8", errors="replace")
    path.write_text(text.replace("Status: open", "Status: claimed"),
                    encoding="utf-8")
    return text
