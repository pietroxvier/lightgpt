"""Minimal JSON-RPC MCP server entrypoint for LightGPT."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.container import ApplicationContainer


def main() -> int:
    container = ApplicationContainer(base_dir=ROOT_DIR)
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        req_id = req.get("id")
        method = req.get("method")
        if method == "initialize":
            res = {
                "protocolVersion": "2024-11-05",
                "serverInfo": {"name": "lightgpt-mcp", "version": "1.1.0"},
                "capabilities": {"tools": {}},
            }
        elif method == "tools/list":
            res = {
                "tools": [
                    {
                        "name": "lightgpt_chat",
                        "description": "Ask the local LightGPT proxy on port 4035.",
                        "inputSchema": {
                            "type": "object",
                            "properties": {
                                "prompt": {"type": "string"},
                                "model": {"type": "string"},
                            },
                            "required": ["prompt"],
                        },
                    }
                ]
            }
        elif method == "tools/call":
            params = req.get("params") or {}
            args = params.get("arguments") or {}
            prompt = str(args.get("prompt", ""))
            model = str(args.get("model", "auto"))
            reply = container.provider.chat(
                messages=[{"role": "user", "content": prompt}],
                model=model,
                stream=False,
            )
            res = {"content": [{"type": "text", "text": reply}]}
        else:
            res = {}
        if req_id is not None:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": req_id, "result": res}) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
