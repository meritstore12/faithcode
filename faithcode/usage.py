"""Usage tracking + free-provider fallback chain.

This is FaithCode's honest answer to "more usage": local Ollama is unlimited
(hardware-bound), and free tiers can be stacked - when one provider returns
429/5xx or is unreachable, the next configured provider is tried.
"""
import json
import time
from pathlib import Path

from .providers import ProviderError


class UsageTracker:
    def __init__(self, root):
        self.path = Path(root) / ".faithcode" / "usage.json"
        self.data = {}
        try:
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass

    def record(self, provider, model, usage):
        key = f"{provider}:{model}"
        entry = self.data.setdefault(key, {"requests": 0, "prompt_tokens": 0,
                                           "completion_tokens": 0, "last": 0})
        entry["requests"] += 1
        entry["prompt_tokens"] += int((usage or {}).get("prompt_tokens") or 0)
        entry["completion_tokens"] += int((usage or {}).get("completion_tokens") or 0)
        entry["last"] = time.time()
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data, indent=1), encoding="utf-8")
        except OSError:
            pass

    def describe(self):
        if not self.data:
            return "No usage recorded yet this project."
        lines = ["Usage recorded locally (.faithcode/usage.json):"]
        for key, e in sorted(self.data.items()):
            lines.append(f"  {key}: {e['requests']} requests, "
                         f"{e['prompt_tokens']} prompt + "
                         f"{e['completion_tokens']} completion tokens")
        lines.append("Local Ollama usage is unlimited (your hardware). Free-tier "
                     "cloud limits belong to those providers; configure a "
                     "fallback chain in settings to stack them.")
        return "\n".join(lines)


class FallbackProvider:
    """Tries providers in order; falls through on 429/5xx/network errors."""

    def __init__(self, providers):
        self.providers = providers
        self.name = providers[0].name if providers else "none"
        self.model = providers[0].model if providers else "none"
        self.active = providers[0] if providers else None

    def chat(self, messages, tools=None, effort=None):
        last_error = None
        for provider in self.providers:
            try:
                result = provider.chat(messages, tools=tools, effort=effort)
                self.active = provider
                self.name, self.model = provider.name, provider.model
                result["_provider"] = provider.name
                result["_model"] = provider.model
                return result
            except ProviderError as e:
                last_error = e
                if e.status is not None and e.status not in (429, 500, 502, 503, 529):
                    raise  # auth/config errors will not fix themselves downstream
                continue
        raise last_error or ProviderError("No providers configured.")
