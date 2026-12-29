"""Command line: REPL, headless -p, --json, serve, scheduler."""
import argparse
import json
import sys
import time
from pathlib import Path

from . import __version__, scheduler
from .app import HELP, App
from .providers import ProviderError
from .ui import C, status_line

BANNER = """FaithCode {version} - free, original, clean-room coding agent
Provider: {provider}  Model: {model}  Mode: {mode}
Free paths: ollama (local/unlimited) - gemini/groq/openrouter (free tiers) - demo (offline test)
Type /help for commands, /exit to quit. Mention files with @path."""


def build_parser():
    parser = argparse.ArgumentParser(
        prog="faithcode",
        description="FaithCode: a free terminal coding agent (local Ollama, "
                    "free-tier cloud keys, or any OpenAI-compatible endpoint). "
                    "No paywall in this software; bring your own model.")
    parser.add_argument("command", nargs="?", default=None,
                        help="serve | scheduler | (omit for chat REPL)")
    parser.add_argument("-p", "--print", dest="prompt", default=None,
                        metavar="PROMPT", help="headless: run one prompt and exit")
    parser.add_argument("--json", action="store_true",
                        help="headless output as JSON")
    parser.add_argument("--version", action="version",
                        version=f"faithcode {__version__}")
    parser.add_argument("--continue", dest="continue_session",
                        action="store_true", help="resume the latest session")
    parser.add_argument("--resume", metavar="ID", default=None,
                        help="resume a session by id")
    parser.add_argument("--provider", default=None,
                        help="ollama|gemini|groq|openrouter|openai|custom|demo")
    parser.add_argument("--model", default=None, help="model name")
    parser.add_argument("--permission-mode", default=None,
                        choices=["plan", "ask", "auto"],
                        help="plan (read-only) | ask (approve) | auto")
    parser.add_argument("--effort", default="medium",
                        choices=["low", "medium", "high", "xhigh"])
    parser.add_argument("--fallback", default=None,
                        help="comma-separated fallback providers, e.g. gemini,groq,ollama")
    parser.add_argument("--allow-outside", action="store_true",
                        help="allow file tools outside the project root")
    parser.add_argument("--cwd", default=".", help="project root directory")
    parser.add_argument("--host", default="127.0.0.1",
                        help="serve: bind host (default localhost only)")
    parser.add_argument("--port", type=int, default=8765, help="serve: port")
    parser.add_argument("--once", action="store_true",
                        help="scheduler: run due tasks once and exit")
    parser.add_argument("--watch", action="store_true",
                        help="scheduler: keep running, checking every minute")
    return parser


def _approval(tool, args, preview):
    print(f"\n{C.YELLOW}Approve {tool}?{C.RESET}\n{preview}")
    try:
        answer = input("[y/N] ").strip().lower()
    except EOFError:
        return False
    return answer in ("y", "yes")


def _event(kind, text):
    if kind == "tool":
        print(f"{C.DIM}  -> {text}{C.RESET}", file=sys.stderr)
    elif kind == "info":
        print(f"{C.DIM}{text}{C.RESET}", file=sys.stderr)


def make_app(args, interactive):
    approval = _approval if interactive else None
    fallback = ([p.strip() for p in args.fallback.split(",") if p.strip()]
                if args.fallback else None)
    app = App(root=args.cwd, provider=args.provider, model=args.model,
              permission_mode=args.permission_mode,
              allow_outside=args.allow_outside, approval=approval,
              effort=args.effort, fallback=fallback, on_event=_event)
    return app


def run_headless(args):
    app = make_app(args, interactive=sys.stdin.isatty())
    try:
        if args.continue_session or args.resume:
            if not app.resume(args.resume):
                print("No session to resume.", file=sys.stderr)
                return 1
        prompt = args.prompt
        app.hooks.run("SessionStart", {"session_id": app.session_id})
        if prompt.strip().startswith("/"):
            text, _exit = app.slash(prompt.strip())
            result = {"result": text, "session_id": app.session_id,
                      "provider": app.provider_name, "model": app.model_name,
                      "tool_calls": []}
        else:
            text = app.chat(prompt)
            result = {"result": text, "session_id": app.session_id,
                      "provider": app.provider_name, "model": app.model_name,
                      "tool_calls": app.agent.tool_records}
        if args.json:
            print(json.dumps(result, indent=1))
        else:
            print(text)
        return 0
    except ProviderError as e:
        if args.json:
            print(json.dumps({"error": str(e), "session_id": app.session_id}))
        else:
            print(f"Error: {e}", file=sys.stderr)
        return 1
    finally:
        app.close()


def run_repl(args):
    app = make_app(args, interactive=True)
    try:
        if args.continue_session or args.resume:
            data = app.resume(args.resume)
            print(f"Resumed session {data['id']}" if data
                  else "No session to resume; starting fresh.")
        app.hooks.run("SessionStart", {"session_id": app.session_id})
        print(BANNER.format(version=__version__, provider=app.provider_name,
                            model=app.model_name, mode=app.permission_mode))
        if app.provider_name == "demo":
            print(f"{C.YELLOW}Demo provider: no model, offline smoke-test only.{C.RESET}")
        while True:
            print(status_line(app.provider_name, app.model_name,
                              app.permission_mode,
                              app.agent.context_percent(), app.session_id))
            try:
                line = input(f"{C.CYAN}faithcode>{C.RESET} ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            try:
                if line.startswith("/"):
                    text, should_exit = app.slash(line)
                    print(text)
                    if should_exit:
                        break
                else:
                    print(app.chat(line))
            except ProviderError as e:
                print(f"{C.RED}Error:{C.RESET} {e}")
            except KeyboardInterrupt:
                print("\n(interrupted)")
        return 0
    finally:
        app.close()


def run_scheduler(args):
    app = make_app(args, interactive=False)
    try:
        def run_prompt(prompt):
            app.session_id = app.sessions.new_id()
            app.agent.messages = app.agent.messages[:1]
            return app.chat(prompt)

        while True:
            done = scheduler.run_due(app.root, run_prompt)
            for item, path in done:
                print(f"Ran scheduled task {item['id']}: {item['prompt']!r} -> {path}")
            if not done:
                print("No due scheduled tasks.")
            if not args.watch:
                return 0
            time.sleep(60)
    finally:
        app.close()


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    # `faithcode "some prompt"` convenience: unknown word = headless prompt
    if args.command and args.command not in ("serve", "scheduler"):
        if args.prompt is None:
            args.prompt = args.command
            args.command = None
    if args.command == "serve":
        from .webui import serve
        app = make_app(args, interactive=False)
        try:
            return serve(app, host=args.host, port=args.port)
        finally:
            app.close()
    if args.command == "scheduler":
        return run_scheduler(args)
    if args.prompt is not None:
        return run_headless(args)
    if args.json:
        parser.error("--json needs -p PROMPT")
    return run_repl(args)


if __name__ == "__main__":
    raise SystemExit(main())
