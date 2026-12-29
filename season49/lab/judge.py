"""An external judge. Never ask the candidate to compute the answer key."""
import json
import runpy
import sys
from copy import deepcopy
from pathlib import Path

HERE = Path(__file__).resolve().parent
CASES = json.loads((HERE / 'cases.json').read_text(encoding='utf8'))


def check_one(query, case):
    source = deepcopy(case['rows'])
    expected = {row[0]: row for row in case['rows']}
    want = [expected[name] for name in case['want']]
    output = query(source)
    reasons = []
    if output != want:
        reasons.append('rows')
    if source != case['rows']:
        reasons.append('mutation')
    if output is source:
        reasons.append('alias')
    return {'case': case['case'], 'group': case['group'],
            'got': [row[0] for row in output], 'want': case['want'],
            'errors': reasons}


def evaluate(path, name='all'):
    query = runpy.run_path(str(path))['query']
    selected = [c for c in CASES if name in ('all', c['case'], c['group'])]
    if not selected:
        raise ValueError('unknown suite')
    return [check_one(query, case) for case in selected]


if __name__ == '__main__':
    tests = evaluate(Path('schedule.py'), sys.argv[1])
    print(json.dumps(tests, separators=(',', ':')))
    sys.exit(1 if any(row['errors'] for row in tests) else 0)
