"""Minimal MCP (Model Context Protocol) stdio JSON-RPC client.

Reads .mcp.json: {"mcpServers": {"name": {"command": ..., "args": [...],
"env": {...}}}}. Supports initialize, tools/list, tools/call. Servers are
presented to the model as tools named mcp__<server>__<tool> and to the user
as "connectors". Failures are graceful: a missing/broken server is reported,
never fatal.
"""
import json
import os
import subprocess
import threading
from pathlib import Path


class MCPServer:
    def __init__(self, name, config, cwd="."):
        self.name = name
        self.config = config or {}
        self.cwd = cwd
        self.proc = None
        self.tools = []
        self.error = None
        self._id = 0
        self._lock = threading.Lock()

    def start(self):
        if self.proc is not None:
            return self.error is None
        command = self.config.get("command")
        if not command:
            self.error = "no command configured"
            return False
        env = dict(os.environ)
        env.update({k: str(v) for k, v in (self.config.get("env") or {}).items()})
        try:
            self.proc = subprocess.Popen(
                [command] + [str(a) for a in self.config.get("args", [])],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True, cwd=self.cwd, env=env)
        except OSError as e:
            self.error = f"could not start: {e}"
            return False
        try:
            self._request("initialize", {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "faithcode", "version": "0.1.0"}})
            self._notify("notifications/initialized", {})
            result = self._request("tools/list", {})
            self.tools = result.get("tools", []) if isinstance(result, dict) else []
        except Exception as e:  # graceful by design
            self.error = str(e)
            self.close()
            return False
        return True

    def _send(self, payload):
        self.proc.stdin.write(json.dumps(payload) + "\n")
        self.proc.stdin.flush()

    def _notify(self, method, params):
        with self._lock:
            self._send({"jsonrpc": "2.0", "method": method, "params": params})

    def _request(self, method, params):
        with self._lock:
            self._id += 1
            req_id = self._id
            self._send({"jsonrpc": "2.0", "id": req_id,
                        "method": method, "params": params})
            while True:
                line = self.proc.stdout.readline()
                if not line:
                    raise RuntimeError(f"server {self.name} closed the connection")
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                if msg.get("id") != req_id:
                    continue  # notification or unrelated message
                if "error" in msg:
                    raise RuntimeError(str(msg["error"]))
                return msg.get("result", {})

    def call_tool(self, tool_name, arguments):
        if not self.start():
            return f"MCP server {self.name} unavailable: {self.error}"
        try:
            result = self._request("tools/call", {
                "name": tool_name, "arguments": arguments or {}})
        except Exception as e:
            return f"MCP tool {self.name}/{tool_name} failed: {e}"
        parts = []
        for item in (result.get("content") or []):
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(item.get("text", ""))
            else:
                parts.append(json.dumps(item))
        return "\n".join(parts) or json.dumps(result)

    def close(self):
        if self.proc:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=3)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
            self.proc = None


class MCPManager:
    def __init__(self, root):
        self.root = Path(root)
        self.servers = {}
        config_path = self.root / ".mcp.json"
        try:
            data = json.loads(config_path.read_text(encoding="utf-8"))
            for name, cfg in (data.get("mcpServers") or {}).items():
                self.servers[name] = MCPServer(name, cfg, cwd=str(self.root))
        except (OSError, ValueError):
            pass

    def tool_definitions(self):
        """OpenAI-format tool defs for every reachable MCP tool."""
        defs = []
        for server in self.servers.values():
            if not server.start():
                continue
            for tool in server.tools:
                defs.append({"type": "function", "function": {
                    "name": f"mcp__{server.name}__{tool.get('name', '')}",
                    "description": tool.get("description", "")[:500],
                    "parameters": tool.get("inputSchema")
                    or {"type": "object", "properties": {}}}})
        return defs

    def call(self, full_name, arguments):
        # mcp__<server>__<tool>
        parts = full_name.split("__", 2)
        if len(parts) != 3 or parts[1] not in self.servers:
            return f"Unknown MCP tool: {full_name}"
        return self.servers[parts[1]].call_tool(parts[2], arguments)

    def describe(self):
        if not self.servers:
            return ("No connectors configured. Add MCP servers in .mcp.json, e.g.\n"
                    '  {"mcpServers": {"fetch": {"command": "uvx", '
                    '"args": ["mcp-server-fetch"]}}}\n'
                    "See README 'Connectors' for filesystem/GitHub/fetch examples. "
                    "You install servers yourself; FaithCode bundles no keys.")
        lines = []
        for server in self.servers.values():
            if server.start():
                names = ", ".join(t.get("name", "?") for t in server.tools) or "(no tools)"
                lines.append(f"{server.name}: connected - tools: {names}")
            else:
                lines.append(f"{server.name}: unavailable - {server.error}")
        return "\n".join(lines)

    def close(self):
        for server in self.servers.values():
            server.close()
