"""Agent tools. File tools are confined to the project root unless
--allow-outside. Every write/edit snapshots a checkpoint first.
"""
import fnmatch
import json
import os
import re
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

from . import data_analysis, generators

MAX_READ = 100000
MAX_OUTPUT = 20000
FETCH_CAP = 200000
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv",
             ".faithcode", ".claude"}


class ToolError(Exception):
    pass


class BackgroundTasks:
    def __init__(self, cwd):
        self.cwd = cwd
        self.tasks = {}
        self._next = 1
        self._lock = threading.Lock()

    def start(self, command):
        with self._lock:
            task_id = str(self._next)
            self._next += 1
        proc = subprocess.Popen(command, shell=True, cwd=self.cwd,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True)
        task = {"id": task_id, "command": command, "proc": proc,
                "output": [], "started": time.time()}
        self.tasks[task_id] = task

        def pump():
            try:
                for line in proc.stdout:
                    task["output"].append(line)
            except Exception:
                pass

        threading.Thread(target=pump, daemon=True).start()
        return task_id

    def status(self, task_id):
        task = self.tasks.get(str(task_id))
        if not task:
            return None
        code = task["proc"].poll()
        return {"id": task["id"], "command": task["command"],
                "running": code is None, "exit_code": code,
                "output": "".join(task["output"])[-MAX_OUTPUT:]}

    def kill(self, task_id):
        task = self.tasks.get(str(task_id))
        if not task:
            return f"No background task {task_id}"
        if task["proc"].poll() is None:
            task["proc"].terminate()
            return f"Killed background task {task_id}"
        return f"Task {task_id} already finished (exit {task['proc'].poll()})"

    def describe(self):
        if not self.tasks:
            return "No background tasks."
        lines = []
        for task_id in self.tasks:
            s = self.status(task_id)
            state = "running" if s["running"] else f"exit {s['exit_code']}"
            lines.append(f"[{s['id']}] {state}: {s['command']}")
        return "\n".join(lines)


class ToolContext:
    def __init__(self, root, allow_outside=False, checkpoints=None,
                 agent_runner=None):
        self.root = Path(root).resolve()
        self.allow_outside = allow_outside
        self.checkpoints = checkpoints
        self.agent_runner = agent_runner  # callable(name, task) -> str
        self.background = BackgroundTasks(str(self.root))

    def resolve(self, path):
        candidate = Path(path)
        if not candidate.is_absolute():
            candidate = self.root / candidate
        candidate = candidate.resolve()
        if not self.allow_outside:
            try:
                candidate.relative_to(self.root)
            except ValueError:
                raise ToolError(
                    f"Path {path!r} is outside the project root {self.root}. "
                    "Re-run with --allow-outside if you really mean it.")
        return candidate


def _truncate(text, cap=MAX_OUTPUT):
    text = text or ""
    return text if len(text) <= cap else text[:cap] + "\n... (truncated)"


# --------------------------------------------------------------- tool impls
def _read_file(ctx, args):
    path = ctx.resolve(args["path"])
    if not path.is_file():
        raise ToolError(f"File not found: {args['path']}")
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    start = int(args.get("offset") or 1)
    limit = int(args.get("limit") or 2000)
    numbered = [f"{i}\t{line}" for i, line in
                enumerate(lines[start - 1:start - 1 + limit], start=start)]
    return _truncate("\n".join(numbered), MAX_READ) or "(empty file)"


def _write_file(ctx, args):
    path = ctx.resolve(args["path"])
    if ctx.checkpoints:
        ctx.checkpoints.ensure_snapshot(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    content = args.get("content", "")
    path.write_text(content, encoding="utf-8")
    return f"Wrote {len(content)} chars to {args['path']}"


def _edit_file(ctx, args):
    path = ctx.resolve(args["path"])
    if not path.is_file():
        raise ToolError(f"File not found: {args['path']}")
    text = path.read_text(encoding="utf-8", errors="replace")
    old, new = args.get("old_text", ""), args.get("new_text", "")
    count = text.count(old)
    if count == 0:
        raise ToolError(f"old_text not found in {args['path']} - read the file first.")
    if count > 1 and not args.get("replace_all"):
        raise ToolError(f"old_text appears {count} times in {args['path']}; "
                        "add surrounding context or set replace_all.")
    if ctx.checkpoints:
        ctx.checkpoints.ensure_snapshot(path)
    path.write_text(text.replace(old, new) if args.get("replace_all")
                    else text.replace(old, new, 1), encoding="utf-8")
    return f"Edited {args['path']} ({count if args.get('replace_all') else 1} replacement)"


def _walk(ctx, base):
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in sorted(filenames):
            yield Path(dirpath) / name


def _list_files(ctx, args):
    base = ctx.resolve(args.get("path") or ".")
    if base.is_file():
        return str(base.relative_to(ctx.root)) if not ctx.allow_outside else str(base)
    if not base.exists():
        raise ToolError(f"Path not found: {args.get('path')}")
    out = []
    for f in _walk(ctx, base):
        try:
            out.append(str(f.relative_to(ctx.root)))
        except ValueError:
            out.append(str(f))
        if len(out) >= 500:
            out.append("... (truncated at 500)")
            break
    return "\n".join(out) or "(no files)"


def _glob(ctx, args):
    pattern = args["pattern"]
    out = []
    for f in _walk(ctx, ctx.root):
        rel = str(f.relative_to(ctx.root))
        if fnmatch.fnmatch(rel, pattern) or fnmatch.fnmatch(f.name, pattern):
            out.append(rel)
    return "\n".join(out[:500]) or "(no matches)"


def _grep(ctx, args):
    pattern = args["pattern"]
    try:
        regex = re.compile(pattern, re.I if args.get("ignore_case") else 0)
    except re.error as e:
        raise ToolError(f"Bad regex: {e}")
    base = ctx.resolve(args.get("path") or ".")
    files = [base] if base.is_file() else list(_walk(ctx, base))
    out = []
    for f in files:
        try:
            if f.stat().st_size > 1_000_000:
                continue
            for i, line in enumerate(
                    f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if regex.search(line):
                    try:
                        rel = f.relative_to(ctx.root)
                    except ValueError:
                        rel = f
                    out.append(f"{rel}:{i}: {line.strip()[:200]}")
                    if len(out) >= 200:
                        return "\n".join(out) + "\n... (truncated)"
        except OSError:
            continue
    return "\n".join(out) or "(no matches)"


def _bash(ctx, args):
    command = args["command"]
    if args.get("run_in_background"):
        task_id = ctx.background.start(command)
        return f"Started background task {task_id}: {command} (check with /task {task_id})"
    timeout = min(int(args.get("timeout") or 120), 600)
    cwd = ctx.resolve(args["cwd"]) if args.get("cwd") else ctx.root
    try:
        proc = subprocess.run(command, shell=True, cwd=str(cwd), timeout=timeout,
                              capture_output=True, text=True)
    except subprocess.TimeoutExpired:
        raise ToolError(f"Command timed out after {timeout}s: {command}")
    output = (proc.stdout or "") + (("\n[stderr]\n" + proc.stderr) if proc.stderr else "")
    return _truncate(f"exit {proc.returncode}\n{output}".strip())


def _git(ctx, subcommand):
    try:
        proc = subprocess.run(["git"] + subcommand, cwd=str(ctx.root),
                              capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ToolError(f"git failed: {e}")
    out = (proc.stdout or proc.stderr or "").strip()
    if proc.returncode != 0 and "not a git repository" in out:
        return "Not a git repository (run: git init)."
    return _truncate(out) or "(clean / no output)"


def _git_diff(ctx, args):
    diff = _git(ctx, ["diff"] + (["--staged"] if args.get("staged") else []))
    if args.get("staged") or "Not a git" in diff:
        return diff
    untracked = _git(ctx, ["ls-files", "--others", "--exclude-standard"])
    parts = []
    if diff and not diff.startswith("("):
        parts.append(diff)
    if untracked and not untracked.startswith("("):
        parts.append("Untracked files:\n" + untracked)
    return "\n\n".join(parts) or "(clean / no output)"


def _fetch_url(ctx, args):
    url = args["url"]
    if not url.startswith(("http://", "https://")):
        raise ToolError("Only http/https URLs can be fetched.")
    req = urllib.request.Request(url, headers={"User-Agent": "FaithCode/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read(FETCH_CAP + 1)
    except Exception as e:
        raise ToolError(f"Fetch failed for {url}: {e}")
    text = raw[:FETCH_CAP].decode("utf-8", "replace")
    if "<html" in text[:2000].lower():
        text = re.sub(r"(?is)<(script|style).*?</\1>", " ", text)
        text = re.sub(r"(?s)<[^>]+>", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
    return _truncate(text, 30000)


def _agent(ctx, args):
    if ctx.agent_runner is None:
        raise ToolError("Subagents are not available in this context.")
    return ctx.agent_runner(args.get("name", "explorer"), args.get("task", ""))


def _create_document(ctx, args):
    path = ctx.resolve(args["path"])
    if ctx.checkpoints:
        ctx.checkpoints.ensure_snapshot(path)
    return "Created document: " + generators.create_document(
        path, args.get("title", "Untitled"), args.get("body", ""))


def _create_sheet(ctx, args):
    path = ctx.resolve(args["path"])
    if ctx.checkpoints:
        ctx.checkpoints.ensure_snapshot(path)
    rows = args.get("rows") or []
    return "Created sheet: " + generators.create_sheet(path, rows)


def _create_slides(ctx, args):
    path = ctx.resolve(args["path"])
    if ctx.checkpoints:
        ctx.checkpoints.ensure_snapshot(path)
    return "Created slides: " + generators.create_slides(
        path, args.get("title", "Slides"), args.get("slides") or [])


def _analyze_data(ctx, args):
    path = ctx.resolve(args["path"])
    result = data_analysis.analyze(path, group_by=args.get("group_by"))
    return result["text"]


def _science(ctx, args):
    action = args.get("action", "")
    if action == "convert":
        value = data_analysis.convert_units(
            float(args["value"]), args["from_unit"], args["to_unit"])
        return f"{args['value']} {args['from_unit']} = {value} {args['to_unit']}"
    if action == "stats":
        return json.dumps(data_analysis.basic_stats(args.get("values") or []), indent=1)
    if action == "chart":
        svg = data_analysis.svg_bar_chart(
            args.get("title", "Chart"), args.get("labels") or [],
            args.get("values") or [])
        path = ctx.resolve(args.get("path") or "chart.svg")
        path.write_text(svg, encoding="utf-8")
        return f"Chart written to {path}"
    raise ToolError("science action must be convert, stats, or chart")


IMPLS = {
    "read_file": _read_file, "write_file": _write_file, "edit_file": _edit_file,
    "list_files": _list_files, "glob": _glob, "grep": _grep, "bash": _bash,
    "git_status": lambda ctx, a: _git(ctx, ["status", "--short", "--branch"]),
    "git_diff": lambda ctx, a: _git_diff(ctx, a),
    "fetch_url": _fetch_url, "agent": _agent,
    "create_document": _create_document, "create_sheet": _create_sheet,
    "create_slides": _create_slides, "analyze_data": _analyze_data,
    "science": _science,
}


def _def(name, description, properties, required):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties,
                       "required": required}}}


_S = {"type": "string"}
TOOL_DEFINITIONS = [
    _def("read_file", "Read a text file with line numbers",
         {"path": _S, "offset": {"type": "integer"}, "limit": {"type": "integer"}},
         ["path"]),
    _def("write_file", "Create or overwrite a file with full content",
         {"path": _S, "content": _S}, ["path", "content"]),
    _def("edit_file", "Replace exact old_text with new_text in a file",
         {"path": _S, "old_text": _S, "new_text": _S,
          "replace_all": {"type": "boolean"}}, ["path", "old_text", "new_text"]),
    _def("list_files", "List files under a directory", {"path": _S}, []),
    _def("glob", "Find files matching a glob pattern", {"pattern": _S}, ["pattern"]),
    _def("grep", "Search file contents with a regex",
         {"pattern": _S, "path": _S, "ignore_case": {"type": "boolean"}}, ["pattern"]),
    _def("bash", "Run a shell command in the project root",
         {"command": _S, "timeout": {"type": "integer"}, "cwd": _S,
          "run_in_background": {"type": "boolean"}}, ["command"]),
    _def("git_status", "Show git status", {}, []),
    _def("git_diff", "Show git diff", {"staged": {"type": "boolean"}}, []),
    _def("fetch_url", "Fetch a web page as text (size-capped)", {"url": _S}, ["url"]),
    _def("agent", "Delegate a task to a named subagent in a fresh context",
         {"name": _S, "task": _S}, ["name", "task"]),
    _def("create_document", "Create a Markdown or HTML document file",
         {"path": _S, "title": _S, "body": _S}, ["path", "title", "body"]),
    _def("create_sheet", "Create a CSV or XLSX spreadsheet from rows",
         {"path": _S, "rows": {"type": "array",
                               "items": {"type": "array", "items": {}}}},
         ["path", "rows"]),
    _def("create_slides", "Create a PPTX or HTML slide deck",
         {"path": _S, "title": _S, "slides": {"type": "array", "items": {
             "type": "object", "properties": {
                 "title": _S, "bullets": {"type": "array", "items": _S}}}}},
         ["path", "title", "slides"]),
    _def("analyze_data", "Analyze a CSV/JSON file locally: stats, group-by, correlations",
         {"path": _S, "group_by": _S}, ["path"]),
    _def("science", "Unit conversion, basic stats, or SVG chart (action=convert|stats|chart)",
         {"action": _S, "value": {"type": "number"}, "from_unit": _S,
          "to_unit": _S, "values": {"type": "array", "items": {"type": "number"}},
          "labels": {"type": "array", "items": _S}, "title": _S, "path": _S},
         ["action"]),
]


def execute_tool(ctx, name, args):
    """Run a tool; always returns a string (errors included, model-readable)."""
    impl = IMPLS.get(name)
    if impl is None:
        return f"Error: unknown tool {name!r}"
    try:
        return str(impl(ctx, args or {}))
    except ToolError as e:
        return f"Error: {e}"
    except Exception as e:  # never crash the agent loop on a tool
        return f"Error: {type(e).__name__}: {e}"
