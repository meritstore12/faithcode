# FaithCode vs Claude Code + Claude Pro — honest checklist

FaithCode is an original, clean-room reimplementation of the *software*
features, with **no paywall in the software itself**. The model is
bring-your-own: local Ollama (free/unlimited, hardware-bound), free-tier
cloud keys, or any OpenAI-compatible endpoint.

Legend: ✅ built & tested · ⚠️ partial (reason given) · ❌ impossible
(Anthropic's own models/credits/hosted services — with the free replacement).

## The impossible items (read this first)

| Claude Pro / Code feature | Status | Free replacement in FaithCode |
|---|---|---|
| Anthropic premium models (Opus, Sonnet, Fable, etc.) | ❌ Impossible — proprietary models; no legitimate way to include them free | Ollama local models (qwen2.5-coder, Llama), Gemini/Groq/OpenRouter free tiers, or BYOK any provider |
| Anthropic usage credits / "more usage" on their servers, priority capacity | ❌ Impossible — that's their paid compute | Unlimited local Ollama + stacked free tiers with automatic 429 fallback (`--fallback`), `/usage` tracker |
| Hosted cloud chat on web/mobile/desktop apps + account sync | ❌ Impossible — no Anthropic account/cloud | Local web UI (`faithcode serve`), phone browser via LAN/Tailscale, sessions/projects stored locally, zip export/import to move/share |
| Official Microsoft 365 add-in | ❌ Impossible — Anthropic's hosted add-in | Generate real XLSX/PPTX/docs locally and open them in Office/LibreOffice/Google |
| Fable credits / model-specific entitlements | ❌ Impossible | Same as premium models row |

Everything below is the software layer, which *can* be rebuilt free.

## Claude Code features

| Feature | Status | Notes |
|---|---|---|
| Interactive terminal REPL | ✅ | Colors on TTY, status line (provider/model/mode/context %), spinner |
| Headless `-p "prompt"` + `--json` | ✅ | Exit codes, tool-call records in JSON |
| Tool/function calling agent loop | ✅ | OpenAI-compatible; max-iteration guard |
| Read/write/edit files, glob, grep, bash, git, fetch URL | ✅ | Path-confined to project root (`--allow-outside` to lift) |
| Permission modes (plan/ask/auto) | ✅ | Diff preview before approval; dangerous-command denylist even in auto |
| Project memory file (CLAUDE.md-style) | ✅ | Loads `FAITHCODE.md`, `AGENTS.md`, `CLAUDE.md`; `/init` repo scan |
| Slash commands | ✅ | 40+ commands, `/help` lists them |
| @file mentions | ✅ | Inlined, size-capped |
| Skills | ✅ | `.faithcode/skills/` + your `.claude/skills/`; 4 bundled |
| Subagents | ✅ | `.faithcode/agents/`, `/agent`, model-callable `agent` tool, depth cap 2 |
| Hooks (SessionStart/UserPromptSubmit/PreToolUse/PostToolUse/Stop) | ✅ | Shell hooks, JSON stdin, PreToolUse can block |
| MCP connectors | ✅ | Stdio JSON-RPC client, `mcp__server__tool`, example server + tests |
| Checkpoints / rewind | ✅ | Auto-snapshot before first edit per turn |
| Context management / compaction | ✅ | Token estimate, `/context`, auto + manual compact |
| Session save/resume/continue | ✅ | `.faithcode/sessions/` |
| Background bash tasks | ✅ | `run_in_background`, `/tasks`, `/task`, kill |
| Model switching | ✅ | `/model`, `/provider`, effort levels low–xhigh |
| IDE extensions (VS Code/JetBrains) | ⚠️ Not built | Use the terminal/web UI beside your editor; no editor plugin yet |
| Streaming token-by-token in terminal | ⚠️ Partial | Spinner + full response; web UI shows progress state, not token streaming (provider-dependent) |
| Image input in terminal | ⚠️ Partial | Web UI attach passes images to vision-capable providers; CLI is text-only |

## Claude Pro features

| Feature | Status | Notes |
|---|---|---|
| More usage | ⚠️ Replaced, honestly | Unlimited local + stacked free tiers with fallback; cloud free-tier limits still belong to those providers |
| Chat on web | ✅ | `faithcode serve`, no CDN, works offline |
| Chat on mobile/desktop | ⚠️ Partial | Phone/desktop browser via LAN/Tailscale; no native apps or cloud sync |
| Projects (instructions + knowledge) | ✅ | **Unlimited** local projects; knowledge folder auto-loaded |
| Project sharing/collaboration | ⚠️ Partial | Zip export/import to share; no real-time multi-user collaboration |
| Artifacts | ✅ | Versioned HTML/SVG/code/markdown, sandboxed preview, download |
| Create & edit files with code execution | ✅ | Agent tools + bash; docs/sheets/slides generators |
| Docs | ✅ | Markdown/HTML documents (`/doc`, `create_document`) |
| Sheets | ✅ | Real CSV + XLSX (`/sheet`, `create_sheet`), validity-tested |
| Slides | ✅ | Real PPTX + HTML deck (`/slides`, `create_slides`), validity-tested |
| Design | ⚠️ Partial | SVG/HTML mockup generation (`/design`); not a full design canvas/editor |
| Whiteboards | ⚠️ Partial | Editable HTML canvas whiteboard (`/whiteboard`); single-user, local |
| Research | ✅ | Sub-questions → fetched sources → cited report artifact; offline degrades honestly, no fabricated citations. Search quality depends on the no-key endpoint reachability |
| Claude Data (analysis) | ✅ | Local CSV/JSON stats, group-by, correlations, SVG chart artifact (`/data`) |
| Claude Science | ⚠️ Partial | Science skill + unit conversion/stats/charts/LaTeX-markdown reports; not lab-grade tooling |
| Claude Duet | ✅ | `/duet`: provider A drafts, B critiques, A revises; configurable pair |
| Hand off tasks | ✅ | `/handoff` task files, claim from another session |
| Schedule tasks | ✅ | `/schedule --at/--every`, `faithcode scheduler --watch/--once`, results saved |
| Connectors | ✅ | MCP connectors in CLI + web UI (`/connectors`) |
| More models | ✅ | Any Ollama/Gemini/Groq/OpenRouter/OpenAI/custom model — your choice, not a plan tier |
| Memory | ✅ | Cross-session `~/.faithcode/memory.md`, `/remember`, `/memory` |
| Styles / custom instructions | ✅ | `/style concise|detailed|normal|<file>`, project instructions |
| Voice input | ⚠️ Partial | Browser Web Speech API in web UI where available (Chrome/Edge); no server-side transcription |
| File attach | ✅ | Text/code/CSV/JSON/MD inlined; images to vision providers |
| Effort/thinking levels | ✅ | low/medium/high/xhigh mapped to provider params |
| Export chat | ✅ | Markdown/JSON from web UI |
| Extended thinking traces from Anthropic models | ❌ | Model-specific; reasoning quality depends on your chosen model |
| Priority access during peak times | ❌ | Anthropic capacity; local models have no queue at all |

## Bottom line

Everything that is *software* is here and free, with no feature gates.
The only things missing are Anthropic's own models, credits, and hosted
cloud — replaced by local/free-tier/BYOK models, which means answer quality
scales with the model you plug in: a 1.5b local model will feel much weaker
than Claude Pro; a strong free-tier or BYOK model gets much closer.
