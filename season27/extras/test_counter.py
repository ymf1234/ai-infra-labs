from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import closing
from threading import Barrier
from counter import Store, fit, allocate, predict
import sqlite3
import unittest


class Acceptance(unittest.TestCase):
    def setUp(self):
        self.work = TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.path = Path(self.work.name) / "lab.sqlite"
        self.s = s = Store(self.path)
        self.addCleanup(s.close)
        s.register("A", 4, 2)
        s.register("B", 2, 1)

    def test_training(self):
        self.assertEqual(fit([(10, 8), (20, 16)]), (4, 5))
        self.assertEqual(fit([(0, 9), (4, 0)]), (0, 1))
        for bad in [[], [(0, 0)], [(-1, 0)], [(1, True)], [(1, 1.2)]]:
            with self.assertRaises(ValueError):
                fit(bad)

    def test_conflicts(self):
        s = self.s
        s.submit("A", "01", 0)
        self.assertEqual(s.submit("A", "01", 0), "base")
        with self.assertRaises(ValueError):
            s.submit("A", "01", 1)
        self.assertEqual(s.report("B"), [])
        s.submit("B", "01", 40)
        self.assertEqual(len(s.report("A")), 1)
        with self.assertRaises(LookupError):
            s.submit("C", "01", 40)

    def test_admission(self):
        s = self.s
        for key in ("1", "2"):
            s.submit("B", key, 10)
        with self.assertRaises(OverflowError):
            s.submit("B", "3", 10)
        self.assertEqual(s.submit("B", "1", 10), "base")
        s.submit("A", "3", 10)
        self.assertEqual(len(s.report("A")), 1)

    def test_round_robin(self):
        s = self.s
        for shop, n in [("A", 4), ("B", 2)]:
            for i in range(n):
                s.submit(shop, str(i), 12)
        self.assertEqual("".join(s.claim(0).shop for _ in range(6)), "AABAAB")
        self.assertIsNone(s.claim(4))

    def test_expire(self):
        s = self.s
        s.submit("A", "1", 1)
        a = s.claim(0)
        self.assertIsNone(s.claim(4))
        self.assertFalse(s.finish(a, 5))
        b = s.claim(5)
        self.assertFalse(s.finish(a, 6))
        self.assertFalse(s.finish(b._replace(num=7), 6))
        self.assertTrue(s.finish(b, 6))
        self.assertFalse(s.finish(b, 6))

    def test_version(self):
        s = self.s
        s.train("A", "m", [(5, 3)])
        with self.assertRaises(LookupError):
            s.deploy("B", "m")
        with self.assertRaises(sqlite3.IntegrityError):
            s.train("A", "m", [(1, 0)])
        s.deploy("A", "m")
        s.submit("A", "1", 7)
        s.deploy("A", "base")
        s.submit("A", "2", 7)
        self.assertEqual([predict(s.claim(0)), predict(s.claim(0))], [5, 7])

    def test_delivery(self):
        s = self.s
        s.submit("B", "1", 2)
        self.assertTrue(s.finish(s.claim(0), 1))
        for i in range(3):
            s.deliver(lose_ack=True)
        with self.assertRaises(ValueError):
            s.check_delivery()
        s.deliver()
        self.assertIsNone(s.deliver())
        self.assertEqual(s.check_delivery(), (1, 4))
        s.db.execute("UPDATE receipts SET fee=0")
        with self.assertRaises(ValueError):
            s.check_delivery()

    def test_interrupted_write(self):
        s = self.s
        s.submit("A", "1", 7)
        a = s.claim(0)
        s.db.execute(
            "CREATE TRIGGER pause BEFORE INSERT ON outbox BEGIN SELECT RAISE(ABORT,'pause'); END"
        )
        with self.assertRaises(sqlite3.IntegrityError):
            s.finish(a, 1)
        self.assertIsNone(s.report("A")[0][2])
        s.db.execute("DROP TRIGGER pause")
        self.assertTrue(s.finish(a, 2))

    def test_race(self):
        self.s.submit("A", "1", 3)
        barrier = Barrier(2, timeout=8)

        def worker(_):
            with closing(Store(self.path)) as svc:
                barrier.wait()
                return svc.claim(1)

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = list(pool.map(worker, range(2)))
        self.assertEqual(sum(x is not None for x in jobs), 1)

    def test_backup(self):
        s = self.s
        s.submit("A", "1", 2)
        snap = self.path.with_name("copy.db")
        s.snapshot(snap)
        with self.assertRaises(FileExistsError):
            s.snapshot(snap)
        s.submit("B", "2", 7)
        with closing(Store.restore(snap)) as mirror:
            self.assertEqual(mirror.report("A"), s.report("A"))
            self.assertEqual(mirror.report("B"), [])

    def test_costs(self):
        for amount in range(101):
            for a in range(10):
                split = allocate(amount, {"A": a, "B": 10 - a})
                self.assertEqual(sum(split.values()), amount)
                self.assertLessEqual(abs(split["A"] - amount * a / 10), 0.5 + 1e-8)
        self.assertEqual(allocate(1, {"B": 1, "A": 1}), {"A": 1, "B": 0})
        with self.assertRaises(ValueError):
            allocate(2, {"A": 0})

    def test_strict_deploy(self):
        s = self.s
        s.register("1", 1)
        s.train("1", "2", [(1, 2)])
        for shop, version in [(1, "2"), ("1", 2), ("1", True)]:
            with self.assertRaises(ValueError):
                s.deploy(shop, version)
        self.assertEqual(s.submit("1", "x", 1), "base")

    def test_strict_lease(self):
        s = self.s
        s.submit("A", "x", 1)
        original = s.claim(1)
        for forged in [
            tuple(original),
            original._replace(epoch=True),
            original._replace(quantity=1.0),
            original._replace(num=1.0),
            original._replace(den=True),
        ]:
            self.assertFalse(s.finish(forged, 2))
        self.assertTrue(s.finish(original, 2))

    def test_clock_limit(self):
        s = self.s
        s.submit("A", "x", 1)
        with self.assertRaises(ValueError):
            s.claim(10**12, ttl=1)
        self.assertEqual(s.db.execute("SELECT epoch FROM jobs").fetchone(), (0,))

    def test_snapshot_in_transaction(self):
        dest = self.path.with_name("snap.db")
        with self.s.tx():
            with self.assertRaises(RuntimeError):
                self.s.snapshot(dest)
        self.assertFalse(dest.exists())

    def test_snapshot_rejects_invalid_source(self):
        self.s.db.execute("DELETE FROM rotation")
        with self.assertRaises(ValueError):
            self.s.snapshot(self.path.with_name("snap.db"))
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_restore_missing_or_empty(self):
        dest = self.path.with_name("empty.db")
        with self.assertRaises(FileNotFoundError):
            Store.restore(dest)
        self.assertFalse(dest.exists())
        dest.touch()
        with self.assertRaises(ValueError):
            Store.restore(dest)
        self.assertEqual(dest.stat().st_size, 0)

    def test_incompatible_snapshot(self):
        dest = self.path.with_name("snap.db")
        self.s.snapshot(dest)
        with closing(sqlite3.connect(dest, isolation_level=None)) as db:
            db.execute("ALTER TABLE jobs RENAME COLUMN epoch TO previous_epoch")
        with self.assertRaises(ValueError):
            Store.restore(dest)

    def test_consistent_ledger(self):
        s = self.s
        s.submit("A", "x", 2)
        self.assertTrue(s.finish(s.claim(0), 1))
        attempted = []
        with closing(Store(self.path)) as other:
            other.db.execute("PRAGMA busy_timeout=1")

            def inject(sql):
                if "sum(fee)" in sql.lower():
                    try:
                        other.submit("B", "y", 3)
                    except sqlite3.OperationalError:
                        attempted.append("blocked")
                    else:
                        attempted.append("committed")

            # 先确认 x，再让另一连接试图在审计与汇总之间写入。
            s.deliver()
            s.db.set_trace_callback(inject)
            try:
                self.assertEqual(s.check_delivery(), (1, 4))
            finally:
                s.db.set_trace_callback(None)
            self.assertEqual(attempted, ["blocked"])

    def test_bad_outbox(self):
        s = self.s
        s.submit("A", "x", 1)
        self.assertTrue(s.finish(s.claim(0), 1))
        s.db.execute("UPDATE outbox SET fee=0")
        with self.assertRaises(ValueError):
            s.deliver()
        self.assertEqual(s.db.execute("SELECT count(*) FROM receipts").fetchone(), (0,))

    def test_fractional_billing(self):
        s = self.s
        s.submit("A", "x", 1)
        self.assertTrue(s.finish(s.claim(0), 1))
        s.deliver()
        s.db.executescript("""UPDATE jobs SET quantity=1.5,result=1.5;
            UPDATE outbox SET result=1.5,fee=3.5;
            UPDATE receipts SET result=1.5,fee=3.5;""")
        with self.assertRaises(ValueError):
            s.check_delivery()

    def test_restore_after_ack_loss(self):
        s = self.s
        s.submit("B", "x", 2)
        self.assertTrue(s.finish(s.claim(0), 1))
        s.deliver(lose_ack=True)
        dest = self.path.with_name("snap.db")
        s.snapshot(dest)
        with closing(Store.restore(dest)) as other:
            with self.assertRaises(ValueError):
                other.check_delivery()
            self.assertEqual(other.deliver(), ("B", "x"))
            self.assertEqual(other.check_delivery(), (1, 4))
        with self.assertRaises(ValueError):
            s.check_delivery()


if __name__ == "__main__":
    unittest.main()
