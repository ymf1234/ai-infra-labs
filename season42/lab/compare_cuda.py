"""Check two FP32 target runs before interpreting fixed-batch throughput."""
import json
from math import isclose, isfinite
from statistics import median
import sys

from lab import check, read, strong, WEIGHTS


def validate(r):
    n=r['world']
    check(n in (2,4,8), 'unsupported number of devices')
    check(r['checkpoint_sha256']==WEIGHTS and r['global_batch']==8 and r['valid_labels']==60,'data')
    check(r['fp32_checked'] and not r['config']['bf16'], 'FP32 verification required')
    check(len(r['gradient_update_error'])==2 and
          all(isfinite(e) and 0<=e<=2e-4 for e in r['gradient_update_error']), 'reference')
    rows=r['ranks']
    check([row['rank'] for row in rows]==list(range(n)), 'ranks')
    check(sum(row['local_valid'] for row in rows)==60, 'batch')
    for row in rows:
        check(len(row['seconds'])==20 and all(isfinite(t) and t>0 for t in row['seconds']), 'steps')
        peak,reserved=row['allocated_reserved']
        check(0<peak<=reserved,'memory')
    med=median(max(step) for step in zip(*(row['seconds'] for row in rows)))
    check(isclose(med,r['median_max_seconds']) and
          isclose(60/med,r['effective_labels_per_second']),'timing')
    return med,max(row['allocated_reserved'][0] for row in rows)


def compare(a,b):
    ta,ma=validate(a)
    tb,mb=validate(b)
    check(b['world']>a['world'],'device order')
    comparable=lambda x:{k:v for k,v in x['config'].items() if k not in ('out','trace')}
    check(comparable(a)==comparable(b), 'settings')
    check(all(a[k]==b[k] for k in ('torch','cuda','nccl')), 'versions')
    check(len({r['gpu'] for run in (a,b) for r in run['ranks']})==1,'GPU model')
    return dict(devices=[a['world'],b['world']], median_max_seconds=[ta,tb],
                max_allocated_bytes=[ma,mb], **strong(ta,tb,b['world']/a['world']))


if __name__=='__main__':
    if len(sys.argv)!=3:
        raise SystemExit('python compare_cuda.py SMALL.json LARGE.json')
    print(json.dumps(compare(*map(read,sys.argv[1:])),indent=2))
