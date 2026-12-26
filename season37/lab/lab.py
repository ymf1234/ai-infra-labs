"""第 37 季。示例时钟为比赛开始后的分钟数，演示业务只读。"""
import argparse
import hashlib
import http.client
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from price import price

HERE = Path(__file__).resolve().parent
HOST = '127.0.0.1'
HOURS = '请问周末几点关门'
SECOND = '请问七十号场地在哪里'
MANUAL = '请到服务台人工核实。'
WAIT = '实时状态未核实，未预约，未收款。请到服务台人工核实。'
LIVE = ('订', '预约', '空场', '有空', '余位', '还有', '支付', '付款', '退票', '下单')
BUDGET = dict(total=4096, system=2048, reserve=512, speech=512, app=256, model=768)


def load(path):
    return json.loads(Path(path).read_text(encoding='utf8'))


def write(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2)+'\n', encoding='utf8')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verify(root, group):
    items = load(HERE/'manifest.json')[group]
    for name, (size, expected) in items.items():
        file = root/name
        with file.open('rb') as src:
            digest = hashlib.file_digest(src, 'sha256').hexdigest()
        if file.stat().st_size != size or digest != expected:
            raise ValueError('文件有变化 '+name)
    return items


def clean(text):
    return re.sub(r'[\s?？!！,，.。]+', '', text)


def valid(pack, minute):
    return type(minute) is int and pack['start'] <= minute < pack['end']


def decide(text, hint=None):
    """先看未截断的完整请求。小模型仅为保守路由提供提示。"""
    q = clean(text)
    if any(word in q for word in LIVE):
        return '实时'
    q = q.removeprefix('请问').removeprefix('东馆')
    if q in ('团体票报价', '团体票'):
        return '报价'
    key = None
    if re.fullmatch('(周末|周六|周日|工作日|平日)几点(闭馆|关门|打烊)', q):
        key = ('工作日' if q.startswith(('工作日', '平日')) else '周末')+'闭馆'
        if hint is not None and hint != '营业时间':
            return '人工'
    if q == '失物招领在哪里' and hint in (None, '失物招领'):
        key = '失物招领'
    if q == '七十号场地在哪里':
        key = '七十号场地'
    return key or '人工'


def lookup(pack, key):
    ids = pack['index'].get(key, [])
    return [r for r in pack['docs'] if r['id'] in ids and r['branch'] == '东馆']


def answer(text, pack, minute, *, counts=None, hint=None, generate=None, room=768):
    key = decide(text, hint)
    base = dict(route=key, version=pack['version'], minute=minute, writes=0)
    def stop(reason, msg=MANUAL):
        return dict(**base, state=reason, text=msg)
    if key == '实时':
        return stop('待核实', WAIT)
    if key == '人工':
        return stop('未覆盖')
    if not valid(pack, minute):
        return stop('资料失效')
    if key == '报价':
        if (not isinstance(counts, (list, tuple)) or len(counts) != 3
                or any(type(x) is not int or not 0 <= x <= 999 for x in counts) or not sum(counts)):
            return stop('核实人数')
        receipt = list(price(*counts))
        return dict(**base, state='试算', source='P33', quote=receipt,
                    text=f'预估{receipt[-1]}元。未核实余位，未出票。')
    hits = lookup(pack, key)
    if len(hits) != 1:
        return stop('出处不唯一')
    doc = hits[0]
    result = dict(**base, state='原文', source=doc['id'], text=doc['text'])
    if generate is not None:
        if room < BUDGET['model']:
            result.update(reason='预算不足')
            return result
        try:
            candidate, finish = generate(text, doc['text'])
            if finish == 'stop' and candidate == doc['text']:
                result.update(state='模型核对通过', text=candidate)
            else:
                result.update(reason='生成未通过')
        except (MemoryError, OSError, RuntimeError, ValueError, http.client.HTTPException):
            result.update(reason='生成不可用')
    return result


class Turns:
    """单线程回放器。每个会话的最新轮次令牌单独递增。"""
    def __init__(self):
        self.seq = {}
        self.log = []

    def begin(self, who):
        self.seq[who] = self.seq.get(who, 0)+1
        return (who, self.seq[who])

    def accept(self, token, source, data):
        who, seq = token
        ok = self.seq.get(who) == seq
        self.log.append(dict(who=who, seq=seq, source=source, accepted=ok, bytes=len(data)))
        return data if ok else b''


def exchange(port, path, req=None, timeout=45):
    conn = http.client.HTTPConnection(HOST, port, timeout=timeout)
    try:
        body = json.dumps(req, ensure_ascii=False).encode() if req is not None else None
        conn.request('POST' if body else 'GET', path, body, {'Content-Type':'application/json'})
        with conn.getresponse() as r:
            if r.status != 200:
                raise RuntimeError('HTTP '+str(r.status))
            return r.read()
    finally:
        conn.close()


@contextmanager
def service(pack, classify=None, generate=None):
    """本机受控教学客户端使用。绑定回环临时端口，固定访问的快照。"""
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, data):
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == '/index':
                self.reply((HERE/'v8.json').read_bytes())
            else:
                self.send_error(404)

        def do_POST(self):
            if self.path != '/ask':
                return self.send_error(404)
            try:
                length = int(self.headers['Content-Length'])
                if not 1 <= length <= 4096:
                    raise ValueError()
                body = json.loads(self.rfile.read(length))
                if not isinstance(body,dict) or set(body) - {'text','minute','counts'}:
                    raise ValueError()
                text = body['text']
                if not isinstance(text, str) or not 0 < len(text) <= 128:
                    raise ValueError()
                hint = classify(text) if classify and decide(text) in ('周末闭馆','工作日闭馆','失物招领') else None
                row = answer(**body, pack=pack, hint=hint, generate=generate)
                self.reply(json.dumps(row, ensure_ascii=False).encode())
            except (KeyError, TypeError, ValueError, RecursionError):
                self.send_error(400)
    with HTTPServer((HOST, 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, args=(.05,), daemon=True)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def ask(port, text, minute=30, **kw):
    return json.loads(exchange(port, '/ask', dict(text=text, minute=minute, **kw)))


def install(active, payload, minute, fault=False):
    """演示一个写入者在更换文件前退出，候选须与事先固定的 v8 摘要一致。"""
    target = load(HERE/'manifest.json')['core']['v8.json']
    if [len(payload), sha(payload)] != target:
        raise ValueError('候选与清单不符')
    new = json.loads(payload)
    old = load(active)
    if new['version'] <= old['version'] or not valid(new, minute):
        raise ValueError('版本或有效期不合要求')
    staging = active.with_suffix('.part')
    with staging.open('wb') as f:
        f.write(payload[:len(payload)//2] if fault else payload)
        f.flush()
        os.fsync(f.fileno())
        if fault:
            os._exit(37)  # 仅对测试子进程使用
    if sha(staging.read_bytes()) != target[1]:
        raise ValueError('暂存不完整')
    os.replace(staging, active)


def exercises():
    core = verify(HERE, 'core')
    pack = load(HERE/'v7.json')
    with service(pack) as port:
        tasks = [ask(port,HOURS), ask(port,'团体票报价',counts=[5,5,0]), ask(port,'还有余位吗'), ask(port,'请预约'), ask(port,'支付'), ask(port,'年卡多少钱')]
        blob = exchange(port,'/index')
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            live = work/'active.json'
            live.write_bytes((HERE/'v7.json').read_bytes())
            child = subprocess.run([sys.executable,'-B','-c',
                "from lab import *; install(Path(sys.argv[1]),sys.stdin.buffer.read(),55,True)",live],
                cwd=HERE, input=blob, timeout=15)
            if child.returncode != 37:
                raise RuntimeError('未触发指定中断')
            crash = dict(exit=child.returncode, staged=live.with_suffix('.part').stat().st_size,
                         total=len(blob), retained=load(live)['version'],
                         expired=answer(HOURS,load(live),60)['state'])
            before = answer(HOURS, load(live), 55)
            install(live, blob, 55)
            after = answer(HOURS, load(live), 55)
            crash.update(recovered=load(live)['version'])
        turn = Turns()
        a,b = turn.begin('A'),turn.begin('B')
        rows = [ask(port,HOURS),ask(port,'失物招领在哪里'),ask(port,SECOND)]
        turn.accept(b,rows[1]['source'],rows[1]['text'].encode())
        new = turn.begin('A')
        turn.accept(a,rows[0]['source'],rows[0]['text'].encode())
        turn.accept(new,rows[2]['source'],rows[2]['text'].encode())
    data = load(HERE/'manifest.json')
    def oom(*_):
        raise MemoryError()
    return {
        '721':tasks, '722':dict(example_MiB=BUDGET, external_bytes={g:sum(i[0] for i in v.values()) for g,v in data.items() if g!='core'}),
        '723':dict(files=len(core), pins=data), '725':dict(before=pack['index']['周末闭馆'], east=lookup(pack,'周末闭馆'), reply=tasks[0]),
        '728':[answer('团体票报价',pack,30,counts=c) for c in ([9,0,1],[10,0,0],[5,5,0],[7,4,2],[True,0,0])],
        '732':[answer(HOURS,pack,i) for i in (-1,0,59,60)],
        '733':[answer(q,pack,30) for q in ['周末几点关门顺便订个场','还有几个空场','能付款吗','今日余位']],
        '734':dict(precheck=answer(HOURS,pack,30,room=767,generate=oom), injected=answer(HOURS,pack,30,generate=oom),
                   wrong=answer(HOURS,pack,30,generate=lambda *_:('晚上九点','stop'))),
        '736':dict(source='本机回环模拟重连',before=before,after=after,digest=sha(blob)),
        '737':crash, '738':turn.log
    }


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('show').add_argument('number',choices=list(map(str,range(721,741))))
    sub.add_parser('replay')
    sub.add_parser('serve')
    full = sub.add_parser('full')
    full.add_argument('out',type=Path)
    full.add_argument('--isolate',action='store_true')
    args = parser.parse_args()
    if args.command == 'show':
        obj = load(HERE/'results.json')[args.number]
    elif args.command == 'serve':
        verify(HERE,'core')
        with service(load(HERE/'v7.json')) as port:
            print(f'http://{HOST}:{port}/ask',flush=True)
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                return
    elif args.command == 'full':
        from engines import capture
        obj = capture(args.out, args.isolate)
    else:
        obj = exercises()
    print(json.dumps(obj,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    run()
