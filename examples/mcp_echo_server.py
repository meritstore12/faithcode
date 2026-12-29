#!/usr/bin/env python3
"""Tiny example MCP server (stdio JSON-RPC) for testing FaithCode connectors.

Tools: echo(text), add(a, b). Wire it up in .mcp.json:
  {"mcpServers": {"echo": {"command": "python3",
                           "args": ["examples/mcp_echo_server.py"]}}}
"""
import json
import sys

TOOLS = [
    {"name": "echo", "description": "Echo text back",
     "inputSchema": {"type": "object",
                     "properties": {"text": {"type": "string"}},
                     "required": ["text"]}},
    {"name": "add", "description": "Add two numbers",
     "inputSchema": {"type": "object",
                     "properties": {"a": {"type": "number"},
                                    "b": {"type": "number"}},
                     "required": ["a", "b"]}},
]


def reply(req_id, result):
    sys.stdout.write(json.dumps(
        {"jsonrpc": "2.0", "id": req_id, "result": result}) + "\n")
    sys.stdout.flush()


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        method = msg.get("method")
        req_id = msg.get("id")
        if method == "initialize":
            reply(req_id, {"protocolVersion": "2024-11-05",
                           "capabilities": {"tools": {}},
                           "serverInfo": {"name": "echo-example",
                                          "version": "1.0"}})
        elif method == "tools/list":
            reply(req_id, {"tools": TOOLS})
        elif method == "tools/call":
            params = msg.get("params") or {}
            name = params.get("name")
            args = params.get("arguments") or {}
            if name == "echo":
                text = str(args.get("text", ""))
            elif name == "add":
                text = str(float(args.get("a", 0)) + float(args.get("b", 0)))
            else:
                text = f"unknown tool {name}"
            reply(req_id, {"content": [{"type": "text", "text": text}]})
        elif req_id is not None:
            reply(req_id, {})


if __name__ == "__main__":
    main()
