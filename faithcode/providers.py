"""Model providers: one OpenAI-compatible client for Ollama/Gemini/Groq/
OpenRouter/OpenAI/custom, plus a deterministic offline demo provider
(no model - smoke-testing only, clearly labelled).
"""
import json
import re
import urllib.error
import urllib.request


class ProviderError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def _call(name, args):
    return {"id": "call_1", "type": "function",
            "function": {"name": name, "arguments": json.dumps(args)}}


class DemoProvider:
    name = "demo"
    model = "demo-offline"

    def chat(self, messages, tools=None, effort=None):
        usage = {"prompt_tokens": sum(len(str(m.get("content", "")))
                                      for m in messages) // 4,
                 "completion_tokens": 20}
        if messages and messages[-1].get("role") == "tool":
            results = []
            for m in reversed(messages):
                if m.get("role") == "tool":
                    results.append(str(m.get("content", ""))[:600])
                elif m.get("role") == "user":
                    break
            return {"content": "[demo provider - no model] Tool result:\n"
                               + "\n---\n".join(reversed(results)),
                    "tool_calls": [], "usage": usage}
        prompt = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                prompt = str(m.get("content", ""))
                break
        low = prompt.lower()
        if "summarize the following conversation" in low or low.startswith("compact:"):
            return {"content": "[demo summary] " + prompt.split(":", 1)[-1].strip()[:800],
                    "tool_calls": [], "usage": usage}
        if "critique this draft" in low:
            return {"content": "[demo critique] Draft is clear; add specifics, "
                               "check edge cases, cite sources where claimed.",
                    "tool_calls": [], "usage": usage}
        if low.startswith("revise"):
            return {"content": "[demo revision] Revised draft incorporating the "
                               "critique: clearer structure, specifics added.",
                    "tool_calls": [], "usage": usage}
        m = re.search(r"(?:create|write)\s+(?:a\s+)?file\s+(\S+)\s+with\s+content\s*:?\s*(.+)",
                      prompt, re.I | re.S)
        if m:
            content = m.group(2).strip().strip("`\"'")
            if not content.endswith("\n"):
                content += "\n"
            return {"content": "", "tool_calls": [
                _call("write_file", {"path": m.group(1), "content": content})],
                "usage": usage}
        m = re.search(r"replace\s+(.+?)\s+with\s+(.+?)\s+in\s+(\S+)", prompt, re.I | re.S)
        if m:
            return {"content": "", "tool_calls": [_call("edit_file", {
                "path": m.group(3).strip(),
                "old_text": m.group(1).strip().strip("`\"'"),
                "new_text": m.group(2).strip().strip("`\"'")})], "usage": usage}
        m = re.search(r"use\s+agent\s+(\S+)\s+to\s+(.+)", prompt, re.I | re.S)
        if m:
            return {"content": "", "tool_calls": [_call(
                "agent", {"name": m.group(1), "task": m.group(2).strip()})],
                "usage": usage}
        m = re.search(r"(?:run|bash|execute)\s*:\s*(.+)", prompt, re.I | re.S)
        if m:
            return {"content": "", "tool_calls": [
                _call("bash", {"command": m.group(1).strip()})], "usage": usage}
        m = re.search(r"(?:grep|search)\s+(?:for\s+)?[\"']?(.+?)[\"']?$", prompt, re.I)
        if m:
            return {"content": "", "tool_calls": [
                _call("grep", {"pattern": m.group(1).strip()})], "usage": usage}
        if "list files" in low:
            return {"content": "", "tool_calls": [_call("list_files", {"path": "."})],
                    "usage": usage}
        if "git status" in low:
            return {"content": "", "tool_calls": [_call("git_status", {})],
                    "usage": usage}
        if "git diff" in low or low.startswith("review"):
            return {"content": "", "tool_calls": [_call("git_diff", {})],
                    "usage": usage}
        m = re.search(r"(?:read|show|open)\s+(?:file\s+)?(\S+\.\w+)", prompt, re.I)
        if m:
            return {"content": "", "tool_calls": [
                _call("read_file", {"path": m.group(1)})], "usage": usage}
        return {"content": (
            "[demo provider - no model, offline smoke-test only] I received: "
            + prompt[:400]
            + "\nTry: create file hello.txt with content Hello / list files / "
              "run: echo hi. For real coding use --provider ollama (free, local) "
              "or a free-tier key: --provider gemini, groq or openrouter."),
            "tool_calls": [], "usage": usage}


EFFORT_PARAMS = {"low": 0.2, "medium": 0.5, "high": 0.7, "xhigh": 0.9}


class OpenAICompatibleProvider:
    def __init__(self, name, base_url, model, api_key=None, api_key_env=None,
                 timeout=180):
        self.name = name
        self.base_url = (base_url or "").rstrip("/")
        self.model = model
        self.api_key = api_key
        self.api_key_env = api_key_env
        self.timeout = timeout

    def _hint(self):
        if self.name == "ollama":
            return ("Ollama does not seem to be running. Free local setup:\n"
                    "  1. Install Ollama (search: ollama download)\n"
                    "  2. ollama pull qwen2.5-coder:7b"
                    "   (low RAM: qwen2.5-coder:1.5b, more RAM: the 14b tag)\n"
                    "  3. ollama serve, then re-run faithcode.")
        if self.api_key_env and not self.api_key:
            return (f"No API key found. Set {self.api_key_env} in your environment "
                    "(never commit it to a file), e.g.:\n"
                    f"  export {self.api_key_env}=YOUR-FREE-TIER-KEY\n"
                    "Free options: Gemini free tier via Google AI Studio, Groq "
                    "console, OpenRouter free models, or fully offline: "
                    "--provider ollama.")
        if not self.base_url:
            return ("No base URL. Set FAITHCODE_BASE_URL, or pick "
                    "--provider ollama, gemini, groq, openrouter or demo.")
        return "Check the model name (/model) and your provider quota."

    def chat(self, messages, tools=None, effort=None):
        if not self.base_url or (self.api_key_env and not self.api_key):
            raise ProviderError(self._hint())
        payload = {"model": self.model, "messages": messages}
        if effort in EFFORT_PARAMS:
            payload["temperature"] = EFFORT_PARAMS[effort]
            if self.name in ("openai", "openrouter"):
                payload["reasoning_effort"] = (
                    "high" if effort in ("high", "xhigh") else effort)
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        req = urllib.request.Request(
            self.base_url + "/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json",
                     "Authorization": "Bearer " + (self.api_key or "none")},
            method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:500]
            raise ProviderError(
                f"{self.name} returned HTTP {e.code}: {body}\n{self._hint()}",
                status=e.code)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise ProviderError(f"Could not reach {self.name} ({e}).\n{self._hint()}")
        try:
            msg = data["choices"][0]["message"]
        except (KeyError, IndexError, TypeError):
            raise ProviderError(f"Unexpected response from {self.name}: "
                                + json.dumps(data)[:500])
        return {"content": msg.get("content") or "",
                "tool_calls": msg.get("tool_calls") or [],
                "usage": data.get("usage") or {}}


def make_provider(resolved):
    if resolved["name"] == "demo":
        return DemoProvider()
    return OpenAICompatibleProvider(
        resolved["name"], resolved["base_url"], resolved["model"],
        resolved.get("api_key"), resolved.get("api_key_env"))
