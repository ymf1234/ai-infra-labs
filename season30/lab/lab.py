"""第 30 季。一个离线、小规模、可复算的球馆公告检索器。"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import statistics
import time
import unicodedata
from collections import Counter
from contextlib import closing

ROOT = Path(__file__).resolve().parent
CONCEPTS = {
    "周末": ["周末", "周六", "周日"],
    "工作日": ["工作日", "平日"],
    "闭馆": ["闭馆", "关门", "打烊"],
    "开门": ["开门", "开馆"],
    "柜": ["柜"],
    "位置": ["位置", "哪里", "哪儿"],
    "失物": ["失物", "丢东西", "捡到"],
    "饮水": ["饮水", "接水"],
    "票价": ["票价", "多少钱"],
    "学生": ["学生"],
    "退票": ["退票"],
    "停车": ["停车"],
}
DOCS = json.loads((ROOT / "notices.json").read_text(encoding="utf8"))
QUESTIONS = json.loads((ROOT / "questions.json").read_text(encoding="utf8"))
BASE = {d["id"]: d for d in DOCS}
BRANCHES = ("东馆","西馆")
WORDS = sorted({w for v in CONCEPTS.values() for w in v} |
               {"储物柜", "饮水机", "失物招领", "作息表"}, key=lambda w: (-len(w),w))
CODE_RX = re.compile(r"([A-Z])\s*区?\s*([0-9]{1,3})(?:\s*号柜)?")
TOP = 5


def io_libs():
    import numpy as np
    import faiss
    faiss.omp_set_num_threads(1)
    return np, faiss


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False)+"\n", encoding="utf8")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cabinet(text):
    x = unicodedata.normalize("NFKC", text).strip().upper()
    m = CODE_RX.fullmatch(x)
    if m and 1 <= int(m[2]) <= 999:
        return f"{m[1]}{int(m[2]):03d}"
    return None


def concept(text):
    return [int(any(w in text for w in words)) for words in CONCEPTS.values()]


def unit(raw):
    length = math.sqrt(sum(x*x for x in raw))
    return [v/length for v in raw] if length else [0.]*len(raw)


def tokenize(text):
    # 首先识别最长词。两个来源使用同一规则。编号另外走独立字段。
    return list(dict.fromkeys(re.findall('(?:'+'|'.join(map(re.escape, WORDS))+')',text)))


def phrase(words):
    return ' OR '.join('"'+w.replace('"','""')+'"' for w in words)


def rrf(*lists, constant=60):
    totals = {}
    for group in lists:
        for rank, did in enumerate(dict.fromkeys(group), 1):
            totals[did] = totals.get(did,0.)+1/(constant+rank)
    return dict(sorted(totals.items(), key=lambda kv: (-kv[1],kv[0])))


def ranking(ranked, allow, k):
    shown = list(dict.fromkeys(ranked))[:k]
    n = len(set(shown) & set(allow))
    return dict(k=k, hit=int(n>0), recall=n/len(set(allow)) if allow else None,
                precision=n/len(shown) if shown else 0., returned=shown)


def build(folder, docs, prior=None):
    np, faiss = io_libs()
    folder.mkdir(exist_ok=False)
    mappings, vectors, cache, updated = {}, {}, {}, []
    if prior:
        cache = json.loads((prior/'cache.json').read_text(encoding='utf8'))
    if len(set(r["id"] for r in docs)) != len(docs):
        raise ValueError("公告编号重复")
    with closing(sqlite3.connect(folder/"index.db")) as db:
        db.execute("CREATE TABLE doc(did TEXT PRIMARY KEY,branch TEXT,body TEXT,code TEXT,UNIQUE(branch,code))")
        for i,branch in enumerate(BRANCHES):
            name=f"f{i}"
            db.execute(f"CREATE VIRTUAL TABLE {name} USING fts5(did UNINDEXED,words)")
            ids=[]
            for d in docs:
                if d["branch"] != branch: continue
                did, text = d["id"], d["text"]
                db.execute("INSERT INTO doc VALUES(?,?,?,?)",(did,branch,text,d.get("code")))
                db.execute(f"INSERT INTO {name} VALUES(?,?)",(did," ".join(tokenize(text))))
                # 文本、场馆或同义词表改变，原向量绝不复用。
                key = hashlib.sha256(json.dumps([branch,text,CONCEPTS],ensure_ascii=False).encode()).hexdigest()
                if did in cache and cache[did]['key']==key:
                    vectors[did]=cache[did]
                else:
                    v=unit(concept(text))
                    if not any(v): raise ValueError(f"{did} 无概念特征")
                    vectors[did]=dict(key=key,vector=v)
                    updated.append(did)
                ids.append(did)
            mappings[branch]=ids
            idx=faiss.IndexFlatIP(len(CONCEPTS))
            if ids: idx.add(np.asarray([vectors[d]["vector"] for d in ids],dtype='float32'))
            faiss.write_index(idx,str(folder/f"v{i}.faiss"))
        db.commit()
    if set(vectors)!={d["id"] for d in docs}:raise ValueError('场馆未登记')
    write(folder/'ids.json',mappings)
    write(folder/'cache.json',vectors)
    write(folder/'hashes.json',{p.name:digest(p) for p in sorted(folder.iterdir())})
    return sorted(updated)


class Library:
    """展示版只读快照。分店与禁用名单是调用方已经核准的范围。"""
    def __init__(self,folder):
        self.folder=folder
        self.np,self.faiss=io_libs()
        expected=json.loads((folder/'hashes.json').read_text(encoding='utf8'))
        if expected.keys()!={'v0.faiss','v1.faiss','index.db','ids.json','cache.json'}:
            raise ValueError('快照缺少必要组件')
        if any(digest(folder/key)!=sha for key,sha in expected.items()):
            raise ValueError('快照组件不一致')
        self.ids=json.loads((folder/'ids.json').read_text(encoding='utf8'))
        self.idx={b:self.faiss.read_index(str(folder/f'v{i}.faiss')) for i,b in enumerate(BRANCHES)}
        for b in BRANCHES:
            if self.idx[b].ntotal!=len(self.ids[b]): raise ValueError("向量行数错位")

    def search(self,query,branch,blocked=(),window=3):
        i=BRANCHES.index(branch)
        if window<1: raise ValueError('重排候选数必须为正')
        with closing(sqlite3.connect((self.folder/"index.db").resolve().as_uri()+"?mode=ro",uri=True)) as db:
            rows=db.execute('SELECT did,body FROM doc WHERE branch=?',(branch,)).fetchall()
            docs={k:v for k,v in rows if k not in blocked}
            code=cabinet(query)
            # 柜号精确命中优先。缺号码、超范围、多号码都不能降级为相似柜子。
            if code or re.search(r'[0-9０-９柜]',query):
                hits=db.execute('SELECT did FROM doc WHERE branch=? AND code=?',(branch,code)).fetchall()
                ids=[x[0] for x in hits if x[0] in docs]
                return dict(query=query,branch=branch,code=code,route="编号",lexical=ids,semantic=[],
                            bm25={},cosine={},rrf={},ranked=ids,notices=[docs[d] for d in ids])
            tokens=tokenize(query)
            hits=[]
            if tokens:
                name=f'f{i}'
                hits=db.execute(f"SELECT did, bm25({name}) AS s FROM {name} WHERE {name} MATCH ? "
                                "ORDER BY s ASC,did ASC",(phrase(tokens),)).fetchall()
            lex={k:v for k,v in hits if k in docs}
            active=concept(query)
            vals=[]
            if any(active) and self.ids[branch]:
                x=self.np.asarray([unit(active)],dtype='float32')
                scores,ids=self.idx[branch].search(x,len(self.ids[branch]))
                vals=[(self.ids[branch][j],float(s)) for j,s in zip(ids[0],scores[0]) if j>=0 and s>0]
            vec={k:v for k,v in sorted(vals,key=lambda p:(-p[1],p[0])) if k in docs}
            fused=rrf(list(lex)[:TOP],list(vec)[:TOP])
            # 小语料可以取回整张名单。仅在窗口内重排，以覆盖的概念个数为先。
            shortlist=list(fused)[:window]
            def coverage(d):
                return sum(a*b for a,b in zip(active,concept(docs[d])))
            ranked=sorted(shortlist,key=lambda d:(-coverage(d),-fused[d],d))
            return dict(query=query,branch=branch,route="混合",lexical=list(lex),semantic=list(vec),
                        bm25=lex,cosine=vec,rrf=fused,ranked=ranked,notices=[docs[d] for d in ranked])


def benchmark():
    np,faiss=io_libs()
    rng=np.random.default_rng(30)
    x=rng.standard_normal((1024,32)).astype("float32")
    q=rng.standard_normal((64,32)).astype("float32")
    faiss.normalize_L2(x);faiss.normalize_L2(q)
    brute=np.argsort(-(q@x.T),axis=1,kind="stable")[:,:5]
    flat=faiss.IndexFlatIP(32);flat.add(x)
    dist,truth=flat.search(q,5)
    if not np.array_equal(brute,truth): raise AssertionError("精确检索结果不一致")
    ivf=faiss.IndexIVFFlat(faiss.IndexFlatIP(32),32,16,faiss.METRIC_INNER_PRODUCT)
    ivf.cp.seed=30
    before=ivf.is_trained
    ivf.train(x);ivf.add(x)
    sizes=[ivf.invlists.list_size(i) for i in range(16)]
    trials=[]
    for nprobe in (1,2,4,8,16):
        ivf.nprobe=nprobe
        for _ in range(5):ivf.search(q,5)
        raw=[]
        for _ in range(30):
            start=time.perf_counter_ns()
            _,ids=ivf.search(q,5)
            raw.append(time.perf_counter_ns()-start)
        hits=sum(len(set(good)&set(pred)) for good,pred in zip(truth,ids))
        trials.append(dict(nprobe=nprobe,hits=hits,total=320,recall=hits/320,first=ids[0].tolist(),
                           median_us=statistics.median(raw)/1000,p95_us=sorted(raw)[28]/1000,ns=raw))
    if trials[-1]['hits']!=320:raise AssertionError("全桶未找齐精确前五")
    return (dict(seed=30,rows=1024,dim=32,queries=64,k=5,exact_matches=320,
                 first_ids=truth[0].tolist(),first_scores=dist[0].tolist(),neighbors=truth.tolist()),
            dict(nlist=16,before=bool(before),trained=bool(ivf.is_trained),ntotal=ivf.ntotal,bucket_sizes=sizes),
            dict(faiss=faiss.__version__,numpy=np.__version__,threads=1,warmup=5,runs=30,batch=64,trials=trials))


def bounds():
    with closing(sqlite3.connect(':memory:')) as db:
        db.execute("CREATE VIRTUAL TABLE a USING fts5(t)")
        db.execute("INSERT INTO a VALUES('周末闭馆'),('周末 闭馆')")
        found=[i for i, in db.execute("SELECT rowid FROM a WHERE a MATCH ?", ("闭馆",))]
        return dict(sqlite=sqlite3.sqlite_version, query="闭馆", indexed=["周末闭馆","周末 闭馆"], matches=found)


def weights():
    with closing(sqlite3.connect(':memory:')) as db:
        db.execute("CREATE VIRTUAL TABLE a USING fts5(t)")
        rows=['周末 闭馆','东馆 周末 夜场 闭馆','储物柜','学生票','水杯']
        db.executemany("INSERT INTO a VALUES(?)",[(x,) for x in rows])
        sql="SELECT rowid,bm25(a) AS s FROM a WHERE a MATCH ? ORDER BY s, rowid"
        result={q: [list(r) for r in db.execute(sql, (q,))] for q in ('关门','闭馆','周末 AND 闭馆')}
        return dict(texts=rows, scores=result)


def groups(lib):
    allrows=[]
    for item in QUESTIONS:
        raw=lib.search(item["query"],item["branch"])
        item=dict(item)
        for stage in ('lexical','semantic','ranked'):
            item[stage]=ranking(raw[stage],item["allow"],1)
        allrows.append(item)
    summary={}
    for key in ("编号","改写","时间"):
        rows=[r for r in allrows if r["group"]==key]
        summary[key]={"questions":len(rows),**{
            k:sum(r[k]["hit"] for r in rows) for k in ("lexical","semantic","ranked")}}
    return dict(summary=summary,details=allrows)


def publish_local(root, version, blocked):
    """用一个文件同时切换快照名与独立撤回名单，保留回退时仍需拒绝的编号。"""
    if version not in ("v1","v2","v3"):raise ValueError("未知版本")
    # 在指针指向新版本前验证文件成套；示例假设只有一个写进程。
    Library(root/version)
    if (root/'active.json').exists():
        prev=json.loads((root/'active.json').read_text(encoding='utf8'))
        if not set(prev["blocked"]).issubset(blocked):raise ValueError("不能丢失撤回记录")
        if version=="v1" and prev["version"]!="v1":raise ValueError("旧版时间不再生效")
    state=dict(version=version,blocked=sorted(blocked))
    write(root/'active.tmp',state)
    os.replace(root/'active.tmp',root/'active.json')
    return state


def active(root,query,branch):
    state=json.loads((root/'active.json').read_text(encoding='utf8'))
    if state["version"] not in ("v1","v2","v3"):raise ValueError("未知版本")
    lib=Library(root/state["version"])
    return lib.search(query,branch,set(state["blocked"]))


def experiment(root):
    root.mkdir(parents=True,exist_ok=False)
    report={}
    build(root/'v1',DOCS)
    lib=Library(root/'v1')
    publish_local(root,'v1',set())
    east,west=BRANCHES
    report["581"]=dict(announcements=DOCS,questions=QUESTIONS,
                       group_sizes=dict(Counter(x["group"] for x in QUESTIONS)))
    ranked=['N03','N02','N01']
    allowed=['N01','N02']
    report["582"]=dict(type='练习排名',allow=allowed,ranked=ranked,metrics=[ranking(ranked,allowed,k) for k in (1,2,3)])
    report["583"]=dict(parsed={q:cabinet(q) for q in ['B 区 17 号柜','b017','Ｂ０１７','B117','B1000','17号柜']},
                       exact=[lib.search(q['query'],q['branch']) for q in QUESTIONS[:3]])
    report["584"]=dict(boundary=bounds(), east=lib.search('闭馆',east)['lexical'])
    report["585"]=weights()
    texts=['周末几时关门',BASE['N01']['text'],BASE['N02']['text'],'🪁']
    report["586"]=dict(axes=list(CONCEPTS), source='人工同义词概念表',
                       encodings=[dict(text=t,bits=concept(t),unit=unit(concept(t))) for t in texts])
    hits=lib.search(texts[0],east)
    report["587"]=dict(example={"q":[3,4],"a":[4,3],"b":[10,0],"inner":[24,30],"cosine":[0.96,0.6]},
                       query=texts[0],cosine=hits['cosine'])
    report["588"],report["589"],report["590"]=benchmark()
    report["591"]=dict(query=texts[0],bm25=hits['bm25'],cosine=hits['cosine'],example='不同分数范围不能直接等权相加')
    lex=['N02','N06','N01']
    vec=['N01','N02','N08']
    report["592"]=dict(constant=60,example=dict(lexical=lex,semantic=vec,scores=rrf(lex,vec)),actual=hits)
    repeated=['N02','N02','N03','N01']
    report["593"]=dict(example=repeated,before=list(dict.fromkeys(repeated[:2])),
                       after=list(dict.fromkeys(repeated))[:2],once=rrf(repeated))
    report["594"]=dict(query=hits['query'],trials=[lib.search(hits['query'],east,window=k) for k in (1,2,3)])
    report["595"]=groups(lib)
    changed={'N01','N02'}
    later=[dict(d,text=d["text"].replace("22:00","21:00"),time="21:00") if d["id"] in changed else d for d in DOCS]
    updated=build(root/'v2',later,root/'v1')
    publish_local(root,'v2',set())
    lib2=Library(root/'v2')
    report["596"]=dict(reencoded=updated,reused=len(later)-len(updated),before=hits["notices"][:2],
                       after=active(root,texts[0],east)['notices'][:2],
                       same_vector=unit(concept(DOCS[0]['text']))==unit(concept(later[0]['text'])),
                       rebuilt_index=True)
    block={'N03'}
    reduced=[d for d in later if d["id"] not in block]
    after_remove=build(root/'v3',reduced,root/'v2')
    publish_local(root,'v3',block)
    report["597"]=dict(blocked=sorted(block),remaining=len(reduced),reencoded=after_remove,
                       old_without_policy=lib2.search('B017',east)['ranked'],
                       old_with_policy=lib2.search('B017',east,block)['ranked'],
                       new=active(root,'B017',east)['ranked'])
    report["598"]=dict(v1={b:lib.search('B017',b)['ranked'] for b in BRANCHES},
                       v3={b:active(root,'B017',b)['ranked'] for b in BRANCHES})
    swaps=[]
    for v in ('v3','v2','v3'):
        state=publish_local(root,v,block)
        now=active(root,texts[0],east)
        swaps.append(dict(**state,east_counter=active(root,'B017',east)['ranked'],
                          west_counter=active(root,'B017',west)['ranked'],
                          current_hours=now['notices'][0]))
    report["599"]=dict(sequence=swaps,final="v3")
    rows=[]
    for item in QUESTIONS:
        result=active(root,item['query'],item['branch'])
        good=set(item['allow'])-block
        ok=result['ranked'][0] in good if good and result['ranked'] else not result['ranked'] and not good
        rows.append(dict(query=item['query'],branch=item['branch'],expected=sorted(good),
                         observed=result['ranked'][:1],ok=bool(ok)))
    for q,b,target in [('周六打烊',east,'21:00'),('周末关门',west,'20:00'),('B000',east,None),('🪁',east,None)]:
        result=active(root,q,b)
        actual=result['notices'][:1]
        ok=(bool(actual) and target in actual[0]) if target else not actual
        rows.append(dict(query=q,branch=b,expected=target,observed=actual,ok=ok))
    report["600"]=dict(total=len(rows),passed=sum(r['ok'] for r in rows),rows=rows)
    if not (report["600"]["total"]==report["600"]["passed"]==13):raise AssertionError(rows)
    write(root/'results.json',report)
    return report


def main():
    import tempfile
    p=argparse.ArgumentParser(description=__doc__)
    cmds=p.add_subparsers(dest='command',required=True)
    show=cmds.add_parser('show')
    show.add_argument('number',type=int,choices=range(581,601))
    show.add_argument('--input',type=Path,default=ROOT/'results.json')
    run=cmds.add_parser('run')
    run.add_argument('--out',type=Path,default=Path('run30'))
    ask=cmds.add_parser('search')
    ask.add_argument('query')
    ask.add_argument('--branch',choices=BRANCHES,required=True)
    ask.add_argument('--root',type=Path,help="使用 run 生成的活动版本，默认重建初始公告库。")
    args=p.parse_args()
    if args.command=='show':
        result=json.loads(args.input.read_text(encoding='utf8'))[str(args.number)]
    elif args.command=='run':
        data=experiment(args.out)
        result={'初版':data['595']['summary'],'更新后':data['600']['passed'],'总题数':data['600']['total']}
    elif args.root is not None:
        result=active(args.root,args.query,args.branch)
    else:
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)/'v1'
            build(folder,DOCS)
            result=Library(folder).search(args.query,args.branch)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
