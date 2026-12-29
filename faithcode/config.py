"""Configuration: .faithcode/settings.json + environment. No secrets in files.

API keys are read from environment variables only. A settings file may name
*which* env var to read (`api_key_env`) but should never contain a key.
"""
import json
import os
from pathlib import Path

PROVIDER_PRESETS = {
    "ollama": {
        "base_url": "http://localhost:11434/v1",
        "model": "qwen2.5-coder:7b",
        "api_key_env": None,          # local, no key needed
        "api_key_default": "ollama",  # Ollama ignores it; the API shape wants one
    },
    "gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "model": "gemini-2.5-flash",
        "api_key_env": "GEMINI_API_KEY",
    },
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "model": "llama-3.3-70b-versatile",
        "api_key_env": "GROQ_API_KEY",
    },
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "model": "deepseek/deepseek-r1:free",
        "api_key_env": "OPENROUTER_API_KEY",
    },
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "api_key_env": "OPENAI_API_KEY",
    },
    "custom": {
        "base_url": None,  # FAITHCODE_BASE_URL
        "model": None,     # FAITHCODE_MODEL
        "api_key_env": "FAITHCODE_API_KEY",
    },
    "demo": {
        "base_url": None,
        "model": "demo-offline",
        "api_key_env": None,
    },
}

DEFAULTS = {
    "provider": "ollama",
    "model": None,
    "base_url": None,
    "permission_mode": "ask",
    "compact_threshold_tokens": 80000,
    "max_iterations": 25,
    "hooks": {},
}


def load_settings(root):
    """Merge defaults <- ~/.faithcode/settings.json <- <root>/.faithcode/settings.json <- env."""
    settings = dict(DEFAULTS)
    for path in (Path.home() / ".faithcode" / "settings.json",
                 Path(root) / ".faithcode" / "settings.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                settings.update(data)
        except (OSError, ValueError):
            pass
    if os.environ.get("FAITHCODE_PROVIDER"):
        settings["provider"] = os.environ["FAITHCODE_PROVIDER"]
    if os.environ.get("FAITHCODE_MODEL"):
        settings["model"] = os.environ["FAITHCODE_MODEL"]
    if os.environ.get("FAITHCODE_BASE_URL"):
        settings["base_url"] = os.environ["FAITHCODE_BASE_URL"]
    if os.environ.get("FAITHCODE_PERMISSION_MODE"):
        settings["permission_mode"] = os.environ["FAITHCODE_PERMISSION_MODE"]
    return settings


def resolve_provider(settings, provider=None, model=None):
    """Return dict(name, base_url, model, api_key, api_key_env)."""
    name = (provider or settings.get("provider") or "ollama").lower()
    if name not in PROVIDER_PRESETS:
        raise ValueError(
            f"Unknown provider {name!r}. Choose one of: "
            + ", ".join(sorted(PROVIDER_PRESETS))
        )
    preset = PROVIDER_PRESETS[name]
    base_url = settings.get("base_url") or preset["base_url"]
    if name == "custom":
        base_url = os.environ.get("FAITHCODE_BASE_URL") or settings.get("base_url")
    chosen_model = model or settings.get("model") or preset["model"] or "default"
    key = None
    env_name = preset.get("api_key_env")
    if env_name:
        key = os.environ.get(env_name) or os.environ.get("FAITHCODE_API_KEY")
    if not key:
        key = preset.get("api_key_default")
    return {
        "name": name,
        "base_url": base_url,
        "model": chosen_model,
        "api_key": key,
        "api_key_env": env_name,
    }
