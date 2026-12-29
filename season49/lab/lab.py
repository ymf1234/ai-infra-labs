"""Replay the season 49 schedule repair in a disposable local repository."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
SUITES = ('old', 'new', 'hold')
COMMAND = ['-BI', '../judge.py']
DEADLINE = 5
MAX_ROWS = 16


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def local_env(tmp):
    # No inherited Git repository, global configuration, identity or hooks.
    env = dict(PATH=os.environ['PATH'], HOME=str(tmp), LC_ALL='C',
               GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=str(tmp / 'empty'),
               GIT_CEILING_DIRECTORIES=str(tmp), GIT_TERMINAL_PROMPT='0')
    for actor in ('AUTHOR', 'COMMITTER'):
        env[f'GIT_{actor}_NAME'] = 'Lab'
        env[f'GIT_{actor}_EMAIL'] = 'lab@example.invalid'
        env[f'GIT_{actor}_DATE'] = '2000-01-01T00:00:00+0000'
    return env


def git(folder, *args, data=None, fails=False):
    proc = subprocess.run(['git', *args], cwd=folder, env=local_env(folder.parent),
                          input=data, capture_output=True, text=True, timeout=15)
    require((proc.returncode != 0) == fails, f'git {args[0]} unexpected exit {proc.returncode}')
    return proc.returncode if fails else proc.stdout


def setup(root):
    for name in ('cases.json', 'judge.py'):
        shutil.copyfile(HERE / name, root / name)
    start = root / 'start'
    start.mkdir()
    git(start, 'init', '--template=', '--initial-branch=main', '--object-format=sha1')
    shutil.copyfile(HERE / 'schedule.py', start / 'schedule.py')
    git(start, 'add', 'schedule.py')
    git(start, 'commit', '-qm', 'baseline')
    return start


def head(folder, obj='HEAD'):
    return git(folder, 'rev-parse', obj).strip()


def worktree(start, name, base):
    git(start, 'worktree', 'add', '-b', name, '../' + name, base)
    folder = start.parent / name
    require(head(folder) == base and not dirty(folder), 'unexpected starting point')
    return folder


def dirty(folder):
    return git(folder, 'status', '--porcelain', '--untracked-files=all').splitlines()


def guard(rows):
    if len(rows) > MAX_ROWS:
        raise ValueError('row limit')


def judge(folder, suite):
    cases = read(folder.parent / 'cases.json')
    selected = [c for c in cases if suite in ('all', c['case'], c['group'])]
    for c in selected:
        guard(c['rows'])
    require(selected, 'empty suite')
    p = subprocess.run([sys.executable, *COMMAND, suite], cwd=folder,
                       env=local_env(folder.parent), capture_output=True,
                       text=True, timeout=DEADLINE)
    require(p.returncode in (0, 1) and not p.stderr, 'judge failed to run')
    tests = json.loads(p.stdout)
    require([t['case'] for t in tests] == [c['case'] for c in selected], 'missing case')
    require(p.returncode == int(any(t['errors'] for t in tests)), 'status mismatch')
    return dict(argv=['python3', *COMMAND, suite], cwd=folder.name, exit=p.returncode,
                stdout=tests, stderr=p.stderr)


def limits(folder):
    try:
        guard([None] * (MAX_ROWS + 1))
    except ValueError:
        rejected = True
    else:
        rejected = False
    try:
        subprocess.run([sys.executable, '-BI', '-c', 'import time; time.sleep(2)'],
                       cwd=folder, env=local_env(folder.parent), timeout=0.2, check=True)
    except subprocess.TimeoutExpired:
        timeout = True
    else:
        timeout = False
    require(rejected and timeout, 'negative controls failed')
    return dict(regular_timeout_seconds=DEADLINE, max_rows_per_case=MAX_ROWS,
                concurrent_judges=1, rejected_17=rejected, sleep_seconds=2,
                probe_timeout_seconds=0.2, probe_timed_out=timeout)


def summary(tests):
    return {group: [sum(not t['errors'] for t in tests if t['group'] == group),
                    sum(t['group'] == group for t in tests)] for group in SUITES}


def summary_count(tests):
    return sum(not t['errors'] for t in tests)


def apply(folder, patch):
    require(not dirty(folder), 'use a fresh tree')
    git(folder, 'apply', '--check', '-', data=patch)
    git(folder, 'apply', '-', data=patch)
    git(folder, 'diff', '--check')
    require(dirty(folder) == [' M schedule.py'], 'file outside task')
    require(git(folder, 'diff', '--no-color') == patch, 'unexpected diff')
    return git(folder, 'diff', '--numstat').strip().split('\t')


def flaky(query, isolate):
    # Controlled interference. Another fixture appends a row before the test.
    outcomes = []
    for touched in (False, True, False, True):
        data = [('Q', '2028-06-08', '08:40')]
        if touched:
            data.append(('P', '2028-06-08', '10:00'))
        fixture = [('Q', '2028-06-08', '08:40')] if isolate else data
        outcomes.append(len(query(fixture)) == 1)
    return outcomes


def cost(folder, tests):
    class Day(str):
        slices = 0

        def __getitem__(self, key):
            if isinstance(key, slice):
                Day.slices += 1
            return super().__getitem__(key)

    query = runpy.run_path(str(folder / 'schedule.py'))['query']
    rows = 0
    for case in read(folder.parent / 'cases.json'):
        sample = [(i, Day(day), t) for i, day, t in case['rows']]
        rows += len(sample)
        query(sample)
    return {'pass': summary_count(tests), 'total': len(tests),
            'rows': rows, 'date_slices': Day.slices}


def mutants(root):
    check = runpy.run_path(str(root / 'judge.py'))['check_one']
    cases = {c['case']: c for c in read(root / 'cases.json')}

    def inplace(rows):
        rows.sort(key=lambda r: (r[1], r[2]))
        return rows

    def by_id(rows):
        return sorted(rows, key=lambda r: (r[1], r[2], r[0]))

    def rewrite(rows):
        return [[name, day, '00:00'] for name, day, clock in rows]

    return [check(inplace, cases['day']), check(by_id, cases['tie']),
            check(rewrite, cases['one'])]


def run(root):
    start = setup(root)
    base = head(start)
    versions = {'python': platform.python_version(), 'git': git(start, '--version').strip(),
                'system': platform.system(), 'base': base, 'third_party_python': [],
                'sha256': {f: digest(HERE / f) for f in ['schedule.py', 'judge.py', 'cases.json']}}
    cases = read(root / 'cases.json')
    night = next(c for c in cases if c['case'] == 'night')
    runs = [judge(start, 'night') for _ in range(3)]
    require(runs[0] == runs[1] == runs[2] and runs[0]['exit'] == 1, 'unstable baseline')
    data = {'base': judge(start, 'all')['stdout']}
    # Recreate a half-written file in a disposable tree and leave it alone.
    interrupted = worktree(start, 'interrupted', base)
    (interrupted / 'schedule.py').write_text('def query(\n', encoding='utf8')
    a = worktree(start, 'try-a', base)
    b = worktree(start, 'try-b', base)
    folder_states = {w.name: dirty(w) for w in (start, interrupted, a, b)}
    restored = judge(a, 'night')
    require(restored['stdout'] == runs[0]['stdout'], 'recovery mismatch')
    recovery = dict(dirty=dirty(interrupted), fresh=dirty(a), same_head=head(a) == head(interrupted),
                    fresh_matches=digest(a / 'schedule.py') == digest(start / 'schedule.py'),
                    rerun=restored['exit'])
    limits_result = limits(a)
    changes, costs, patches = {}, {}, {}
    for name, folder in [('A', a), ('B', b)]:
        path = HERE / (name + '.patch')
        patch = path.read_text(encoding='utf8')
        patches[name] = patch
        change = apply(folder, patch)
        require(change == ['1', '1', 'schedule.py'], 'unexpected edit size')
        changes[name] = dict(added=int(change[0]), removed=int(change[1]),
                             file=change[2], sha256=digest(path))
        data[name] = judge(folder, 'all')['stdout']
        costs[name] = cost(folder, data[name])
    require(not dirty(start) and judge(start, 'night') == runs[0], 'baseline changed')
    matrix = {k: summary(v) for k, v in data.items()}
    require([summary_count(t) for t in data.values()] == [4, 7, 10], 'unexpected totals')
    verify = worktree(start, 'review', base)
    apply(verify, patches['B'])
    twice = git(verify, 'apply', '--check', '-', data=patches['B'], fails=True)
    git(verify, 'add', 'schedule.py')
    git(verify, 'commit', '-qm', 'compare full day and clock')
    fixed = head(verify)
    series = [judge(verify, 'all')['stdout']]
    tree = head(verify, 'HEAD^{tree}')
    git(verify, 'revert', '--no-edit', fixed)
    reverted = head(verify)
    series.append(judge(verify, 'all')['stdout'])
    require(head(verify, 'HEAD^{tree}') == head(start, 'HEAD^{tree}'), 'undo differs')
    git(verify, 'cherry-pick', fixed)
    series.append(judge(verify, 'all')['stdout'])
    require(series == [data['B'], data['base'], data['B']], 'retry differs')
    require(head(verify, 'HEAD^{tree}') == tree and not dirty(verify), 'final tree differs')
    query = runpy.run_path(str(verify / 'schedule.py'))['query']
    flow = {'touched': [False, True, False, True], 'shared': flaky(query, False),
            'fresh': flaky(query, True)}
    return {
        '961': dict(ticket='N1', query='query(rows)', input=night, observed=runs[0]['stdout'][0]['got']),
        '962': dict(order=['YYYY-MM-DD', 'HH:MM'], zone='single local calendar',
                    preserve_ties=True, preserve_rows=True, new_list=True,
                    groups=dict(Counter(c['group'] for c in cases))),
        '963': versions,
        '964': [t for t in data['base'] if t['case'] in ('day', 'night', 'reverse')],
        '965': dict(case='night', exits=[t['exit'] for t in runs], identical=runs.count(runs[0])),
        '966': dict(base=base, tracked=git(start, 'ls-files').splitlines(),
                    before_patches=folder_states, after_patches={w.name: dirty(w) for w in (start, a, b)}),
        '967': dict(task='N1', allowed=['schedule.py'], known=['night', 'reverse'],
                    external=['judge.py', 'cases.json'], context=(start / 'schedule.py').read_text().splitlines()),
        '968': limits_result,
        '969': dict(base=base, **runs[0]),
        '970': recovery,
        '971': {name: [line for line in patch.splitlines() if line.startswith('+ ')]
                for name, patch in patches.items()},
        '972': changes,
        '973': mutants(root),
        '974': {name: [t for t in tests if t['group'] == 'hold'] for name, tests in data.items()},
        '975': dict(passed_over_total=matrix, failures={name: [t['case'] for t in rows if t['errors']]
                                                      for name, rows in data.items()}),
        '976': costs,
        '977': flow,
        '978': dict(ticket='N1', base=base, patch='B.patch', sha256=changes['B']['sha256'],
                    check='python3 lab.py check', evidence=['964','972','974','975','979'],
                    decision='human review'),
        '979': dict(commits=[fixed, reverted, head(verify)], passes=[summary_count(x) for x in series],
                    trees_restored=True, clean_after_retry=not dirty(verify)),
        '980': dict(reapplied_in='review', second_apply_check_exit=twice, matrix=summary(series[-1]),
                    review_tree=tree, all_rows=series[-1], remote_actions=0)
    }


def replay():
    with TemporaryDirectory(prefix='night-') as tmp:
        return run(Path(tmp).resolve())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('show', 'check', 'run'))
    parser.add_argument('lesson', nargs='?', choices=list(map(str, range(961, 981))))
    args = parser.parse_args()
    reference = read(HERE / 'results.json')
    if args.action == 'show':
        if not args.lesson:
            parser.error('show needs a lesson number')
        result = reference[args.lesson]
    else:
        actual = replay()
        if args.action == 'check':
            # Version strings describe the host. Content and behavior must agree.
            ref = reference['963']
            for key in ('python', 'git', 'system'):
                print(key, actual['963'][key])
                ref[key] = actual['963'][key]
            mismatches = [n for n in reference if actual.get(n) != reference[n]]
            require(set(reference) == set(actual) and not mismatches, f'changed records: {mismatches}')
            print('20 records match. Baseline 4/10, A 7/10, B 10/10, undo 4/10, retry 10/10.')
            return
        result = actual if not args.lesson else actual[args.lesson]
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
