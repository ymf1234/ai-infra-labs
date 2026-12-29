"""Run with python3 -B -m unittest -v test_lab."""
from datetime import datetime
from itertools import permutations
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest
import judge
import lab


class Contract(unittest.TestCase):
    def test_samples(self):
        ids = [case['case'] for case in judge.CASES]
        self.assertEqual(len(ids), 10)
        self.assertEqual(len(set(ids)), len(ids))
        for case in judge.CASES:
            with self.subTest(case=case['case']):
                names = [row[0] for row in case['rows']]
                self.assertEqual(len(names), len(set(names)))
                self.assertCountEqual(names, case['want'])
                dates = []
                for _, day, clock in case['rows']:
                    text = day + ' ' + clock
                    parsed = datetime.strptime(text, '%Y-%m-%d %H:%M')
                    self.assertEqual(parsed.strftime('%Y-%m-%d %H:%M'), text)
                    dates.append(parsed)
                expected = [names[i] for i in sorted(range(len(names)), key=dates.__getitem__)]
                self.assertEqual(expected, case['want'])

    def test_mutation_even_if_order_looks_right(self):
        case = next(c for c in judge.CASES if c['case'] == 'one')

        def broken(rows):
            rows[0][2] = '13:00'
            return list(rows)

        self.assertEqual(judge.check_one(broken, case)['errors'], ['rows', 'mutation'])
        self.assertEqual(case['rows'][0][2], '08:40')

    def test_empty_alias(self):
        case = next(c for c in judge.CASES if c['case'] == 'empty')
        self.assertEqual(judge.check_one(lambda r: r, case)['errors'], ['alias'])

    def test_unknown_suite(self):
        with self.assertRaisesRegex(ValueError, 'unknown suite'):
            judge.evaluate(lab.HERE / 'schedule.py', 'nosuchcase')

    def test_row_budget(self):
        self.assertIsNone(lab.guard([1] * 16))
        with self.assertRaises(ValueError):
            lab.guard([1] * 17)

    def test_baseline_cannot_fake_a_pass(self):
        tests = judge.evaluate(lab.HERE / 'schedule.py')
        self.assertEqual(lab.summary(tests), {'old':[4,4], 'new':[0,2], 'hold':[0,4]})


class Engineering(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = lab.replay()

    def test_original_night(self):
        self.assertEqual(self.result['965']['exits'], [1,1,1])
        self.assertEqual(self.result['969']['stdout'][0]['got'], ['B','R'])
        self.assertEqual(self.result['969']['stderr'], '')

    def test_clean_and_dirty(self):
        self.assertEqual(self.result['966']['after_patches']['start'], [])
        self.assertEqual(self.result['970'], dict(dirty=[' M schedule.py'], fresh=[],
                         same_head=True, fresh_matches=True, rerun=1))

    def test_failure_controls(self):
        self.assertTrue(self.result['968']['probe_timed_out'])
        self.assertTrue(self.result['968']['rejected_17'])
        self.assertEqual([t['errors'] for t in self.result['973']],
                         [['mutation','alias'],['rows'],['rows']])

    def test_blind_spot(self):
        self.assertEqual(self.result['975']['failures']['A'], ['month','year','leap'])
        self.assertEqual(self.result['975']['failures']['B'], [])
        self.assertEqual(self.result['976']['A']['date_slices'], 18)
        self.assertEqual(self.result['976']['B']['date_slices'], 0)

    def test_order_effect(self):
        self.assertEqual(self.result['977']['shared'], [True,False]*2)
        self.assertEqual(self.result['977']['fresh'], [True]*4)

    def test_undo(self):
        self.assertEqual(len(set(self.result['979']['commits'])), 3)
        self.assertEqual(self.result['979']['passes'], [10,4,10])
        self.assertTrue(self.result['979']['trees_restored'])
        self.assertTrue(self.result['979']['clean_after_retry'])
        self.assertNotEqual(self.result['980']['second_apply_check_exit'], 0)

    def test_extra_permutations(self):
        rows = [('Z','2028-07-01','00:10'), ('A','2028-07-01','00:10'),
                ('C','2028-06-30','23:55'), ('B','2028-07-01','00:00')]
        with TemporaryDirectory(prefix='permutations-') as folder:
            start = lab.setup(Path(folder).resolve())
            check = lab.worktree(start, 'extras', lab.head(start))
            lab.apply(check, (lab.HERE / 'B.patch').read_text(encoding='utf8'))
            query = runpy.run_path(str(check / 'schedule.py'))['query']
            for perm in permutations(rows):
                with self.subTest(ids=[r[0] for r in perm]):
                    values = list(perm)
                    expected = [rows[2], rows[3]] + [r for r in perm if r[0] in ('Z','A')]
                    actual = query(values)
                    self.assertEqual(actual, expected)
                    self.assertIsNot(actual, values)
                    self.assertEqual(values, list(perm))
                    self.assertEqual(query(actual), actual)

    def test_scope_check(self):
        with TemporaryDirectory(prefix='scope-') as folder:
            start = lab.setup(Path(folder).resolve())
            (start / 'other.txt').write_text('untracked', encoding='utf8')
            with self.assertRaisesRegex(RuntimeError, 'fresh tree'):
                lab.apply(start, (lab.HERE / 'B.patch').read_text(encoding='utf8'))
            self.assertEqual(lab.digest(start / 'schedule.py'), lab.digest(lab.HERE / 'schedule.py'))


if __name__ == '__main__':
    unittest.main()
