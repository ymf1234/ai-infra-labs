"""用真实的回环套接字和替身服务检查 HTTP 边界。"""
from http.client import HTTPConnection
import json
import socket
from threading import Thread
import unittest
from unittest.mock import Mock, patch

from server import MAX_BODY, _metrics, make_server


class HttpTests(unittest.TestCase):
    def setUp(self):
        self.svc = Mock(spec=["status", "visit", "batch"])
        self.svc.status.return_value = {"active": "v1"}
        self.svc.visit.return_value = {"people": 64, "rule": "二号停车场"}
        self.svc.batch.return_value = [{"people": 64}, {"people": 96}]
        with patch("socket.getfqdn", side_effect=AssertionError("unexpected DNS lookup")):
            self.server = make_server(self.svc)
        self.address = self.server.server_address
        thread = Thread(target=self.server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.server.shutdown)

    def request(self, path, body=None, status=200, media="application/json"):
        conn = HTTPConnection(*self.address, timeout=5)
        try:
            headers = {"Content-Type": media} if media else {}
            conn.request("GET" if body is None else "POST", path, body=body, headers=headers)
            resp = conn.getresponse()
            raw = resp.read()
            self.assertEqual(resp.status, status, raw)
            self.assertEqual(resp.getheader("Content-Type"), "application/json; charset=utf-8")
            self.assertEqual(len(raw), int(resp.getheader("Content-Length")))
            self.assertEqual(resp.getheader("Cache-Control"), "no-store")
            return json.loads(raw.decode("utf-8"))
        finally:
            conn.close()

    def test_health_and_post(self):
        self.assertEqual(self.address[0], "127.0.0.1")
        self.assertGreater(self.address[1], 0)
        self.assertEqual(self.request("/health"), {"active": "v1"})
        self.svc.status.assert_called_once_with()
        payload = {"booked": 80, "question": "东馆北门停车"}
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        answer = self.request("/visit", body, media='application/json; charset="UTF-8"')
        self.assertEqual(answer, self.svc.visit.return_value)
        self.svc.visit.assert_called_once_with(payload)
        batch = [payload, {"booked": 120}]
        result = self.request("/batch", json.dumps(batch).encode())
        self.assertEqual(result, self.svc.batch.return_value)
        self.svc.batch.assert_called_once_with(batch)
        self.assertEqual(self.request("/metrics")["requests"], 2)

    def test_routes_and_limits(self):
        self.request("/unknown", status=404)
        self.request("/visit", status=404)
        self.request("/health", b"{}", 404)
        self.request("/visit", b"{}", 415, media=None)
        self.request("/visit", b"{}", 415, media="text/plain")
        self.request("/visit", b"{}", 415, media="application/json; charset=latin1")
        full = b"{}" + b" " * (MAX_BODY-2)
        self.request("/visit", full + b" ", 413)
        self.assertEqual(self.svc.mock_calls, [])
        self.request("/visit", full)
        self.svc.visit.assert_called_once_with({})

    def test_bad_json(self):
        for body in (b"", b"{", b"{}{}", b'{"s":"\xff"}', b'{"x":{"k":1,"k":2}}',
                     b'{"x":NaN}', b'{"x":Infinity}', b'{"x":-Infinity}', b'{"x":1e999}',
                     b'{"x":"\\ud800"}', b"[" * 1500 + b"]" * 1500):
            with self.subTest(prefix=body[:20]):
                self.request("/visit", body, 400)
        self.svc.visit.assert_not_called()
        self.assertEqual(self.request("/metrics")["requests"], 0)

    def test_lengths(self):
        for header, code in [("", 411), ("Content-Length: +2\r\n", 400),
                             ("Content-Length: 5\r\n", 400),
                             ("Content-Length: 2\r\nContent-Length: 2\r\n", 400),
                             ("Transfer-Encoding: chunked\r\nContent-Length: 2\r\n", 400)]:
            with self.subTest(header=header), socket.create_connection(self.address, 5) as conn:
                head = "POST /visit HTTP/1.0\r\nContent-Type: application/json\r\n"
                conn.sendall((head+header+"\r\n{}").encode())
                conn.shutdown(socket.SHUT_WR)
                with conn.makefile("rb") as stream:
                    self.assertEqual(int(stream.readline().split()[1]), code)
        self.svc.visit.assert_not_called()

    def test_incomplete_body_timeout(self):
        self.server.RequestHandlerClass.timeout = 0.2
        with socket.create_connection(self.address, 5) as conn:
            conn.sendall(b"POST /visit HTTP/1.0\r\nContent-Type: application/json\r\n"
                         b"Content-Length: 2\r\n\r\n{")
            with conn.makefile("rb") as stream:
                self.assertEqual(int(stream.readline().split()[1]), 408)
        self.svc.visit.assert_not_called()
        self.assertEqual(self.request("/health"), {"active": "v1"})

    def test_service_errors(self):
        self.svc.visit.side_effect = ValueError("private input")
        self.assertEqual(self.request("/visit", b"{}", 400), {"error": "bad_request"})
        self.svc.batch.side_effect = RuntimeError("private batch")
        self.assertEqual(self.request("/batch", b"[]", 503), {"error": "unavailable"})
        self.svc.status.side_effect = RuntimeError("private status")
        self.assertEqual(self.request("/health", status=503), {"error": "unavailable"})
        self.svc.visit.side_effect = None
        for data in (["shape"], {"value": float("nan")}, {"value": object()}):
            self.svc.visit.return_value = data
            self.assertEqual(self.request("/visit", b"{}", 503), {"error": "unavailable"})
        self.assertEqual(self.request("/metrics")["requests"], 4)

    def test_metrics_window(self):
        self.assertIsNone(self.request("/metrics")["p95_ms"])
        self.svc.visit.side_effect = RuntimeError()
        self.request("/visit", b"{}", 503)
        self.svc.visit.side_effect = None
        for _ in range(99):
            self.request("/visit", b"{}")
        data = self.request("/metrics")
        self.assertEqual((data["requests"], data["failures"], data["failure_rate"]), (100, 1, .01))
        self.assertGreaterEqual(data["p95_ms"], 0)
        self.request("/visit", b"{}")
        after = self.request("/metrics")
        self.assertEqual((after["requests"], after["failures"]), (100, 0))

    def test_nearest_rank(self):
        cases = [(n, False) for n in range(20, 0, -1)]
        self.assertEqual(_metrics(cases)["p95_ms"], 19)
        self.assertEqual(_metrics(cases[1:])["p95_ms"], 19)


if __name__ == "__main__":
    unittest.main()
