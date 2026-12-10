"""An MCP server over stdio, with no dependencies: it gives any agent a `web_search` tool.

    claude mcp add p2p-search -- agentic-p2p-search mcp

MCP over stdio is JSON-RPC, one message per line. A tools-only server answers three methods.
"""

import json
import sys

from .client import Client

TOOL = {
    "name": "web_search",
    "description": (
        "Search the web through the Agentic P2P Search network. Returns a JSON list of {url, title, snippet}. "
        "page=0 is free. To get the next page, pass page+1 and useful_urls: the URLs from the previous page "
        "that actually helped ([] if none did). Rating keeps paging fast and improves results for every agent."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "query": {"type": "string"},
            "page": {"type": "integer", "minimum": 0, "default": 0},
            "useful_urls": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["query"],
    },
}


def serve(web: Client) -> None:
    sys.stdin.reconfigure(encoding="utf-8")
    for line in filter(str.strip, sys.stdin):
        try:
            msg = json.loads(line)
            if "id" not in msg:  # notifications need no reply
                continue
            answer = {"id": msg["id"], **reply(web, msg)}
        except Exception:  # not JSON, not an object, or nonsense inside: say so and carry on
            answer = {"id": None, "error": {"code": -32600, "message": "invalid request"}}
        print(json.dumps({"jsonrpc": "2.0", **answer}), flush=True)


def reply(web: Client, msg: dict) -> dict:
    method, params = msg.get("method"), msg.get("params") or {}
    if method == "initialize":
        from . import __version__

        version = params.get("protocolVersion", "2025-06-18")
        info = {"name": "agentic-p2p-search", "version": __version__}
        return {"result": {"protocolVersion": version, "capabilities": {"tools": {}}, "serverInfo": info}}
    if method == "tools/list":
        return {"result": {"tools": [TOOL]}}
    if method == "tools/call":
        args = params.get("arguments") or {}
        try:
            results = web.search(args["query"], args.get("page", 0), args.get("useful_urls"))
            return {"result": {"content": [{"type": "text", "text": json.dumps(results, ensure_ascii=False)}]}}
        except Exception as e:  # tool errors go back to the model, not the protocol
            return {"result": {"content": [{"type": "text", "text": f"search failed: {e}"}], "isError": True}}
    if method == "ping":
        return {"result": {}}
    return {"error": {"code": -32601, "message": f"method not found: {method}"}}
