"""Skills and subagent definitions (user-owned markdown files).

Skills:  .faithcode/skills/<name>/SKILL.md  (also .claude/skills/ so a
         user's own existing skill files keep working), plus bundled ones.
Agents:  .faithcode/agents/<name>.md with YAML-ish frontmatter, plus bundled.
"""
from pathlib import Path

BUNDLED = Path(__file__).parent


def parse_frontmatter(text):
    meta, body = {}, text
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            for line in parts[1].strip().splitlines():
                if ":" in line:
                    key, value = line.split(":", 1)
                    meta[key.strip()] = value.strip().strip("\"'")
            body = parts[2].strip()
    return meta, body


def discover_skills(root):
    """Return {name: {name, description, body, path, source}}; project wins."""
    skills = {}

    def scan(base, source):
        if not base.exists():
            return
        for skill_md in sorted(base.glob("*/SKILL.md")):
            try:
                meta, body = parse_frontmatter(
                    skill_md.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            name = meta.get("name") or skill_md.parent.name
            skills[name] = {"name": name,
                            "description": meta.get("description", ""),
                            "body": body, "path": str(skill_md),
                            "source": source}

    scan(BUNDLED / "bundled_skills", "bundled")
    root = Path(root)
    scan(root / ".claude" / "skills", "project (.claude/skills)")
    scan(root / ".faithcode" / "skills", "project")
    return skills


def skill_prompt(skill, args=""):
    text = (f"Use the '{skill['name']}' skill. Follow these instructions:\n\n"
            f"{skill['body']}\n")
    if args.strip():
        text += f"\nTask / arguments: {args.strip()}\n"
    return text


def discover_agents(root):
    """Return {name: {name, description, model, tools, body, path, source}}."""
    agents = {}

    def scan(base, source):
        if not base.exists():
            return
        for md in sorted(base.glob("*.md")):
            try:
                meta, body = parse_frontmatter(
                    md.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            name = meta.get("name") or md.stem
            tools = [t.strip() for t in meta.get("tools", "").split(",") if t.strip()]
            agents[name] = {"name": name,
                            "description": meta.get("description", ""),
                            "model": meta.get("model", ""),
                            "tools": tools, "body": body,
                            "path": str(md), "source": source}

    scan(BUNDLED / "bundled_agents", "bundled")
    scan(Path(root) / ".faithcode" / "agents", "project")
    return agents
