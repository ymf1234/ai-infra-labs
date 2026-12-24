"""Read-only subset of MCP 2025-11-25 over stdio. No arbitrary Python or shell."""
from pathlib import Path
import json
import sqlite3
import sys

VERSION = "2025-11-25"
LIMIT = 8192
HALLS = ("东馆", "西馆")
HOURS = (20, 21)
SCHEMA = {
    "type": "object",
    "properties": {
        "hall": {"type": "string", "enum": list(HALLS)},
        "hour": {"type": "integer", "enum": list(HOURS)},
    },
    "additionalProperties": False,
    "required": ["hall", "hour"],
}
TOOL = {"name": "slots", "description": "查询单日球馆的剩余名额，只读", "inputSchema": SCHEMA}


def encode(x):
    return json.dumps(x, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def reject(_):
    raise ValueError("invalid value")


def unique(items):
    obj = dict(items)
    if len(items) != len(obj):
        raise ValueError("duplicate field")
    return obj


def decode(data):
    return json.loads(data.decode("utf-8"), parse_constant=reject, object_pairs_hook=unique)


def error(code, message, key=None):
    return {"jsonrpc": "2.0", "id": key, "error": {"code": code, "message": message}}


class Server:
    def __init__(self, db):
        self.db = db
        self.stage = "new"

    def reply(self, obj):
        if (not isinstance(obj, dict) or obj.get("jsonrpc") != "2.0" or
                type(obj.get("method")) is not str):
            return error(-32600, "Invalid Request")
        method = obj["method"]
        params = obj.get("params", {})
        if "id" not in obj:
            if (self.stage == "hello" and method == "notifications/initialized"
                    and isinstance(params, dict) and not set(params) - {"_meta"}):
                self.stage = "ready"
            return None
        key = obj["id"]
        if type(key) not in (str, int):
            return error(-32600, "Invalid Request")
        if set(obj) - {"jsonrpc", "id", "method", "params"} or type(params) is not dict:
            return error(-32602, "Invalid params", key)
        params = dict(params)
        meta = params.pop("_meta", {})
        if not isinstance(meta, dict):
            return error(-32602, "Invalid metadata", key)
        if method == "ping":
            result = {}
        elif method == "initialize" and self.stage == "new":
            client = params.get("clientInfo")
            if not (isinstance(client, dict) and isinstance(params.get("capabilities"), dict)
                    and isinstance(params.get("protocolVersion"), str)
                    and all(isinstance(client.get(k), str) for k in ("name", "version"))):
                return error(-32602, "Invalid handshake", key)
            result = {"protocolVersion": VERSION, "capabilities": {"tools": {"listChanged": False}},
                      "serverInfo": {"name": "court-desk", "version": "1.0"}}
            self.stage = "hello"
        elif self.stage != "ready":
            return error(-32002, "Not initialized", key)
        elif method == "tools/list":
            if params:
                return error(-32602, "Single page only", key)
            result = {"tools": [TOOL]}
        elif method == "tools/call":
            if set(params) != {"name", "arguments"} or params["name"] != "slots":
                return error(-32602, "Unknown tool or bad parameters", key)
            args = params["arguments"]
            if not (type(args) is dict and set(args) == {"hall", "hour"}
                    and args["hall"] in HALLS and type(args["hour"]) is int and args["hour"] in HOURS):
                return error(-32602, "Bad slot parameters", key)
            row = self.db.execute("SELECT free FROM stock WHERE hall=? AND hour=?",
                                  (args["hall"], args["hour"])).fetchone()
            if row is None:
                result = {"isError": True, "content": [{"type": "text", "text": "场次未开放"}]}
            else:
                item = dict(args, free=row[0])
                result = {"isError": False, "structuredContent": item,
                          "content": [{"type": "text", "text": encode(item)}]}
        else:
            return error(-32601, "Method not found", key)
        return {"jsonrpc": "2.0", "id": key, "result": result}


def serve(path):
    db = sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro", uri=True, timeout=2)
    try:
        db.execute("PRAGMA query_only=ON")
        server = Server(db)
        while True:
            raw = sys.stdin.buffer.readline(LIMIT+1)
            if not raw:
                return
            if len(raw) > LIMIT:
                print(encode(error(-32600, "Frame too large")), flush=True)
                return
            try:
                request = decode(raw)
            except (ValueError, RecursionError):
                reply = error(-32700, "Parse error")
            else:
                try:
                    reply = server.reply(request)
                except sqlite3.Error:
                    reply = error(-32603, "Storage unavailable", request.get("id"))
            if reply is not None:
                print(encode(reply), flush=True)
    finally:
        db.close()


if __name__ == "__main__":
    serve(sys.argv[1])
