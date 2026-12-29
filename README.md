# FaithCode

A free, original, clean-room coding agent + Claude-Pro-style workspace that
runs anywhere Python 3.9+ runs: Linux, macOS, Windows, and Android via Termux.
**Python standard library only — zero dependencies, no paywall in this
software, works offline.**

> **Honest boundary, up front.** FaithCode is *not* Claude, contains no
> Anthropic code, prompts, or models, and cannot give you Anthropic's premium
> models (Opus/Fable/etc.), their usage credits, or priority capacity for
> free — nobody legitimately can. What it does is rebuild the *software*
> around the model — agent loop, tools, projects, artifacts, research, data,
> docs/sheets/slides, scheduling, web UI — and plug in models you can get
> free: local Ollama (unlimited, hardware-bound), free-tier cloud keys
> (Gemini/Groq/OpenRouter), or any OpenAI-compatible endpoint you bring.
> Answer quality = whichever model you plug in. See `FEATURES.md` for the
> full, honest feature-by-feature checklist.

## Quickstart

No install needed:

```bash
cd faithcode
python3 -m faithcode --provider demo          # offline smoke test (no model)
python3 -m faithcode --provider demo -p "create file hello.txt with content Hello" --permission-mode auto
python3 -m faithcode serve --provider demo    # web UI on http://127.0.0.1:8765
```

Or install the `faithcode` command:

```bash
pipx install .        # or: pip install -e .
faithcode --help
```

## Free model setup (ranked)

### 1. Ollama — truly free, unlimited, offline (recommended)
Install Ollama from its download page (search "ollama download"), then:

```bash
ollama pull qwen2.5-coder:7b     # ~4.7 GB; good default coder
ollama serve                     # if not already running
faithcode                        # defaults to ollama / qwen2.5-coder:7b
```

Pick by RAM: **4 GB** → `qwen2.5-coder:1.5b` · **8 GB** → `qwen2.5-coder:7b` ·
**16 GB+** → `qwen2.5-coder:14b` or a Llama 3.1/3.3 instruct model.
Smaller models are weaker at tool calling; 7b+ is the practical floor.

### 2. Gemini free tier
Get a free key from Google AI Studio, then:

```bash
export GEMINI_API_KEY=your-key
faithcode --provider gemini
```

### 3. Groq / OpenRouter free tiers
```bash
export GROQ_API_KEY=your-key        && faithcode --provider groq
export OPENROUTER_API_KEY=your-key  && faithcode --provider openrouter   # free models
```

### Stack free tiers (our answer to "more usage")
```bash
faithcode --provider gemini --fallback groq,openrouter,ollama
```
When a provider rate-limits (HTTP 429) or is unreachable, FaithCode falls
through to the next one automatically. `/usage` shows local token/request
counts per provider. Local Ollama never rate-limits — it's your hardware.

### Any OpenAI-compatible server (BYOK)
```bash
export FAITHCODE_BASE_URL=https://your-endpoint/v1
export FAITHCODE_API_KEY=your-key
export FAITHCODE_MODEL=your-model
faithcode --provider custom
```

Keys are read from environment variables only. **Never put a key in a settings
file or commit one.**

## Web UI

```bash
faithcode serve                 # http://127.0.0.1:8765
faithcode serve --port 9000
```

Dark, dependency-free chat UI (no CDN — works offline, data-conscious):
conversation list, new chat, provider/model/effort (low/medium/high/xhigh)/
permission-mode pickers, research toggle, file attach (text/code/CSV/JSON/MD
inlined; images passed to vision-capable providers), stop button, export chat
as Markdown/JSON, projects sidebar, artifacts panel with sandboxed HTML
preview + download, connectors list, usage summary, and a mic button using
the browser's Web Speech API where available (Chrome/Edge; hidden elsewhere).

**Phone access:** run `faithcode serve --host 0.0.0.0` on your computer and
open `http://<computer-LAN-IP>:8765` on your phone, or use Tailscale for
access away from home. ⚠️ **Security warning:** the web UI has **no
authentication**. Anyone who can reach the address can chat and, in `auto`
mode, run tools in your project. Keep the default localhost binding unless
you are on a trusted network/VPN, and prefer `plan` mode when exposed. In web
`ask` mode tool approvals auto-deny (there is no per-tool prompt yet) — use
`auto` deliberately or `plan` for read-only.

## CLI

```bash
faithcode                                  # interactive REPL
faithcode -p "fix the failing test"        # headless, one prompt
faithcode -p "list files" --json           # headless JSON output
faithcode --continue                       # resume latest session
faithcode --resume <session-id>
faithcode --permission-mode plan           # read-only planning
faithcode scheduler --watch                # run scheduled tasks
faithcode scheduler --once                 # cron-friendly single pass
```

Permission modes: `plan` (read-only; writes and mutating bash blocked),
`ask` (default; approve each write/edit/bash with a diff preview), `auto`
(no prompts — a dangerous-command denylist still blocks things like
`rm -rf /`, `mkfs`, `shutdown`). File tools are confined to the project root
unless `--allow-outside`.

Slash commands include `/init /plan /ask /auto /compact /context /review
/diff /status /checkpoint /rewind /model /provider /effort /skills /agents
/agent /hooks /mcp /connectors /sessions /project /artifact /doc /sheet
/slides /design /whiteboard /data /research /duet /schedule /schedules
/handoff /remember /memory /style /usage /tasks /task /clear /exit` —
type `/help` in the REPL. Mention files with `@path/to/file`.

## What's inside

- **Agent loop** with OpenAI-compatible tool calling: read/write/edit files,
  glob, grep, bash (timeout, background tasks), git status/diff, fetch URL,
  subagents, document/sheet/slides generators, data analysis, science tools.
- **Project memory**: `FAITHCODE.md` / `AGENTS.md` / `CLAUDE.md` auto-loaded;
  `/init` scans the repo and creates `FAITHCODE.md`. Cross-session memory in
  `~/.faithcode/memory.md` via `/remember`; styles via `/style`.
- **Projects**: unlimited local projects with custom instructions + knowledge
  folder auto-loaded; export/import as zip to share with a teammate.
- **Artifacts**: model-emitted `artifact:html` (etc.) fenced blocks are saved
  versioned under `.faithcode/artifacts/`; preview/download in the web UI.
- **Docs/Sheets/Slides/Design/Whiteboard**: real files — Markdown/HTML docs,
  CSV + genuine XLSX, genuine PPTX + HTML decks, SVG mockups, editable HTML
  whiteboard canvas. `/doc /sheet /slides /design /whiteboard` or agent tools.
- **Research**: `/research <topic>` generates sub-questions, fetches sources
  (no-key search when reachable, plus any URLs you paste), and writes a cited
  report artifact. Only fetched URLs are cited; offline it says so plainly
  and fabricates nothing.
- **Data**: `/data file.csv [group_by]` — local summary stats, group-by,
  correlations, and an SVG chart artifact. No data leaves your machine.
- **Science**: bundled skill + `science` tool (unit conversion, stats, SVG
  charts, Markdown/LaTeX reports).
- **Duet**: `/duet <task>` — provider A drafts, provider B critiques, A
  revises (configure `duet_providers` in settings).
- **Hand off & schedule**: `/schedule "prompt" --at 09:30` / `--every 2h`,
  `faithcode scheduler` runner, results saved to `.faithcode/schedule-results/`;
  `/handoff <task>` creates a task file another session picks up.
- **Skills**: `.faithcode/skills/<name>/SKILL.md` (your `.claude/skills/` also
  work), invoked as `/<skill-name>`. Bundled: code-review, fix-tests,
  explain-codebase, science.
- **Subagents**: `.faithcode/agents/<name>.md`, `/agent <name> <task>`, plus an
  `agent` tool the model can call. Bundled: explorer, reviewer, planner.
  Recursion capped at depth 2.
- **Hooks**: `SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`,
  `Stop` shell hooks in `.faithcode/settings.json`, JSON on stdin;
  a failing `PreToolUse` hook blocks the tool.
- **Connectors (MCP)**: stdio JSON-RPC client reading `.mcp.json`
  (`initialize` + `tools/list` + `tools/call`), tools exposed as
  `mcp__server__tool`. Example server in `examples/mcp_echo_server.py`.
  Example configs (you install the servers; no keys bundled):
  ```json
  {"mcpServers": {
    "filesystem": {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem", "."]},
    "github":     {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-github"],
                   "env": {"GITHUB_PERSONAL_ACCESS_TOKEN": "set-in-your-env-not-here"}},
    "fetch":      {"command": "uvx", "args": ["mcp-server-fetch"]}
  }}
  ```
- **Checkpoints**: files are snapshotted before their first edit each turn;
  `/checkpoint [label]`, `/rewind [id]`.
- **Context**: token estimate, `/context` breakdown, auto-compact at a
  configurable threshold, `/compact`.

## Configuration

`.faithcode/settings.json` (project) and `~/.faithcode/settings.json` (user):

```json
{
  "provider": "ollama",
  "model": "qwen2.5-coder:7b",
  "permission_mode": "ask",
  "compact_threshold_tokens": 80000,
  "max_iterations": 25,
  "fallback_providers": ["gemini", "groq", "ollama"],
  "duet_providers": ["gemini", "groq"],
  "style": "concise",
  "hooks": {"PreToolUse": [{"command": "echo checking >&2"}]}
}
```

Environment overrides: `FAITHCODE_PROVIDER`, `FAITHCODE_MODEL`,
`FAITHCODE_BASE_URL`, `FAITHCODE_PERMISSION_MODE`, plus provider key vars
(`GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `OPENAI_API_KEY`,
`FAITHCODE_API_KEY`).

## Termux (Android)

```bash
pkg install python git
cd faithcode && python3 -m faithcode --provider demo   # works offline
export GEMINI_API_KEY=your-key
python3 -m faithcode --provider gemini                 # free-tier cloud
python3 -m faithcode serve                             # open in phone browser
```

Ollama on a phone is possible but slow/memory-bound; a free-tier key or
serving from your computer over Tailscale is usually better. Everything is
stdlib-only and small, so it is kind to mobile data: the web UI ships no CDN
assets and chat payloads are plain text.

## Security notes

- Keys from env vars only; never commit them.
- File tools confined to the project root by default; bash runs with your
  user's permissions — `plan`/`ask` modes and the denylist reduce, not
  eliminate, risk. Review diffs before approving.
- Hooks and MCP servers are arbitrary local commands from your own config —
  only add ones you trust.
- Web UI: localhost by default, no auth (see warning above).
- `.faithcode/` holds sessions, checkpoints, artifacts, projects, schedules,
  and usage locally. The shipped `.gitignore` excludes the private parts.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

29 tests: demo tool loop, plan/ask blocking, checkpoints/rewind, skills,
subagents, hooks, MCP example server, @file, grep/glob, sessions, headless
JSON, projects + zip sharing, artifact versioning, XLSX/PPTX validity, data
analysis, duet, research honesty, scheduler, handoff, memory/styles,
usage/fallback, and web UI endpoints.

## License

MIT. Original clean-room implementation; not affiliated with Anthropic.
"Claude" and "Claude Code" are Anthropic's marks, mentioned only for
comparison in `FEATURES.md`.
