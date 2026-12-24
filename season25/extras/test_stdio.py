"""独立测试固定球馆工具与客户端，使用一次性库存，不导入 desk。"""
from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import json
import sqlite3
import subprocess
import sys
import unittest

import client

PARAMS = {"protocolVersion": client.VERSION, "capabilities": {},
          "clientInfo": {"name": "tester", "version": "1"}}
ARGS = {"hall": "东馆", "hour": 20}


def frame(method, seq=None, params=None):
    obj = {"jsonrpc": "2.0", "method": method, "params": params or {}}
    if seq is not None:
        obj["id"] = seq
    return json.dumps(obj).encode() + b"\n"


class EndpointTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "模拟 库存 #1.sqlite"
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE stock(hall TEXT, hour INTEGER, initial INTEGER, "
                       "free INTEGER, PRIMARY KEY(hall,hour))")
            db.executemany("INSERT INTO stock VALUES(?,?,?,?)", [
                ("东馆",20,2,2), ("东馆",21,1,1), ("西馆",20,1,1)])

    def change_free(self, value):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE stock SET free=? WHERE hall='东馆' AND hour=20", (value,))

    def wire(self, data):
        # 此处直接送出固定测试帧，验证服务端自身也实施握手、只读和参数校验。
        args = [sys.executable, "-I", "-B", "-S", str(client.SERVICE), str(self.path)]
        child = subprocess.run(args, input=data, capture_output=True, timeout=8, check=True)
        self.assertEqual(child.stderr, b"")
        return [json.loads(s) for s in child.stdout.splitlines()]

    def test_fixture_is_read_only(self):
        before = self.path.read_bytes()
        for hall, hour, left in [("东馆",20,2), ("东馆",21,1), ("西馆",20,1)]:
            with self.subTest(hall=hall, hour=hour):
                self.assertEqual(client.lookup(self.path, hall, hour),
                                 {"hall": hall, "hour": hour, "free": left})
        with self.assertRaisesRegex(ValueError, "未开放"):
            client.lookup(self.path, "西馆", 21)
        self.assertEqual(self.path.read_bytes(), before)

    def test_zero_is_a_valid_answer(self):
        self.change_free(0)
        self.assertEqual(client.lookup(str(self.path), **ARGS)["free"], 0)

    def test_invalid_request_never_launches(self):
        with patch.object(client.subprocess, "Popen") as start:
            for hall, hour in [("南馆",20), ("东馆 ",20), (None,20), ([],20),
                               ("东馆",19), ("东馆",22), ("东馆",True),
                               ("东馆",20.0), ("东馆","20"), ("西馆",None)]:
                with self.subTest(hall=hall, hour=hour), self.assertRaises(ValueError):
                    client.lookup(self.path, hall, hour)
            missing = self.path.with_name("missing")
            for path in [missing, self.path.parent, None]:
                with self.assertRaises(ValueError):
                    client.lookup(path, **ARGS)
            self.assertFalse(missing.exists())
            start.assert_not_called()

    def test_corrupt_inventory_is_not_returned(self):
        for count in [-1, 3, None, "未知", 0.5]:
            with self.subTest(count=count), self.assertRaises(ValueError):
                self.change_free(count)
                client.lookup(self.path, **ARGS)

    def test_no_stock_table(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DROP TABLE stock")
        with self.assertRaises(ValueError):
            client.lookup(self.path, **ARGS)

    def test_server_handshake_gate(self):
        out = self.wire(frame("tools/list",1) + frame("initialize",2,PARAMS)
                        + frame("tools/list",3) + frame("notifications/initialized")
                        + frame("tools/list",4))
        self.assertEqual([r["id"] for r in out], [1,2,3,4])
        self.assertEqual(out[0]["error"]["code"], -32002)
        self.assertEqual(out[1]["result"]["protocolVersion"], client.VERSION)
        self.assertEqual(out[2]["error"]["code"], -32002)
        self.assertEqual([t["name"] for t in out[3]["result"]["tools"]], ["slots"])

    def test_server_rejects_writes_unknown_fields_and_bad_types(self):
        before = self.path.read_bytes()
        bad = [("book",ARGS), ("slots",dict(ARGS,book=True)), ("slots",{"hour":20}),
               ("slots",dict(ARGS,hour=True)), ("slots",dict(ARGS,hour=20.0)),
               ("slots",dict(ARGS,hall="南馆")), ("slots",dict(ARGS,hour=22))]
        data = frame("initialize",1,PARAMS) + frame("notifications/initialized")
        for i,(name,args) in enumerate(bad,2):
            data += frame("tools/call",i,{"name":name,"arguments":args})
        replies = self.wire(data)[1:]
        self.assertEqual([r["error"]["code"] for r in replies], [-32602]*len(bad))
        self.assertEqual(self.path.read_bytes(), before)

    def test_bad_wire_format(self):
        replies = self.wire(b'{"id":1,"id":2}\n' + b'{"val":NaN}\n'
                            + b"x"*client.LIMIT + b"\n")
        self.assertEqual([r["error"]["code"] for r in replies], [-32700,-32700,-32600])

    def test_total_timeout_reaps_child(self):
        children = []

        def wait_without_sending(proc, *_):
            children.append(proc)
            # The server blocks on stdin. The client's watchdog must close the pipe.
            self.assertEqual(proc.stdout.read(1), b"")
            raise ValueError("已关闭")

        with patch.object(client, "TIMEOUT", 0.15), patch.object(client, "_query", wait_without_sending):
            with self.assertRaises(ValueError):
                client.lookup(self.path, **ARGS)
        self.assertEqual(len(children), 1)
        self.assertIsNotNone(children[0].returncode)
        self.assertNotEqual(children[0].returncode, 0)


class ReplyTests(unittest.TestCase):
    """在内存中替换响应，确认每个阶段通过之后才发送下一条请求。"""
    def setUp(self):
        self.hello = {"protocolVersion":client.VERSION, "capabilities":{"tools":{}},
                      "serverInfo":{"name":"court-desk","version":"1.0"}}
        self.page = {"tools":[{"name":"slots","inputSchema":client.SCHEMA}]}
        self.item = dict(ARGS, free=2)
        self.call = {"isError":False, "structuredContent":self.item,
                     "content":[{"type":"text","text":json.dumps(self.item)}]}

    def check(self, *results):
        raw = b"".join(json.dumps({"jsonrpc":"2.0","id":i,"result":r}).encode()+b"\n"
                       for i,r in enumerate(results,1))
        self.proc = SimpleNamespace(stdin=BytesIO(), stdout=BytesIO(raw))
        return client._query(self.proc, **ARGS)

    def sent(self):
        return [json.loads(s) for s in self.proc.stdin.getvalue().splitlines()]

    def test_request_order(self):
        self.assertEqual(self.check(self.hello,self.page,self.call), self.item)
        requests = self.sent()
        self.assertEqual([r["method"] for r in requests],
                         ["initialize","notifications/initialized","tools/list","tools/call"])
        self.assertNotIn("id", requests[1])
        self.assertEqual(requests[-1]["params"], {"name":"slots","arguments":ARGS})

    def test_no_list_without_confirmed_version_and_capabilities(self):
        for bad in [dict(self.hello,protocolVersion="old"), dict(self.hello,capabilities={}),
                    dict(self.hello,serverInfo=None)]:
            with self.assertRaises(ValueError):
                self.check(bad)
            self.assertEqual(len(self.sent()), 1)

    def test_no_call_without_allowed_schema(self):
        for page in [{"tools":[]}, dict(self.page,nextCursor="second"),
                     {"tools":[{"name":"book","inputSchema":client.SCHEMA}]},
                     {"tools":[{"name":"slots","inputSchema":{}}]}]:
            with self.assertRaises(ValueError):
                self.check(self.hello, page)
            self.assertEqual(len(self.sent()), 3)

    def test_result_must_match_request_and_text(self):
        for bad in [dict(self.item,free=True), dict(self.item,free=2.0), dict(self.item,free=3),
                    dict(self.item,hour=20.0), dict(self.item,hour=21), dict(self.item,hall="西馆"),
                    dict(self.item,extra="test"), ARGS]:
            blocks = [{"type":"text","text":json.dumps(bad)}]
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.check(self.hello,self.page,dict(self.call,structuredContent=bad,content=blocks))
        for call in [dict(self.call,isError=0), dict(self.call,content=[]),
                     dict(self.call,structuredContent=dict(self.item,free=1))]:
            with self.assertRaises(ValueError):
                self.check(self.hello,self.page,call)

    def test_malformed_response(self):
        for raw in [b'{"jsonrpc":"2.0","id":2,"result":{}}\n',
                    b'{"jsonrpc":"2.0","id":true,"result":{}}\n',
                    b'{"jsonrpc":"2.0","id":1,"id":1,"result":{}}\n',
                    b'{"jsonrpc":"2.0","id":1,"result":{}}',
                    b'{"jsonrpc":"2.0","id":1,"result":{},"error":{}}\n',
                    b'{"jsonrpc":"2.0","id":1,"result":{"a":NaN}}\n',
                    b" "*client.LIMIT + b"\n", b"\xff\n"]:
            fake = SimpleNamespace(stdin=BytesIO(), stdout=BytesIO(raw))
            with self.assertRaises(ValueError):
                client._request(fake,1,"initialize",PARAMS)


if __name__ == "__main__":
    unittest.main()
