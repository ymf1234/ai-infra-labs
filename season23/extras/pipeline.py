"""青禾书库，标准库离线语料工程。运行 python pipeline.py demo。"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import unicodedata as ud

HERE = Path(__file__).resolve().parent
BLOCK = 6
FILES = ("ledger.jsonl", "records.jsonl", "vocab.json", "blocks.jsonl")
PAD, EOS = 0, 1
KEY = re.compile(r"[a-z][a-z0-9-]{0,31}")
MAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]+")


def need(test, why):
    if not test:
        raise ValueError(why)


def digest(data):
    return sha256(data).hexdigest()


def wire(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")


def jsonl(rows):
    return b"".join(map(wire, rows))


def obj(pairs):
    result = dict(pairs)
    need(len(result) == len(pairs), "重复字段")
    return result


def no_number(_):
    raise ValueError("本契约不含数值字段")


def parse(raw, held=False):
    # 限制为本项目的字符串、字符串数组和对象。可疑数据不写入收货账。
    row = json.loads(raw.decode("utf-8"), object_pairs_hook=obj, parse_int=no_number,
                     parse_float=no_number, parse_constant=no_number)
    required = {"id", "family", "text"} | (set() if held else {"use"})
    need(type(row) is dict and set(row) == required, "字段错误")
    for k in ("id", "family"):
        need(isinstance(row[k], str) and KEY.fullmatch(row[k]), "标识无效")
    if not held:
        need(type(row["use"]) is list and all(type(v) is str for v in row["use"]), "用途字段错误")
    need(type(row["text"]) is str, "正文类型错误")
    text = ud.normalize("NFC", row["text"].strip())
    text.encode("utf-8")  # 拦下转义形式的孤立代理码点
    need(all(ud.category(c) != "Cc" for c in text), "正文含控制字符")
    return {**row, "text": text}


def read_rows(data, held=False):
    """只用 LF 断行。CRLF 和末行无 LF 时仍保留准确的原始字节偏移。"""
    import io
    ids = set()
    offset = 0
    for i, raw in enumerate(io.BytesIO(data), 1):
        rec = {"line": i, "offset": offset, "size": len(raw), "sha256": digest(raw)}
        offset += len(raw)
        try:
            row = parse(raw, held)
        except (ValueError, RecursionError):
            need(not held, f"冻结文件第 {i} 行不合法")
            yield dict(rec, status="invalid"), None
            continue
        need(row["id"] not in ids, f"第 {i} 行编号重复")
        ids.add(row["id"])
        text = row["text"]
        if not held and "train" not in row["use"]:
            reason = "purpose"
        elif MAIL.search(text):
            reason = "review"
        elif len(text) < 2:
            reason = "short"
        else:
            reason = None
        if reason:
            need(not held, f"冻结文件第 {i} 行不能作为评测样本")
            yield dict(rec, status=reason), None
        else:
            yield rec, row


def grams(text):
    return {text[k:k+2] for k in range(len(text)-1)}


def containment(rows, frozen):
    """全量字对倒排，只连接同族或交并比至少一半的记录。返回到冻结区的可复查路径。"""
    docs = {r["id"]:r for r in rows+frozen}
    need(len(docs) == len(rows)+len(frozen), "来料和评测编号不能重叠")
    words = {k:grams(r["text"]) for k,r in docs.items()}
    groups = defaultdict(set)
    index = defaultdict(set)
    links = defaultdict(dict)
    for k in sorted(docs):
        fam = docs[k]["family"]
        candidates = groups[fam].copy()
        groups[fam].add(k)
        for g in words[k]:
            candidates.update(index[g])
            index[g].add(k)
        for j in sorted(candidates):
            if docs[j]["family"] == fam:
                kind = "family"
            elif docs[k]["text"] == docs[j]["text"]:
                kind = "exact"
            elif 2*len(words[k] & words[j]) >= len(words[k] | words[j]):
                kind = "near"
            else:
                continue
            links[j][k] = links[k][j] = kind
    # 从全部冻结题同时向外扩散。每个节点保留朝向最近冻结根的上一跳。
    todo = deque(sorted(r["id"] for r in frozen))
    blocked = {k:{"via":"held", "root":k} for k in todo}
    while todo:
        here = todo.popleft()
        for k,reason in sorted(links[here].items()):
            if k not in blocked:
                blocked[k] = {"via":reason,"parent":here,"root":blocked[here]["root"]}
                todo.append(k)
    return blocked


def shortlist(source, holdout):
    arrival = list(read_rows(source))
    frozen = [r for _,r in read_rows(holdout, True)]
    need(frozen, "评测清单为空")
    blocked = containment([r for _,r in arrival if r], frozen)
    ledger, groups = [], defaultdict(list)
    for rec,row in arrival:
        ledger.append(rec)
        if row is None:
            continue
        k = row["id"]
        rec.update(id=k, family=row["family"])
        if k in blocked:
            rec.update(status="holdout", **blocked[k])
        else:
            groups[row["text"]].append(rec)
    docs = []
    for text, members in groups.items():
        members.sort(key=lambda r:r["id"])
        rep = members[0]["id"]
        for j,rec in enumerate(members):
            rec.update(status="repeat" if j else "train", representative=rep)
        docs.append({"id":rep, "text":text, "sources":[r["line"] for r in members]})
    need(docs, "无可用训练页，拒绝切换")
    return ledger, sorted(docs, key=lambda row:row["id"])


def encode(docs):
    """每个码点分配一个整数。文档不切开，过长时明确拒绝本批。"""
    alphabet = sorted(set("".join(r["text"] for r in docs)))
    vocab = {ch:i+2 for i,ch in enumerate(alphabet)}
    packs, current = [], []
    count = 0
    for row in docs:
        ids = [vocab[ch] for ch in row["text"]] + [EOS]
        need(len(ids) <= BLOCK, f'{row["id"]} 超长，须另订切分规则')
        if count+len(ids) > BLOCK:
            packs.append(current)
            current, count = [], 0
        current.append((row["id"],ids))
        count += len(ids)
    if current:
        packs.append(current)
    blocks = []
    for i,pack in enumerate(packs):
        tokens, pos, loss, cuts = [], [], [], [0]
        for key,ids in pack:
            tokens.extend(ids)
            pos.extend(range(len(ids)))
            loss.extend([1]*(len(ids)-1)+[0])
            cuts.append(len(tokens))
        pad = BLOCK-len(tokens)
        blocks.append(dict(block=i, docs=[k for k,_ in pack], boundaries=cuts,
                           tokens=tokens+[PAD]*pad, position=pos+[0]*pad,
                           loss=loss+[0]*pad))
    return vocab, blocks


def validate(ledger, docs, vocab, blocks):
    """解码回原文，检查来源分区、训练目标与分段边界。"""
    need([l["line"] for l in ledger]==list(range(1,len(ledger)+1)), "行号断裂")
    sources = {l["line"]:l for l in ledger if l["status"] in ("train","repeat")}
    claimed = [n for d in docs for n in d["sources"]]
    need(sorted(claimed)==sorted(sources), "来源丢失或重计")
    for d in docs:
        group = [sources[n] for n in d["sources"]]
        need(group[0]["id"]==d["id"] and group[0]["status"]=="train" and
             all(g["representative"]==d["id"] for g in group), "代表冲突")
    table = {d["id"]:d["text"] for d in docs}
    need([k for b in blocks for k in b["docs"]]==list(table), "块顺序或数量错误")
    inverse = {i:c for c,i in vocab.items()}
    for i,b in enumerate(blocks):
        t,p,m = b["tokens"], b["position"], b["loss"]
        cuts = b["boundaries"]
        need(i==b["block"] and len(t)==len(p)==len(m)==BLOCK, "块形状错误")
        need(cuts[0]==0 and len(cuts)==len(b["docs"])+1, "缺少边界")
        for k,start,end in zip(b["docs"],cuts,cuts[1:]):
            need(0<=start<end<=BLOCK and t[end-1]==EOS, "无结束位")
            need("".join(inverse[z] for z in t[start:end-1])==table[k], "正文不匹配")
            need(p[start:end]==list(range(end-start)), "位置未重置")
            need(m[start:end]==[1]*(end-start-1)+[0], "跨文档预测")
        need(not any(t[cuts[-1]:]+p[cuts[-1]:]+m[cuts[-1]:]), "填充错误")


def compile_corpus(source, holdout):
    ledger, docs = shortlist(source, holdout)
    vocab, blocks = encode(docs)
    validate(ledger, docs, vocab, blocks)
    files = {"ledger.jsonl":jsonl(ledger),"records.jsonl":jsonl(docs),
             "vocab.json":wire(vocab),"blocks.jsonl":jsonl(blocks)}
    counts = dict(Counter(r["status"] for r in ledger))
    report = dict(rows=len(ledger), counts=counts, blocks=len(blocks),
                  active=sum(b["boundaries"][-1] for b in blocks),
                  targets=sum(sum(b["loss"]) for b in blocks))
    manifest = dict(report=report, source=digest(source), frozen=digest(holdout),
                    recipe=dict(version=1, block=BLOCK, normalization="NFC", ucd=ud.unidata_version,
                                min_chars=2, threshold="1/2", unit="codepoint",
                                program=digest(Path(__file__).read_bytes())),
                    files={k:digest(v) for k,v in files.items()})
    files["manifest.json"] = wire(manifest)
    return digest(files["manifest.json"]), files, report


def check_version(folder, expected):
    need(re.fullmatch(r"[0-9a-f]{64}", expected), "非法版本")
    need(folder.is_dir() and not folder.is_symlink(), "版本目录异常")
    need({p.name for p in folder.iterdir()} == {*FILES,"manifest.json"}, "文件清单不符")

    def read(name, sha):
        path = folder/name
        need(not path.is_symlink() and path.is_file(), "不读取链接文件")
        raw = path.read_bytes()
        need(digest(raw)==sha, f"{name} 摘要不符")
        return raw

    manifest = json.loads(read("manifest.json", expected))
    need(set(manifest["files"]) == set(FILES), "缺少派生文件")
    data = {f:read(f,manifest["files"][f]) for f in FILES}
    ledger, docs, blocks = [[json.loads(line) for line in data[k].splitlines()]
                            for k in ("ledger.jsonl","records.jsonl","blocks.jsonl")]
    validate(ledger,docs,json.loads(data["vocab.json"]),blocks)
    return manifest, blocks, docs


def current(root):
    pointer = root/"CURRENT"
    need(pointer.is_file() and not pointer.is_symlink(), "没有有效入口")
    key = pointer.read_text(encoding="ascii").strip()
    need(re.fullmatch("[a-f0-9]{64}",key), "非法版本号")
    need(not (root/"versions").is_symlink(), "版本目录不能是链接")
    return key, *check_version(root/"versions"/key,key)


def install(root, source, holdout, fault=None):
    key, files, report = compile_corpus(source,holdout)
    need(not root.is_symlink(), "不使用链接工作区")
    folder = root/"versions"
    need(not folder.is_symlink(), "不使用链接目录")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder/key
    # 约定只有一个写入者。回读失败不覆盖现有版本，故障样本仅损坏临时候选。
    with tempfile.TemporaryDirectory(dir=root, prefix="candidate-") as tmp:
        stage = Path(tmp)/"next"
        stage.mkdir()
        for name,value in files.items():
            (stage/name).write_bytes(value)
        if fault == "corrupt":
            raw = files["blocks.jsonl"]
            (stage/"blocks.jsonl").write_bytes(b"!"+raw[1:])
        check_version(stage,key)
        if not target.exists() and not target.is_symlink():
            stage.rename(target)
        check_version(target,key)
        if fault == "stop":
            raise RuntimeError("演练中止，尚未切换")
        candidate = Path(tmp)/"CURRENT"
        candidate.write_bytes((key+"\n").encode("ascii"))
        os.replace(candidate,root/"CURRENT")
    return dict(version=key, **report)


def trace(root, line):
    key, manifest, blocks, docs = current(root)
    dispatch = [d["id"] for d in docs if line in d["sources"]]
    need(1<=line<=manifest["report"]["rows"],"行号越界")
    # 使用本次已固定的版本，不重新解引用 CURRENT。
    path = root/"versions"/key/"ledger.jsonl"
    rec = json.loads(path.read_bytes().splitlines()[line-1])
    return {"version":key, "raw":manifest["source"], "entry":rec,
            "representatives":dispatch, "blocks":[b["block"] for b in blocks
                                                   if set(dispatch)&set(b["docs"])]}


def consume(root, fault=None):
    """一次固定一版。词元目标计数和该块的提交收据写在同一事务中。"""
    key, manifest, blocks, _ = current(root)
    path = root/"progress.sqlite"
    need(not path.is_symlink(), "进度库不能是链接")
    db = sqlite3.connect(str(path),isolation_level=None)
    try:
        db.execute("CREATE TABLE IF NOT EXISTS done(v TEXT, b INTEGER, n INTEGER, PRIMARY KEY(v,b))")
        db.execute("CREATE TABLE IF NOT EXISTS totals(v TEXT PRIMARY KEY, n INTEGER)")
        added = 0
        for b in blocks:
            db.execute("BEGIN IMMEDIATE")
            try:
                n = sum(b["loss"])
                k = b["block"]
                res = db.execute("INSERT INTO done VALUES(?,?,?) ON CONFLICT(v,b) DO NOTHING",
                                 (key,k,n))
                if res.rowcount:
                    if k == fault:
                        raise RuntimeError("演练中止，统计尚未写入")
                    db.execute("INSERT INTO totals VALUES(?,?) ON CONFLICT(v) DO UPDATE SET n=n+excluded.n",
                               (key,n))
                    added += 1
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
        total = db.execute("SELECT n FROM totals WHERE v=?", (key,)).fetchone()[0]
        need(total==manifest["report"]["targets"], "消费总账不符")
        return dict(added=added, targets=total, version=key)
    finally:
        db.close()


def inputs():
    return (HERE/"incoming.jsonl").read_bytes(), (HERE/"holdout.jsonl").read_bytes()


def demo():
    raw, frozen = inputs()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        original = install(root, raw, frozen)
        key = original["version"]
        expected = {"invalid":1,"purpose":1,"short":1,"review":1,
                    "train":4,"repeat":1,"holdout":3}
        need(original == dict(version=key,rows=12,counts=expected,blocks=2,active=12,targets=8),
             "请使用随附样本运行演练")
        need(install(root,raw,frozen)==original, "重建不一致")
        need(trace(root,5)["blocks"]==[0], "丢失来源")
        changed = raw.replace("春风又来".encode(),"碧潭".encode())
        failed = []
        for mode,error in (("corrupt",ValueError),("stop",RuntimeError)):
            try:
                install(root,changed,frozen,mode)
            except error as e:
                failed.append(str(e))
            need(current(root)[0]==key, "故障后入口已改变")
        need(len(failed)==2, "故障未被检出")
        try:
            consume(root, fault=1)
        except RuntimeError:
            pass
        resumed, replayed = consume(root), consume(root)
        need(resumed["added"]==1 and replayed["added"]==0, "断点恢复失败")
        updated = install(root,changed,frozen)
        need(updated["counts"]["train"]==5 and updated["blocks"]==3 and
             updated["targets"]==10 and updated["version"]!=key,"更新后的统计不符")
        return dict(original=original, failures=failed, old_readable=True,
                    resumed=resumed,replayed=replayed,updated=updated)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=("demo","build","verify","trace","consume"))
    parser.add_argument("--work",type=Path,default=Path("reading-room"))
    parser.add_argument("--input",type=Path,default=HERE/"incoming.jsonl")
    parser.add_argument("--held",type=Path,default=HERE/"holdout.jsonl")
    parser.add_argument("--line",type=int,default=5)
    args = parser.parse_args()
    root = args.work
    if args.command == "demo":
        result = demo()
    elif args.command == "trace":
        result = trace(root,args.line)
    elif args.command == "consume":
        result = consume(root)
    elif args.command == "build":
        result = install(root,args.input.read_bytes(),args.held.read_bytes())
    else:
        key, manifest, _, _ = current(root)
        expected, _, report = compile_corpus(args.input.read_bytes(),args.held.read_bytes())
        need(key==expected and manifest["report"]==report, "当前快照和指定原料或处理环境不一致")
        result = dict(verified=key, **report)
    print(json.dumps(result,ensure_ascii=False,indent=2,sort_keys=True))


if __name__ == "__main__":
    main()
