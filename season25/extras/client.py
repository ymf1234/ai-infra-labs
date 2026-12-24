"""本季球馆专用的只读 MCP 子集客户端。每次查询启动一次固定服务。"""
from pathlib import Path
from threading import Timer
import json
import subprocess
import sys

VERSION = "2025-11-25"
SERVICE = Path(__file__).resolve().with_name("tools_stdio.py")
LIMIT = 8192
TIMEOUT = 6.0
CAPACITY = {("东馆", 20): 2, ("东馆", 21): 1, ("西馆", 20): 1}
SCHEMA = {
    "type": "object",
    "properties": {
        "hall": {"type": "string", "enum": ["东馆", "西馆"]},
        "hour": {"type": "integer", "enum": [20, 21]},
    },
    "required": ["hall", "hour"],
    "additionalProperties": False,
}


def _require(ok, message="球馆服务回执不符合约定"):
    if not ok:
        raise ValueError(message)


def _unique(pairs):
    result = dict(pairs)
    _require(len(result) == len(pairs), "回执含重复字段")
    return result


def _decode(text):
    def reject(_):
        raise ValueError("回执包含非法数值")

    try:
        return json.loads(text, object_pairs_hook=_unique, parse_constant=reject)
    except RecursionError:
        raise ValueError("回执嵌套过深") from None


def _encode(obj):
    # 比较两个 JSON 对象时也要区分 true、1 和 1.0。
    return json.dumps(obj, ensure_ascii=True, sort_keys=True, allow_nan=False)


def _request(proc, seq, method, params):
    msg = {"jsonrpc": "2.0", "method": method, "params": params}
    if seq is not None:
        msg["id"] = seq
    proc.stdin.write((_encode(msg) + "\n").encode("utf-8"))
    proc.stdin.flush()
    if seq is None:  # initialized 是通知，不等待答复。
        return
    raw = proc.stdout.readline(LIMIT + 1)
    _require(len(raw) <= LIMIT and raw.endswith(b"\n"), "回执缺失、未结束或过长")
    reply = _decode(raw.decode("utf-8"))
    _require(type(reply) is dict and reply.get("jsonrpc") == "2.0"
             and type(reply.get("id")) is int and reply["id"] == seq)
    _require(set(reply) == {"jsonrpc", "id", "result"} and type(reply["result"]) is dict,
             "球馆服务未返回正常结果")
    return reply["result"]


def _query(proc, hall, hour):
    hello = _request(proc, 1, "initialize", {
        "protocolVersion": VERSION, "capabilities": {},
        "clientInfo": {"name": "court-reader", "version": "1.0"},
    })
    caps = hello.get("capabilities")
    server = hello.get("serverInfo")
    _require(hello.get("protocolVersion") == VERSION and type(caps) is dict
             and type(caps.get("tools")) is dict and type(server) is dict
             and server.get("name") == "court-desk" and type(server.get("version")) is str,
             "协议版本或工具能力不匹配")

    _request(proc, None, "notifications/initialized", {})
    page = _request(proc, 2, "tools/list", {})
    tools = page.get("tools")
    _require("nextCursor" not in page and type(tools) is list and len(tools) == 1
             and type(tools[0]) is dict and tools[0].get("name") == "slots"
             and _encode(tools[0].get("inputSchema")) == _encode(SCHEMA),
             "单页工具清单与本地白名单不符")

    args = {"hall": hall, "hour": hour}
    result = _request(proc, 3, "tools/call", {"name": "slots", "arguments": args})
    blocks = result.get("content")
    _require(type(blocks) is list and len(blocks) == 1 and type(blocks[0]) is dict
             and blocks[0].get("type") == "text" and type(blocks[0].get("text")) is str)
    if result.get("isError") is True:
        raise ValueError("场次未开放" if blocks[0]["text"] == "场次未开放" else "查场失败")
    item = result.get("structuredContent")
    _require(result.get("isError") is False and type(item) is dict
             and set(item) == {"hall", "hour", "free"} and item["hall"] == hall
             and type(item["hour"]) is int and item["hour"] == hour
             and type(item["free"]) is int and 0 <= item["free"] <= CAPACITY.get((hall, hour), -1),
             "回传场次或库存超出范围")
    _require(_encode(_decode(blocks[0]["text"])) == _encode(item), "两份余位结果不一致")
    return item


def lookup(path, hall, hour):
    """查询本季固定场次。输入错误、未开放或不合规回执抛出 ValueError。"""
    _require(type(hall) is str and hall in ("东馆", "西馆")
             and type(hour) is int and hour in (20, 21), "无效场馆或时间")
    try:
        db = Path(path).resolve()
        _require(db.is_file(), "请提供已有的球馆数据库")
    except (OSError, TypeError, RuntimeError) as exc:
        raise ValueError("数据库路径无效") from exc

    cmd = [sys.executable, "-I", "-B", "-S", str(SERVICE), str(db)]
    # 共用一只计时器，涵盖全部交互和 EOF，避免无换行或静默的对端让 readline 挂起。
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, shell=False) as proc:
        timer = Timer(TIMEOUT, proc.kill)
        timer.start()
        try:
            item = _query(proc, hall, hour)
            proc.stdin.close()
            _require(not proc.stdout.read(1), "意外的额外回执")
            _require(proc.wait() == 0, "球馆服务异常结束")
            return item
        except OSError as exc:
            raise ValueError("球馆服务通信失败") from exc
        finally:
            timer.cancel()
            timer.join()
            if proc.poll() is None:
                proc.kill()
            proc.wait()
