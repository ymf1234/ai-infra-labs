"""复算并约束随课两份记录。只使用 Python 标准库。"""
import json,math,statistics,subprocess,sys,unittest
from pathlib import Path

HERE=Path(__file__).resolve().parent
ALL=[json.loads((HERE/name).read_text(encoding='utf8')) for name in ('results.json','repeat.json')]

class Receipt(unittest.TestCase):
    def test_inventory(self):
        for d in ALL:
            self.assertEqual(list(map(int,d)),list(range(601,621)))
            for k in ('shape','weights','logits','seed','dtype','threads','grad','labels'):
                self.assertEqual(d['601'][k],ALL[0]['601'][k])
            self.assertEqual(d['601']['logits'],[16,4])
            self.assertEqual(len(d['601']['labels']),16)
            self.assertTrue(set(d['601']['labels'])<=set(range(4)))

    def test_samples(self):
        for d in ALL:
            for a in [d['602']['steady'],d['605']['before'],d['605']['after'],d['607']['compiled'],d['607']['eager']]:
                self.assertEqual(a['calls'],200)
                self.assertEqual(len(a['ns']),a['calls'])
                self.assertTrue(all(t>0 for t in a['ns']))
                self.assertEqual(a['median_us'],statistics.median(a['ns'])/1000)
                self.assertEqual(a['p95_us'],sorted(a['ns'])[189]/1000)

    def test_profile(self):
        for d in ALL:
            op={x['name']:x for x in d['603']['operators']}
            self.assertEqual(op['aten::clone']['calls'],d['603']['runs'])
            self.assertEqual(d['604']['copy_bytes_per_call'],16*32*4)
            times=d['604']['first_window']
            self.assertEqual(times[0]['name'],'input_clone')
            self.assertIn('aten::copy_',[row['name'] for row in times])
            for t in times:self.assertLessEqual(t['offset_us']+t['duration_us'],times[0]['duration_us']+.01)
            self.assertEqual(d['605']['clone_count'],[8,0])
            self.assertTrue(d['605']['output_equal'])

    def test_compile(self):
        for d in ALL:
            self.assertEqual(d['606']['backend'],'inductor')
            self.assertTrue(d['606']['close'])
            self.assertEqual(d['606']['labels_ok'],16)
            self.assertEqual(d['608']['graphs'],1)
            self.assertEqual(d['608']['generated_cpp_kernels'],1)
            self.assertEqual(len(d['608']['captured_ops']),5)
            self.assertIn('cpp_fused_add_mul_pow_relu_0',d['608']['fused_names'])

    def test_strides(self):
        for d in ALL:
            self.assertEqual(d['609']['strides'],[[32,1],[1,16]])
            self.assertTrue(d['609']['close'])
            self.assertEqual([r['batch'] for r in d['610']],[1,16,128,1024])
            for row in d['610']:
                self.assertTrue(row['close'])
                self.assertEqual(row['labels_ok'],row['batch'])

    def test_breaks(self):
        src=(HERE/'measure.py').read_text(encoding='utf8').splitlines()
        for d in ALL:
            self.assertEqual(d['611']['branch']['breaks'],1)
            self.assertEqual(d['611']['where']['breaks'],0)
            self.assertEqual(d['611']['equal'],[True]*3)
            line=d['612']['trace'][0]['locations'][0]['line']
            self.assertIn('if y.sum()>0:',src[line-1])
            self.assertEqual(d['612']['strict'],'UserError')
            line=d['613']['extract']['reasons'][0]['locations'][0]['line']
            self.assertIn('x.sum().item()',src[line-1])
            self.assertTrue(d['613']['equal'])
            self.assertEqual(d['613']['retain']['breaks'],0)

    def test_buckets(self):
        for d in ALL:
            raw=d['614'];a=d['615'];buckets=a['bucket']['shapes']
            self.assertEqual(raw['captures'],6)
            self.assertEqual(a['dynamic']['captures'],1)
            self.assertEqual(a['bucket']['captures'],2)
            self.assertTrue(all(a['unpadded_match']))
            self.assertTrue(all(i<=j for i,j in zip(raw['shapes'],buckets)))
            self.assertEqual(sum(raw['shapes']),a['rows'])
            self.assertEqual(sum(buckets),a['padded_rows'])

    def test_workers(self):
        for d in ALL:
            a,b=d['616']['workers'];r=d['617']
            self.assertEqual(a,r['first'])
            self.assertAlmostEqual(d['616']['sum_ms'],a['warmup_ms']+b['warmup_ms'],places=3)
            for m in (a,b,r['next']):
                self.assertTrue(m['close'])
                self.assertGreaterEqual(m['wall_ms'],m['warmup_ms'])
            self.assertAlmostEqual(r['difference_ms'],a['warmup_ms']-r['next']['warmup_ms'],places=3)
            self.assertEqual(r['next']['reused'],1)

    def test_routing(self):
        for d in ALL:
            a=d['618']
            self.assertEqual(sum(r['batch'] for r in a),312)
            self.assertEqual(sum(r['batch'] for r in a if r['path']=='inductor'),48)
            self.assertTrue(all(r['close'] and r['batch']==r['labels_ok'] for r in a))

    def test_gate(self):
        for d in ALL:
            a=d['607'];b=d['619'];budget=d['620']
            gain=a['eager']['median_us']-a['compiled']['median_us']
            self.assertAlmostEqual(a['saved_us'],gain,places=4)
            cost=(d['606']['wrap_ms']+d['606']['first_ms'])*1000-a['eager']['median_us']
            self.assertAlmostEqual(cost,a['first_extra_us'],places=3)
            calls=math.ceil(cost/gain) if gain>0 else None
            self.assertEqual(calls,a['amortize_after_first'])
            flags=dict(scores=b['close'],labels=b['labels_ok']==16,median=gain>0,
                       tail=b['compiled']['p95_us']<=b['eager']['p95_us'],
                       budget=calls is not None and calls<=budget['expected_after_first'])
            self.assertEqual(flags,budget['checks'])
            self.assertEqual('inductor' if all(flags.values()) else 'eager',budget['teaching_decision'])

    def test_show(self):
        for k,d in ALL[0].items():
            raw=subprocess.check_output([sys.executable,'-BI',str(HERE/'lab.py'),'show',k],timeout=12)
            self.assertEqual(json.loads(raw),d)
        output=subprocess.check_output([sys.executable,'-BI',str(HERE/'lab.py'),'show','620','--input',str(HERE/'repeat.json')])
        self.assertEqual(json.loads(output),ALL[1]['620'])
if __name__=='__main__':unittest.main()
