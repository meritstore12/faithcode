"""Terminal UX helpers: colors (TTY only), diffs, status line. Stdlib only."""
import difflib
import os
import sys
import threading
import time


def _tty():
    return sys.stdout.isatty() and os.environ.get("NO_COLOR") is None


class C:
    RESET = "\033[0m" if _tty() else ""
    BOLD = "\033[1m" if _tty() else ""
    DIM = "\033[2m" if _tty() else ""
    GREEN = "\033[32m" if _tty() else ""
    RED = "\033[31m" if _tty() else ""
    YELLOW = "\033[33m" if _tty() else ""
    CYAN = "\033[36m" if _tty() else ""


def status_line(provider, model, mode, context_pct, session_id=""):
    bits = [f"{provider}:{model}", f"mode={mode}", f"context~{context_pct:.0f}%"]
    if session_id:
        bits.append(f"session={session_id}")
    return f"{C.DIM}[{' | '.join(bits)}]{C.RESET}"


def diff_preview(path, old, new, max_lines=60):
    old_lines = (old or "").splitlines(keepends=True)
    new_lines = (new or "").splitlines(keepends=True)
    diff = difflib.unified_diff(old_lines, new_lines,
                                fromfile=f"a/{path}", tofile=f"b/{path}")
    out = []
    for i, line in enumerate(diff):
        if i >= max_lines:
            out.append("... (diff truncated)\n")
            break
        if line.startswith("+") and not line.startswith("+++"):
            out.append(f"{C.GREEN}{line.rstrip()}{C.RESET}")
        elif line.startswith("-") and not line.startswith("---"):
            out.append(f"{C.RED}{line.rstrip()}{C.RESET}")
        else:
            out.append(line.rstrip())
    return "\n".join(out) if out else "(no changes)"


class Spinner:
    """Tiny status spinner; a no-op when stdout is not a TTY."""

    def __init__(self, label="thinking"):
        self.label = label
        self._stop = threading.Event()
        self._thread = None

    def __enter__(self):
        if _tty():
            self._thread = threading.Thread(target=self._spin, daemon=True)
            self._thread.start()
        return self

    def _spin(self):
        frames = "|/-\\"
        i = 0
        while not self._stop.is_set():
            sys.stdout.write(f"\r{C.CYAN}{frames[i % 4]}{C.RESET} {self.label}… ")
            sys.stdout.flush()
            i += 1
            time.sleep(0.12)

    def __exit__(self, *exc):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=0.5)
            sys.stdout.write("\r" + " " * (len(self.label) + 6) + "\r")
            sys.stdout.flush()
        return False
