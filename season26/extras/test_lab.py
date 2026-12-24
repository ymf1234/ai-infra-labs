"""命令行状态、静态报告与本机只读采集接口。"""

from http.client import HTTPConnection
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

import lab


class InterfaceTests(unittest.TestCase):
    def setUp(self):
        self.data = lab.load()
        self.report = lab.analyze(self.data)

    def cli(self, *args, status=0):
        result = subprocess.run(
            [sys.executable, "-B", "-S", "lab.py", *args],
            cwd=lab.HERE,
            capture_output=True,
            encoding="utf-8",
        )
        self.assertEqual(result.returncode, status, result.stderr)
        return result.stdout if status != 2 else result.stderr

    def test_fault_rehearsals(self):
        for name in ("trace", "conflict", "idle"):
            with self.subTest(name=name):
                self.assertIn("无法验收", self.cli("gate", "--fault", name, status=2))
        for name, key in [
            ("budget", "budget"),
            ("regression", "no_regression"),
            ("no-good", "savings"),
        ]:
            with self.subTest(name=name):
                d = json.loads(self.cli("gate", "--fault", name, status=1))
                self.assertFalse(d["checks"][key])
        ticks = json.loads(self.cli("json", "--fault", "gap"))["alerts"]
        self.assertTrue(ticks[10]["unresolved"])
        self.assertEqual(ticks[22]["notify"], "resolve")
        self.assertEqual(lab.load(), self.data)

    def test_cli_output_formats(self):
        self.assertEqual(self.cli("demo").strip(), lab.demo(self.report))
        self.assertEqual(json.loads(self.cli("gate")), self.report["decision"])
        self.assertEqual(json.loads(self.cli("json")), self.report)
        self.assertIn("venue_replay_minute 13\n", self.cli("metrics", "--minute", "13"))
        self.assertIn("不在回放范围", self.cli("metrics", "--minute", "28", status=2))
        self.assertIn("端口越界", self.cli("serve", "--port", "65536", status=2))

    def test_gate_reject_vs_invalid_input(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "case-copy.json"
            self.data["acceptance"]["max_bill_fen"] = 809
            path.write_text(json.dumps(self.data), encoding="utf-8")
            d = json.loads(self.cli("gate", "--input", path, status=1))
            self.assertFalse(d["accept"])
            self.assertFalse(d["checks"]["budget"])
            self.assertIn("扩容暂缓", self.cli("html", "--input", path))
            for invalid in ['{"tickets":[], "tickets":[]}', '{"f":3.1}', '{"v":NaN}', "[]", "{"]:
                path.write_text(invalid, encoding="utf-8")
                self.assertIn("无法验收", self.cli("gate", "--input", path, status=2))

    def test_page_matches_input_and_escapes_log(self):
        html = (lab.HERE / "report.html").read_text(encoding="utf-8")
        self.assertEqual(self.cli("html").strip(), html.strip())
        self.assertEqual(lab.page(self.report), html)
        detail = "</script><b>untrusted</b>"
        self.data["expanded"]["trace"]["logs"][1]["detail"] = detail
        page = lab.page(lab.analyze(self.data))
        self.assertNotIn(detail, page)
        self.assertIn(r"\u003c/script>", page)

    def test_dashboard_uses_imported_source(self):
        model = json.loads((lab.HERE / "grafana.json").read_text(encoding="utf-8"))
        self.assertEqual(model["__inputs"][0]["name"], "DS_PROMETHEUS")
        self.assertEqual(len(set(p["id"] for p in model["panels"])), 10)
        for panel in model["panels"]:
            self.assertFalse(panel["fieldConfig"]["defaults"]["custom"]["spanNulls"])
            self.assertEqual(panel["datasource"]["uid"], "${DS_PROMETHEUS}")
            for t in panel["targets"]:
                self.assertEqual(panel["datasource"], t["datasource"])
                if t["expr"] != "vector(4)":
                    self.assertIn('job="venue26"', t["expr"])

    def test_local_read_only_clock_and_scrape(self):
        seconds = [100]
        with lab.server(self.report, 0, lambda: seconds[0]) as server:
            self.assertEqual(server.server_address[0], "127.0.0.1")
            task = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
            task.start()

            def get(path="/metrics", method="GET", expect=200):
                client = HTTPConnection(*server.server_address, timeout=4)
                try:
                    client.request(method, path)
                    res = client.getresponse()
                    self.assertEqual(res.status, expect)
                    if path == "/metrics" and expect == 200:
                        self.assertIn("version=0.0.4", res.getheader("Content-Type"))
                    return res.read().decode()
                finally:
                    client.close()

            try:
                first = get()
                self.assertEqual(get(), first)
                self.assertIn('venue_requests_total{version="baseline"} 10\n', first)
                self.assertIn("venue_replay_minute 1\n", first)
                seconds[0] += 15
                self.assertIn('venue_requests_total{version="baseline"} 20\n', get())
                seconds[0] = 100 + 60 * 9
                self.assertIn("venue_replay_minute 10\n", get())
                self.assertIn("venue_window_ready 1\n", get())
                seconds[0] = 100 + 60 * 27
                self.assertIn("venue_replay_minute 1\n", get())
                self.assertEqual(get("/"), lab.page(self.report))
                get("/case.json", expect=404)
                get("/metrics", "POST", 501)
            finally:
                server.shutdown()
                task.join(timeout=4)
                self.assertFalse(task.is_alive())
