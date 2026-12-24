import contextlib
import io
import json
import multiprocessing as mp
import unittest
from unittest.mock import patch

import relay


class Protocol(unittest.TestCase):
    def setUp(self):
        self.before = {p.pid for p in mp.active_children()}

    def tearDown(self):
        leaked = [p.name for p in mp.active_children() if p.pid not in self.before]
        self.assertEqual(leaked, [])

    def test_success(self):
        out=relay.run()
        self.assertTrue(out["accepted"])
        self.assertEqual(out["workers"],4)
        self.assertEqual(out["counts"],[(1,1),(2,5),(3,2),(4,4)])
        self.assertEqual(out["result"],(10,12))
        self.assertEqual(out["acks"],[(10,12)]*4)
        self.assertEqual(out["exit_codes"],[0]*4)

    def test_smallest_group(self):
        self.assertEqual(relay.run(["111","00"])["acks"],[(3,2)]*2)

    def test_maximum_group_and_size(self):
        out=relay.run(["1"*512,"0"*512]*4)
        self.assertEqual(out["result"],(2048,2048))
        self.assertEqual(len(out["acks"]),8)

    def test_no_clear_frames(self):
        self.assertEqual(relay.run(["0","00","000"])["result"],(0,6))

    def test_invalid_inputs(self):
        for value in [[],["10"],["10"]*9,["0","1"*513],["1","02"],["","1"],["1",1]]:
            with self.subTest(value=str(value)[:24]), self.assertRaises(ValueError):
                relay.run(value)

    def test_invalid_setup(self):
        for kw in [dict(fault="other"),dict(fault="swapped",target=0),
                   dict(fault="order",target=-1),dict(fault="missing",target=4),
                   dict(fault="extra",target=True),dict(timeout=0),dict(timeout=-1),
                   dict(timeout=61),dict(timeout=float("nan")),dict(timeout=float("inf"))]:
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                relay.run(**kw)

    def fault(self,mode,reason,phase,target=2):
        with self.assertRaises(relay.Rejected) as caught:
            relay.run(fault=mode,target=target)
        err=caught.exception
        self.assertEqual((err.reason,err.rank,err.phase),(reason,target,phase))

    def test_report_exception(self):
        self.fault("exception","exception",1)

    def test_unacknowledged(self):
        self.fault("missing","missing",2,0)

    def test_duplicate_instead_of_ack(self):
        self.fault("duplicate","duplicate",2)

    def test_inverted_order(self):
        self.fault("order","order",1,1)

    def test_wrong_rank(self):
        self.fault("rank","rank",1,3)

    def test_wrong_shape(self):
        self.fault("shape","shape",1)

    def test_wrong_column_order(self):
        self.fault("swapped","local-value",1,1)

    def test_corrupt_ack(self):
        self.fault("wrong-total","total-value",2)

    def test_failure_after_successful_ack(self):
        self.fault("exit","exit",3)

    def test_extra_after_ack(self):
        self.fault("extra","extra",3)

    def test_stall(self):
        # Make the acknowledgement deadline short, keeping startup independent.
        original=relay.collect
        def limited(conns,phase,expected,deadline):
            if phase==2:
                deadline=relay.time.monotonic()+0.5
            return original(conns,phase,expected,deadline)
        with patch.object(relay,"collect",limited), self.assertRaises(relay.Rejected) as ctx:
            relay.run(fault="stall")
        err=ctx.exception
        self.assertEqual((err.reason,err.rank,err.phase),("timeout",[2],2))

    def test_shape_strict(self):
        for record in [None,(),(0,1,"local",[1,1]),(0,1,"local",(True,1)),
                       (0,1,"local",(-1,1)),(0,1,"local",(1.0,1)),
                       (False,1,"local",(1,1)),(0,True,"local",(1,1))]:
            with self.subTest(record=record), self.assertRaises(relay.Rejected):
                relay.inspect(record,0,1,(1,1))

    def test_post_failure_new_group(self):
        self.fault("missing","missing",2)
        recovered=relay.run(["10","111"])
        self.assertEqual(recovered["result"],(4,1))

    def test_cli_rejects(self):
        with contextlib.redirect_stdout(io.StringIO()) as stream:
            code=relay.main(["--fault","order","--target","3"])
        self.assertEqual(code,1)
        self.assertEqual(json.loads(stream.getvalue()),dict(accepted=False,reason="order",rank=3,phase=1))


if __name__=="__main__":
    unittest.main()
