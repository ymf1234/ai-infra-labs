"""团体票报价。课程使用自编规则，金额单位为整数元。"""
import argparse, json, re, statistics
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parent
# 编号、成人、学生、免票、分组
CASES=[('A1',1,0,0,'普通'),('A2',2,0,0,'普通'),('A3',0,2,0,'普通'),
       ('B1',9,0,0,'门槛'),('B2',10,0,0,'门槛'),('B3',11,0,0,'门槛'),
       ('C1',9,0,1,'免票'),('C2',8,1,2,'免票'),('C3',0,0,3,'免票'),
       ('D1',5,5,0,'混合'),('D2',7,4,2,'混合'),('D3',4,2,1,'混合')]
EXAMPLE=('例题',2,1,0,'示例')
instructions=('你是球馆计价员。成人每人30元，学生每人15元，免票者0元。付费人数只算成人和学生。付费人数不足10人为普通票S，无优惠。'
              '付费人数达到10人及以上为团体票G，每个付费人减3元。原价减去优惠得到应收。'
              '只用半角逗号分隔，依次输出票种S或G、付费人数、原价、优惠、应收。只输出一行，不写单位、不解释。')
def question(q):return f'成人{q[1]}人，学生{q[2]}人，免票{q[3]}人。'
def record(path,obj):Path(path).write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')

def price(adults, students, free):
    if not all(type(x) is int and x>=0 for x in (adults, students, free)):
        raise ValueError('人数应为非负整数')
    paid=adults+students
    face=30*adults+15*students
    discount=3*paid if paid>=10 else 0
    return ('G' if paid>=10 else 'S',paid,face,discount,face-discount)

def parse(answer):
    if not isinstance(answer,str) or not re.fullmatch(r'[SG](?:,(?:0|[1-9][0-9]{0,6})){4}',answer.strip()):
        return None
    kind,*values=answer.strip().split(',')
    return (kind,*map(int,values))

def verify(case, answer, finish='stop'):
    if finish!='stop':return '截断'
    parsed=parse(answer)
    if parsed is None:return '格式'
    kind,n,face,discount,due=parsed
    _,a,s,f,_=case
    if n!=a+s:return '付费人数'
    if kind!=('S' if n<10 else 'G'):return '票种'
    if face!=a*30+s*15:return '原价'
    if discount!=(n*3 if kind=='G' else 0):return '优惠'
    return '通过' if face-discount==due else '应收'

def charge(row):return row['input_n']+row['output_n']
def good(q,row):return verify(q,row['answer'],row['finish'])=='通过'
def vote(rows):
    # 无效格式或未正常结束的候选没有选票，成本仍然计入。按完整五字段相对多数，同票取先到的索引。
    values=[parse(r['answer']) if r['finish']=='stop' else None for r in rows]
    counts=Counter(v for v in values if v is not None)
    if not counts:return None
    return values.index(counts.most_common(1)[0][0])

def evaluate(q,rows,k):
    rows=rows[:k]
    i=vote(rows)
    passed=[j for j,r in enumerate(rows) if good(q,r)]
    prefix=rows[:passed[0]+1] if passed else rows
    return dict(case=q[0],group=q[4],k=k,first=good(q,rows[0]),vote_at=i,
                vote=(i is not None and good(q,rows[i])),any_ok=bool(passed),
                first_ok=passed[0] if passed else None,distinct=len(set(r['answer'] for r in rows)),
                cost=sum(map(charge,rows)),early_cost=sum(map(charge,prefix)),early_calls=len(prefix))

def aggregate(items):
    keys=['first','vote','any_ok','cost','early_cost','early_calls']
    return dict(questions=len(items),**{key:sum(r[key] for r in items) for key in keys})
def deadline(q,rows,ms):
    elapsed=0.0
    for i,r in enumerate(rows,1):
        elapsed+=r['ms']
        if elapsed>ms:break
        if good(q,r):return dict(state='通过',at=round(elapsed,3),calls=i)
    return dict(state='转人工',calls=i)
def replay(raw,split=None):
    grouped={q[0]:[r for r in raw['rows'] if r['q']==q[0]] for q in CASES}
    assert len(raw['rows'])==48 and all([r['seed'] for r in v]==[33,34,35,36] for v in grouped.values())
    assert len({q[1:4] for q in CASES})==len(CASES) and EXAMPLE[1:4] not in {q[1:4] for q in CASES}
    target={q[0]:price(*q[1:4]) for q in CASES}
    checks=[dict(id=q[0],seed=r['seed'],answer=r['answer'],reason=verify(q,r['answer'],r['finish']),
                 tokens=charge(r),ms=r['ms']) for q in CASES for r in grouped[q[0]]]
    for q in CASES:
        for r in grouped[q[0]]:
            assert good(q,r)==(parse(r['answer'])==target[q[0]] and r['finish']=='stop')
    by_k={k:[evaluate(q,grouped[q[0]],k) for q in CASES] for k in range(1,5)}
    four=by_k[4]; summ=aggregate(four)
    temps={**raw['temperatures'],'0.7':grouped['B1']}
    schedule={name:[aggregate([r for r in by_k[k] if r['group']==name]) for k in by_k] for name in ('普通','门槛','免票','混合')}
    faults=['S,9,270,0,270','G,9,270,0,270','S,10,270,0,270','S,9,300,0,270','S,9,270,3,267','S,9,270,0,300','270元']
    tests=[dict(raw=r,reason=verify(CASES[6],r)) for r in faults]
    assert [x['reason'] for x in tests]==['通过','票种','付费人数','原价','优惠','应收','格式']
    # 独立教学回放用于演示特定错误，在实际问题集外单独记账。
    teaching=[dict(answer=faults[i],finish='stop',ms=t) for i,t in [(1,250),(0,300),(0,350),(2,200)]]
    group_times=grouped['B1']
    data={}
    data[641]=dict(rules='成人30元，学生15元，免票者不计入门槛，付费达到10人时每位减3元',cases=CASES)
    data[642]=dict(columns=['票种','付费人数','原价','优惠','应收'],expected=target,example=price(*EXAMPLE[1:4]))
    data[643]=dict(first_errors=dict(Counter(r['reason'] for r in checks)),cases=checks)
    data[644]=dict(first=raw['rows'][0],total_tokens=summ['cost'],calls=48,scope='每次请求的提示词元与输出词元合计，不含预热')
    data[645]=dict(example=question(EXAMPLE),evaluation=[question(q) for q in CASES],duplicate_input=0,known_limit='只查本次明示范例，无法排除预训练泄漏')
    data[646]=dict(question=question(CASES[3]),answers=group_times,expected=target['B1'])
    data[647]={t:dict(distinct=len({r['answer'] for r in rows}),answers=[r['answer'] for r in rows],correct=sum(good(CASES[3],r) for r in rows)) for t,rows in temps.items()}
    data[648]=dict(identical=[r['case'] for r in four if r['distinct']==1],fixture='独立反例，四份都误把免票者计为付费人',example=['G,10,270,30,240']*4,verdict=verify(CASES[6],'G,10,270,30,240'))
    data[649]=dict(method='同一服务四个槽，四次串行与同时发出四个独立请求。未观测服务内部是否合批。',sequential_sum_ms=round(sum(r['ms'] for r in group_times),3),
                   concurrent_wall_ms=raw['batch_ms'],concurrent=raw['batch'],sequential=group_times)
    data[650]=dict(questions=four,at_least_one=summ['any_ok'],denominator=len(four))
    data[651]=dict(relative_majority=summ['vote'],first=summ['first'],ties='票数相同取原顺序最前的有效候选，整条记录投票',details=four)
    data[652]=dict(case='C1',expected=target['C1'],injected=tests[1])
    data[653]=dict(order=['正常结束','格式','付费人数','票种','原价','优惠','应收'],first=checks[:4])
    data[654]=dict(case='C1',injected_tests=tests,truncated=verify(CASES[6],faults[0],'length'))
    data[655]=dict(available=summ['any_ok'],chosen=summ['vote'],missed=[r['case'] for r in four if r['any_ok'] and not r['vote']])
    data[656]=dict(limit=4,full_calls=48,early_calls=summ['early_calls'],full_tokens=summ['cost'],early_tokens=summ['early_cost'],example=deadline(CASES[6],teaching,600))
    data[657]=dict(source='假设的独立校准集，非十二道模型实测',remaining_calls=1,options=[{'group':'门槛','extra_correct':3,'trials':10},{'group':'免票','extra_correct':5,'trials':10}],chosen='免票')
    data[658]=dict(scope='串行回放，仅按请求耗时累加，未计校验和排队，不是在线取消实验',deadlines_ms={str(t):{q[0]:deadline(q,grouped[q[0]],t) for q in CASES} for t in (1000,3000,6000)},fixture={str(t):deadline(CASES[6],teaching,t) for t in (500,550,600)})
    data[659]=dict(order=[1,2,3,4],groups=schedule,overall=[aggregate(v) for v in by_k.values()])
    data[660]=dict(first=aggregate(by_k[1]),four=summ,correct_by_rules=len(target),rule_model_calls=0,policy='规则完整且输入已结构化时，直接计价。模型候选必须校验，缺少依据时转人工。')
    if split is not None:
        split_groups={q[0]:[r for r in split if r['q']==q[0]] for q in CASES}
        assert all([r['seed'] for r in rows]==[33,34,35,36] for rows in split_groups.values())
        variants={str(k):[evaluate(q,split_groups[q[0]],k) for q in CASES] for k in range(1,5)}
        summary={k:aggregate(v) for k,v in variants.items()}
        data[648]['split_all_s']=sum(r['kind_raw'].strip()=='S' for r in split)
        data[650]['split']=variants['4']
        data[651]['split_votes']=summary['4']['vote']
        data[655]['injected']={'case':'C1','answers':[faults[1],faults[1],faults[0],faults[1]],'available':1,'vote_correct':0}
        data[656]['split']=summary['4']
        data[659]['split_overall']=summary
        data[660]['split']=summary['4']
        data[660]['always_S']=sum(t[0]=='S' for t in target.values())
        data[660]['scope']='第二次实验仅让模型给出 S 或 G，后续算术由独立程序完成。两套提示不同。'
    return data
def main():
    p=argparse.ArgumentParser();a=p.add_subparsers(dest='action',required=True)
    show=a.add_parser('show');show.add_argument('n',type=int,choices=range(641,661))
    calc=a.add_parser('price');calc.add_argument('counts',type=int,nargs=3)
    rep=a.add_parser('replay');rep.add_argument('--raw',type=Path,default=ROOT/'raw.json');rep.add_argument('--out',type=Path);rep.add_argument('--split',type=Path,default=ROOT/'split.json')
    args=p.parse_args()
    if args.action=='price':answer=price(*args.counts)
    elif args.action=='show':answer=json.loads((ROOT/'results.json').read_text())[str(args.n)]
    else:
        data=replay(json.loads(args.raw.read_text()),json.loads(args.split.read_text()))
        if args.out:
            if args.out.exists():p.error('请给本次复测选择新文件名')
            record(args.out,data)
        answer=data[660]
    print(json.dumps(answer,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
