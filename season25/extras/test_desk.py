"""本机单日预约账本测试。每例独占临时数据库，无需启动服务或联网。"""

import subprocess
import sys
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from desk import (Stop, advance, approve, check, connect, finish, forget,
                  preference, remember, request, take)


FORM = (7, "甲", "东馆", 20, 1)
TICKET = {"job": 7, "gen": 1, "until": 3}
FIRST = {"receipt": 7, "replayed": False}
REPLAY = {"receipt": 7, "replayed": True}

# 子进程不经过 Python 的异常回收、连接关闭或 finally，父进程必须重新开库核验。
CRASH = """
import os, sys
sys.path.insert(0, sys.argv[1])
from desk import connect, finish
with connect(sys.argv[2]) as db:
    if sys.argv[3] == 'debit':
        finish(db, 7, 1, after_debit=lambda: os._exit(73))
        raise AssertionError('没有执行提交前钩子')
    result = finish(db, 7, 1)
    if result != {'receipt': 7, 'replayed': False}:
        raise AssertionError(result)
    os._exit(74)
"""


class DeskTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="court-")
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "球馆 账本.sqlite"
        with connect(self.path, init=True) as db:
            self.balanced(db)

    def balanced(self, db, receipts=0, *, east=2, late=1, west=1):
        """按每个场次逐项核算，不能让两个场次的误差相抵。"""
        view = check(db)
        self.assertEqual(view["issues"], [], view)
        self.assertEqual(view["receipts"], receipts)
        expected = {("东馆", 20): east, ("东馆", 21): late, ("西馆", 20): west}
        self.assertEqual(len(view["stock"]), len(expected))
        self.assertEqual({(hall, h): free for hall, h, free in view["stock"]}, expected)
        self.assertEqual(len(dict(view["jobs"])), len(view["jobs"]))
        return dict(view["jobs"])

    def ready(self, db, form=FORM, ttl=10):
        self.assertEqual(request(db, *form), "waiting")
        self.assertEqual(approve(db, *form, ttl), "ready")

    def leased(self, db):
        self.ready(db)
        self.assertEqual(take(db), TICKET)

    def race(self, actions):
        """各自开库，全部就位后同时派发。结果按提交顺序收集，不假设谁先抢到。"""
        gate = threading.Barrier(len(actions), timeout=15)

        def run(call):
            with connect(self.path) as db:
                gate.wait()
                return call(db)

        with ThreadPoolExecutor(max_workers=len(actions)) as pool:
            return list(pool.map(run, actions))

    def crash(self, point, code):
        source_dir = Path(__file__).resolve().parent
        args = [sys.executable, "-I", "-S", "-B", "-X", "utf8", "-c", CRASH,
                str(source_dir), str(self.path), point]
        proc = subprocess.run(args, cwd=self.path.parent, capture_output=True, timeout=20)
        self.assertEqual(proc.returncode, code, proc.stderr.decode("utf-8", "replace"))
        self.assertEqual(proc.stdout, b"")
        self.assertEqual(proc.stderr, b"")

    def test_empty_and_check_is_read_only(self):
        with connect(self.path) as db:
            db.execute("PRAGMA query_only=ON")
            self.assertEqual(self.balanced(db), {})
            self.assertEqual(check(db), check(db))
            self.assertEqual(db.total_changes, 0)

    def test_waiting_does_not_authorize_booking(self):
        with connect(self.path) as db:
            self.assertEqual(request(db, *FORM), "waiting")
            self.assertIsNone(take(db))
            with self.assertRaises(Stop):
                finish(db, 7, 1)
            self.assertEqual(self.balanced(db), {7: "waiting"})
            approve(db, *FORM, 10)
            with self.assertRaises(Stop):
                finish(db, 7, 1)
            self.assertEqual(self.balanced(db), {7: "ready"})

    def test_request_rejects_bad_fields_without_residue(self):
        cases = [(0, x) for x in (0, -1, True, "7", 7.0)]
        cases += [(1, "丁"), (2, "南馆"), (3, "20"), (3, 20.0), (3, 19)]
        cases += [(4, x) for x in (True, 0, -1, 3, "1", 1.0)]
        with connect(self.path) as db:
            for index, value in cases:
                args = list(FORM)
                args[index] = value
                with self.subTest(form=args), self.assertRaises(Stop):
                    request(db, *args)
            with self.assertRaises(Stop):
                request(db, 7, "甲", "西馆", 21, 1)
            self.assertEqual(self.balanced(db), {})

    def test_request_same_number_different_arguments(self):
        with connect(self.path) as db:
            request(db, *FORM)
            self.assertEqual(request(db, *FORM), "waiting")
            for index, value in [(1, "乙"), (2, "西馆"), (3, 21), (4, 2)]:
                form = list(FORM)
                form[index] = value
                with self.subTest(form=form), self.assertRaises(Stop):
                    request(db, *form)
            self.assertEqual(self.balanced(db), {7: "waiting"})
            approve(db, *FORM, 10)
            self.assertEqual(take(db), TICKET)

    def test_approval_binds_all_fields_and_ttl(self):
        with connect(self.path) as db:
            request(db, *FORM)
            cases = [(0, 8), (1, "乙"), (2, "西馆"), (3, 21), (4, 2),
                     (4, True), (3, 20.0), (5, 0), (5, -2), (5, True)]
            for index, value in cases:
                args = [*FORM, 10]
                args[index] = value
                with self.subTest(approval=args), self.assertRaises(Stop):
                    approve(db, *args)
            self.assertEqual(self.balanced(db), {7: "waiting"})
            self.assertEqual(approve(db, *FORM, 10), "ready")

    def test_duplicate_approval_cannot_reset_work(self):
        with connect(self.path) as db:
            self.ready(db)
            for stage in ("ready", "leased", "done"):
                with self.subTest(stage=stage), self.assertRaises(Stop):
                    approve(db, *FORM, 10)
                if stage == "ready":
                    self.assertEqual(take(db), TICKET)
                elif stage == "leased":
                    self.assertEqual(finish(db, 7, 1), FIRST)
            self.assertIsNone(take(db))
            self.assertEqual(self.balanced(db, 1, east=1), {7: "done"})

    def test_approval_order_not_job_number_or_request_order(self):
        forms = [FORM, (9, "乙", "东馆", 21, 1), (3, "丙", "西馆", 20, 1)]
        with connect(self.path) as db:
            for form in forms:
                request(db, *form)
            for i in (1, 2, 0):
                approve(db, *forms[i], 10)
            self.assertEqual([take(db)["job"] for _ in forms], [9, 3, 7])
            self.assertIsNone(take(db))
            for job in (3, 7, 9):
                finish(db, job, 1)
            self.assertEqual(self.balanced(db, 3, east=1, late=0, west=0),
                             {7: "done", 9: "done", 3: "done"})

    def test_expired_approval_cannot_be_claimed(self):
        with connect(self.path) as db:
            self.ready(db, ttl=2)
            advance(db, 2)
            self.assertIsNone(take(db))
            self.assertEqual(self.balanced(db), {7: "manual"})

    def test_approval_expires_before_worker_commits(self):
        with connect(self.path) as db:
            self.ready(db, ttl=2)
            job = take(db)
            self.assertEqual(job, {"job": 7, "gen": 1, "until": 2})
            advance(db, 2)
            with self.assertRaises(Stop):
                finish(db, 7, job["gen"])
            self.assertIsNone(take(db))
            self.balanced(db)

    def test_clock_cannot_be_rewound(self):
        with connect(self.path) as db:
            self.leased(db)
            advance(db, 3)
            for interval in (-1, True, "2", 1.5):
                with self.subTest(interval=interval), self.assertRaises(Stop):
                    advance(db, interval)
            with self.assertRaises(Stop):
                finish(db, 7, 1)
            self.assertEqual(take(db), {"job": 7, "gen": 2, "until": 6})

    def test_lease_handoff_blocks_old_worker(self):
        with connect(self.path) as db:
            self.leased(db)
            advance(db, 2)
            self.assertIsNone(take(db))
            advance(db, 1)
            with self.assertRaises(Stop):
                finish(db, 7, 1)
            self.assertEqual(take(db), {"job": 7, "gen": 2, "until": 6})
            advance(db, 1)
            with self.assertRaises(Stop):
                finish(db, 7, 1)
            self.balanced(db)
            self.assertEqual(finish(db, 7, 2), FIRST)
            self.assertEqual(finish(db, 7, 2), REPLAY)
            with self.assertRaises(Stop):
                finish(db, 7, 1)
            self.assertEqual(self.balanced(db, 1, east=1), {7: "done"})

    def test_after_two_expired_leases_escalate_and_skip(self):
        with connect(self.path) as db:
            self.leased(db)
            advance(db, 3)
            self.assertEqual(take(db)["gen"], 2)
            advance(db, 3)
            self.ready(db, (8, "乙", "西馆", 20, 1))
            self.assertEqual(take(db)["job"], 8)
            self.assertIsNone(take(db))
            for gen in (1, 2, 3):
                with self.subTest(gen=gen), self.assertRaises(Stop):
                    finish(db, 7, gen)
            self.assertEqual(self.balanced(db)[7], "manual")

    def test_bad_generation_rejected_before_and_after_commit(self):
        with connect(self.path) as db:
            self.leased(db)
            for completed in (False, True):
                if completed:
                    finish(db, 7, 1)
                for gen in (True, 1.0, "1", 0, -1, 2):
                    with self.subTest(gen=gen, done=completed), self.assertRaises(Stop):
                        finish(db, 7, gen)
            self.assertEqual(self.balanced(db, 1, east=1), {7: "done"})

    def test_not_enough_stock_no_partial_debit(self):
        with connect(self.path) as db:
            self.ready(db, (7, "甲", "东馆", 21, 2))
            take(db)
            self.assertEqual(finish(db, 7, 1), {"manual": 7})
            self.assertIsNone(take(db))
            self.assertEqual(self.balanced(db), {7: "manual"})

    def test_repeated_finish_after_restart_keeps_one_receipt(self):
        with connect(self.path) as db:
            self.leased(db)
            self.assertEqual(finish(db, 7, 1), FIRST)
        with connect(self.path) as db:
            advance(db, 12)
            self.assertEqual(finish(db, 7, 1), REPLAY)
            with self.assertRaises(Stop):
                request(db, 7, "甲", "东馆", 20, 2)
            self.assertEqual(self.balanced(db, 1, east=1), {7: "done"})

    def test_preference_needs_explicit_consent(self):
        with connect(self.path) as db:
            with self.assertRaises(Stop):
                remember(db, "甲", "东馆", 10)
            for consent in (False, 1, "yes", None):
                with self.subTest(consent=consent), self.assertRaises(Stop):
                    remember(db, "甲", "东馆", 10, consent=consent)
            self.assertIsNone(preference(db, "甲"))
            self.assertEqual(self.balanced(db), {})

    def test_invalid_memory_does_not_replace_existing_preference(self):
        with connect(self.path) as db:
            remember(db, "甲", "东馆", 10, consent=True)
            for args in [("甲", "北馆", 5), ("甲", "西馆", 0), ("甲", "西馆", True),
                         ("甲", "西馆", 1.5), ("丁", "西馆", 5)]:
                with self.subTest(args=args), self.assertRaises(Stop):
                    remember(db, *args, consent=True)
            self.assertEqual(preference(db, "甲"), "东馆")
            self.assertEqual(forget(db, "甲"), 1)
            self.assertEqual(forget(db, "甲"), 0)
            self.assertIsNone(preference(db, "甲"))

    def test_preference_scope_persistence_update_expiry(self):
        with connect(self.path) as db:
            remember(db, "甲", "东馆", 10, consent=True)
            remember(db, "乙", "西馆", 10, consent=True)
            self.assertEqual(preference(db, "甲"), "东馆")
            self.assertIsNone(preference(db, "丙"))
            advance(db, 3)
            remember(db, "甲", "西馆", 2, consent=True)
        with connect(self.path) as db:
            advance(db, 1)
            self.assertEqual(preference(db, "甲"), "西馆")
            advance(db, 1)
            self.assertIsNone(preference(db, "甲"))
            self.assertEqual(preference(db, "乙"), "西馆")
            advance(db, 5)
            self.assertIsNone(preference(db, "乙"))
            self.assertEqual(self.balanced(db), {})

    def test_forgetting_keeps_other_users_and_separate_approval(self):
        with connect(self.path) as db:
            remember(db, "甲", "东馆", 10, consent=True)
            remember(db, "乙", "东馆", 10, consent=True)
            request(db, *FORM)
            self.assertIsNone(take(db))
            approve(db, *FORM, 10)
            forget(db, "甲")
        with connect(self.path) as db:
            self.assertIsNone(preference(db, "甲"))
            self.assertEqual(preference(db, "乙"), "东馆")
            self.assertEqual(take(db), TICKET)
            self.assertEqual(finish(db, 7, 1), FIRST)
            self.assertEqual(self.balanced(db, 1, east=1), {7: "done"})

    def test_rollback_after_exception_reuses_same_lease(self):
        class PowerCut(Exception):
            pass

        def interrupt():
            raise PowerCut()

        with connect(self.path) as db:
            self.leased(db)
            with self.assertRaises(PowerCut):
                finish(db, 7, 1, after_debit=interrupt)
            self.balanced(db)
            self.assertEqual(finish(db, 7, 1), FIRST)
            self.balanced(db, 1, east=1)

    def test_process_exit_after_debit_before_commit_rolls_back(self):
        with connect(self.path) as db:
            self.leased(db)
        self.crash("debit", 73)
        with connect(self.path) as db:
            self.balanced(db)
            self.assertEqual(finish(db, 7, 1), FIRST)
            self.assertEqual(self.balanced(db, 1, east=1), {7: "done"})

    def test_process_exit_after_commit_before_reply_replays(self):
        with connect(self.path) as db:
            self.leased(db)
        self.crash("commit", 74)
        with connect(self.path) as db:
            self.assertEqual(self.balanced(db, 1, east=1), {7: "done"})
            self.assertEqual(finish(db, 7, 1), REPLAY)
            self.balanced(db, 1, east=1)

    def test_three_workers_compete_for_two_seats(self):
        with connect(self.path) as db:
            for job, team in enumerate("甲乙丙", 1):
                self.ready(db, (job, team, "东馆", 20, 1))
            leases = [take(db) for _ in range(3)]
        self.assertEqual({r["job"] for r in leases}, {1, 2, 3})
        replies = self.race([lambda db, i=i: finish(db, i, 1) for i in (1, 2, 3)])
        done = {r["receipt"] for r in replies if "receipt" in r}
        self.assertEqual(len(done), 2)
        for i, reply in enumerate(replies, 1):
            self.assertEqual(reply, {"receipt": i, "replayed": False} if i in done else {"manual": i})
        with connect(self.path) as db:
            self.assertEqual(self.balanced(db, 2, east=0),
                             {i: "done" if i in done else "manual" for i in (1, 2, 3)})

    def test_two_double_orders_compete_without_partial_sale(self):
        with connect(self.path) as db:
            for job, team in [(7, "甲"), (8, "乙")]:
                self.ready(db, (job, team, "东馆", 20, 2))
                self.assertEqual(take(db)["job"], job)
        replies = self.race([lambda db, i=i: finish(db, i, 1) for i in (7, 8)])
        self.assertEqual(sum("receipt" in r for r in replies), 1)
        self.assertEqual(sum("manual" in r for r in replies), 1)
        with connect(self.path) as db:
            states = self.balanced(db, 1, east=0)
            self.assertCountEqual(states.values(), ["done", "manual"])

    def test_same_job_parallel_workers_pay_once(self):
        with connect(self.path) as db:
            self.leased(db)
        replies = self.race([lambda db: finish(db, 7, 1)] * 4)
        self.assertCountEqual(replies, [FIRST, REPLAY, REPLAY, REPLAY])
        with connect(self.path) as db:
            self.assertEqual(self.balanced(db, 1, east=1), {7: "done"})

    def test_parallel_claim_and_handoff_each_have_one_winner(self):
        with connect(self.path) as db:
            self.ready(db)
        self.assertCountEqual(self.race([take] * 4), [TICKET, None, None, None])
        with connect(self.path) as db:
            advance(db, 3)
        self.assertCountEqual(self.race([take] * 4),
                              [{"job": 7, "gen": 2, "until": 6}, None, None, None])
        with connect(self.path) as db:
            self.assertEqual(finish(db, 7, 2), FIRST)
            self.balanced(db, 1, east=1)

    def test_parallel_approvals_issue_one_permit(self):
        def attempt(db):
            try:
                return approve(db, *FORM, 10)
            except Stop:
                return "refused"

        with connect(self.path) as db:
            request(db, *FORM)
        self.assertCountEqual(self.race([attempt] * 3), ["ready", "refused", "refused"])
        with connect(self.path) as db:
            self.assertEqual(self.balanced(db), {7: "ready"})
            self.assertEqual(take(db), TICKET)
            self.assertIsNone(take(db))
            self.assertEqual(finish(db, 7, 1), FIRST)
            self.balanced(db, 1, east=1)

    def test_parallel_retries_deduplicate_before_approval(self):
        replies = self.race([lambda db: request(db, *FORM)] * 4)
        self.assertEqual(replies, ["waiting"] * 4)
        with connect(self.path) as db:
            self.assertEqual(self.balanced(db), {7: "waiting"})
            self.assertEqual(db.execute("SELECT COUNT(*) FROM events WHERE kind='request'").fetchone(), (1,))

    def test_altered_permit_stops_debit_inside_transaction(self):
        with connect(self.path) as db:
            self.leased(db)
            db.execute("UPDATE permits SET qty=2 WHERE job=7")
            with self.assertRaises(Stop):
                finish(db, 7, 1)
            view = check(db)
            self.assertTrue(view["issues"])
            self.assertEqual(view["receipts"], 0)
            self.assertIn(("东馆", 20, 2), view["stock"])

    def test_check_finds_missing_and_changed_slots(self):
        changes = [
            "DELETE FROM stock WHERE hall='西馆' AND hour=20",
            "UPDATE stock SET initial=0,free=0 WHERE hall='西馆' AND hour=20",
            "INSERT INTO stock(hall,hour,initial,free) VALUES ('西馆',21,1,1)",
        ]
        for i, change in enumerate(changes):
            with self.subTest(change=change), connect(self.path.with_name(f"stock{i}.db"), init=True) as db:
                db.execute(change)
                self.assertTrue(check(db)["issues"])

    def test_check_rejects_damaged_evidence_even_if_aggregate_stock_balances(self):
        changes = [
            "DELETE FROM events WHERE kind='debit'",
            "INSERT INTO events(t,job,gen,kind) VALUES (0,7,1,'debit')",
            "UPDATE events SET gen=2 WHERE kind='debit'",
            "UPDATE receipt SET team='乙' WHERE job=7",
            "UPDATE receipt SET gen=2 WHERE job=7",
            "UPDATE permits SET consumed=0 WHERE job=7",
            "UPDATE jobs SET state='leased' WHERE id=7",
            "UPDATE stock SET free=CASE hall WHEN '东馆' THEN 2 ELSE 0 END WHERE hour=20",
        ]
        for i, change in enumerate(changes):
            with self.subTest(change=change), connect(self.path.with_name(f"fault{i}.db"), init=True) as db:
                self.leased(db)
                self.assertEqual(finish(db, 7, 1), FIRST)
                self.balanced(db, 1, east=1)
                db.execute(change)
                view = check(db)
                self.assertEqual(sum(free for _, _, free in view["stock"]), 3)
                self.assertEqual(view["receipts"], 1)
                self.assertTrue(view["issues"])

    def test_missing_receipt_blocks_replay_and_keeps_debit_unchanged(self):
        with connect(self.path) as db:
            self.leased(db)
            finish(db, 7, 1)
            db.execute("DELETE FROM receipt WHERE job=7")
            before = check(db)
            self.assertTrue(before["issues"])
            with self.assertRaises(Stop):
                finish(db, 7, 1)
            self.assertEqual(before, check(db))

    def test_orphan_event_without_job_is_reported(self):
        with connect(self.path) as db:
            db.execute("INSERT INTO events(t,job,gen,kind) VALUES(0,98,1,'lease')")
            self.assertTrue(check(db)["issues"])

    def test_check_detects_stock_mismatch_without_repairing(self):
        with connect(self.path) as db:
            db.execute("UPDATE stock SET free=1 WHERE hall='东馆' AND hour=20")
            db.commit()
            db.execute("PRAGMA query_only=ON")
            view = check(db)
            self.assertTrue(view["issues"])
            self.assertIn(("东馆", 20, 1), view["stock"])
            self.assertEqual(view, check(db))


if __name__ == "__main__":
    unittest.main()
