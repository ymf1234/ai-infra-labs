"""跨模块验收。每次在空目录中重建服务，实际启动本机端口。"""
from http.client import HTTPConnection
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
from unittest.mock import patch

from server import make_server
from venue import Bundle, Venue, bucket, demo, initialize, read, replace_json


def ticket(**fields):
    return dict({"id": "S1", "game": "E02", "hall": "东馆", "day": 10,
                 "booked": 100, "text": "南门停车"}, **fields)


class PlatformTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.service = initialize(self.root)

    def test_drill_reproduces_lesson_340(self):
        folder = self.root / "fault"
        trace = demo(folder)
        self.assertEqual(trace["weight"], "4/5")
        self.assertEqual(trace["baseline_mae"], 20)
        for v in ("v1", "v2"):
            self.assertEqual(trace["before"][v], {"ok": True, "mae": 1, "passed": 3, "questions": 3})
        self.assertEqual([trace[k]["bucket"] for k in ("canary", "control", "replay")], [13, 42, 13])
        self.assertEqual([trace[k]["predicted"] for k in ("canary", "control", "replay")], [80, 79, 79])
        self.assertEqual(trace["canary"]["answer"], "三号停车场")
        self.assertEqual(trace["replay"]["answer"], "一号停车场")
        self.assertEqual(trace["replay"]["cite"], ("东馆", "P2", 1))
        self.assertEqual(trace["after"]["checks"]["v2"]["passed"], 3)
        self.assertFalse(trace["after"]["checks"]["v2"]["ok"])
        self.assertEqual(trace["after"]["checks"]["v1"]["passed"], 4)
        self.assertEqual(read(folder / "trace.json")["after"], trace["after"])
        reloaded = Venue(folder)
        with self.assertRaises(ValueError):
            reloaded.launch(20)
        self.assertEqual(reloaded.limit(), 0)

    def test_publish_and_idempotent_rollback(self):
        old = self.service.visit(ticket())
        manager = Venue(self.root)
        manager.launch(20)
        self.assertEqual(self.service.visit(ticket())["predicted"], 80)
        self.assertEqual(self.service.visit(ticket(game="E03"))["version"], "v1")
        manager.launch(100)
        self.assertEqual(self.service.visit(ticket(game="E03"))["version"], "v2")
        manager.rollback()
        manager.rollback()
        self.assertEqual(self.service.visit(ticket()), old)
        self.assertEqual(old["predicted"], 79)

    def test_source_and_bucket_validation(self):
        self.assertEqual([bucket(g) for g in ("E01", "E02", "E03", "E04")], [23, 13, 42, 12])
        for value in ("", "E/1", "E"*33, [], None, True):
            with self.assertRaises(ValueError):
                bucket(value)
        for amount in (-1, True, 101, 0, "20", 20.0):
            with self.assertRaises(ValueError):
                self.service.launch(amount)
        self.assertEqual(self.service.limit(), 0)
        with self.assertRaises(ValueError):
            initialize(self.root)

    def test_invalid_manifest(self):
        ok = read(self.root / "v2.json")
        for change in ({"version": "v1"}, {"weight": [1, 0]}, {"contract": {}},
                       {"weight": [True, 5]}, {"rules": None},
                       {"contract": dict(ok["contract"], schema=True)}):
            with self.assertRaises(ValueError):
                Bundle(dict(ok, **change), "v2")

    def test_interrupted_publication_preserves_entry(self):
        files = sorted(self.root.iterdir())
        with patch("venue.os.replace", side_effect=OSError("演练中断")):
            with self.assertRaises(OSError):
                self.service.launch(20)
        self.assertEqual(sorted(self.root.iterdir()), files)
        self.assertEqual(Venue(self.root).limit(), 0)

    def test_invalid_route_is_not_a_client_error(self):
        for data in ("{", "[]", '{"canary":true}', '{"canary":-1}', '{"canary":101}'):
            self.service.route.write_text(data, encoding="utf-8")
            with self.assertRaises(RuntimeError):
                self.service.visit(ticket())

    def test_rollback_requires_ready_old_bundle(self):
        self.service.launch(100)
        file = self.root / "v1.json"
        data = read(file)
        data["weight"] = [1, 1]
        replace_json(file, data)
        with self.assertRaises(ValueError):
            Venue(self.root).rollback()
        self.assertEqual(self.service.limit(), 100)

    def test_batch_reorders_and_isolates_malformed_rows(self):
        self.service.launch(100)
        rows = [ticket(id="C", booked=80), ticket(id="B", booked=True),
                ticket(id="A", booked=120), ticket(id="D", booked=80)]
        result = self.service.batch(rows)
        self.assertEqual([r["id"] for r in result], ["C", "B", "A", "D"])
        self.assertEqual([r.get("predicted") for r in result], [64, None, 96, 64])
        self.assertIn("error", result[1])
        for batch in ([], {}, [ticket(), ticket()], [ticket(id="")], [ticket()] * 101):
            with self.assertRaises(ValueError):
                self.service.batch(batch)

    def test_pin_route_for_entire_batch(self):
        self.service.launch(20)
        run = self.service._run
        def switch(row, limit):
            result = run(row, limit)
            self.service.rollback()
            return result
        with patch.object(self.service, "_run", side_effect=switch):
            rows = self.service.batch([ticket(id="A"), ticket(id="B")])
        self.assertEqual([r["version"] for r in rows], ["v2", "v2"])
        self.assertEqual(self.service.visit(ticket())["version"], "v1")

    def test_cached_int_does_not_admit_bool(self):
        self.assertEqual(self.service.visit(ticket(booked=1))["predicted"], 1)
        for row in (ticket(booked=True), ticket(booked=1.0), ticket(booked=-1),
                    ticket(actual=72), ticket(day=True), ticket(text=[]), {}):
            with self.assertRaises(ValueError):
                self.service.visit(row)

    def test_actual_service_over_http(self):
        server = make_server(self.service)
        thread = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)

        def send(path, payload=None, status=200):
            conn = HTTPConnection(*server.server_address, timeout=5)
            try:
                if payload is None:
                    conn.request("GET", path)
                else:
                    body = json.dumps(payload, ensure_ascii=False).encode()
                    conn.request("POST", path, body, {"Content-Type": "application/json"})
                response = conn.getresponse()
                self.assertEqual(response.status, status)
                return json.loads(response.read())
            finally:
                conn.close()

        self.assertEqual(send("/health")["canary"], 0)
        self.assertEqual(send("/visit", ticket())["version"], "v1")
        manager = Venue(self.root)
        manager.launch(20)
        self.assertEqual(send("/visit", ticket())["predicted"], 80)
        rows = send("/batch", [ticket(id="z", text="北门停车"), ticket(id="a", text="存包"),
                               ticket(id="b", text="停车"), ticket(id="c", booked=0.1)])
        self.assertEqual(rows[0]["cite"], ["东馆", "P1", 10])
        self.assertEqual([r.get("action") for r in rows], ["答复", "拒答", "追问", None])
        self.assertIn("error", rows[-1])
        send("/visit", ticket(booked=False), 400)
        manager.rollback()
        self.assertEqual(send("/visit", ticket())["predicted"], 79)
        stats = send("/metrics")
        self.assertEqual((stats["requests"], stats["failures"]), (4, 0))
        self.assertGreaterEqual(stats["p95_ms"], 0)
        self.service.route.write_text("{", encoding="utf-8")
        send("/visit", ticket(), 503)
        self.assertAlmostEqual(send("/metrics")["failure_rate"], 1/5)
