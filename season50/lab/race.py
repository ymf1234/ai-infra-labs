"""Teaching replay for one approved change. No service, credentials, or network."""
from pathlib import Path
from datetime import datetime
from html import escape
import hashlib
import json
import re
import shutil
import assistant46 as model
from captions import subtitles

ROOT = Path(__file__).resolve().parent
def load(path):
    return json.loads(path.read_bytes())

def write(path, obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf8')

def sha(path):
    with open(path,'rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

EVENT = load(ROOT/'event.json')
TICKET = load(ROOT/'notice.json')
FILMS = load(ROOT/'films.json')
ASSETS = load(ROOT/'assets48.json')
NOTES = load(ROOT/'notice47.json')
ORDER = load(ROOT/'order49.json')
CHANNELS = ('问答','海报','短片','手机','语音')
ROUTES = {'查询':['问答','手机','语音'],'排版':['海报'],'剪辑':['短片']}
WARNING = '数据可能过期，请现场确认'
TARGET = {1:'19:30',2:'20:00'}  # independent answer key for this exercise
PHASES = ('base','offline','synced','fault','rollback')
GRAPH = {
    'A':['title','distance'],'B':['time','date'],'C':['place'],
    '海报':['time','date','title','distance','place','底图'],
    '问答':['time'],'手机':['问答'],'语音':['问答','place'],
    '字幕':['A','B','C'],'短片':['A','B','C','字幕','配乐']
}

def impacted(field):
    found = {field}
    while True:
        extra = {k for k,sources in GRAPH.items() if found.intersection(sources)} - found
        if not extra:
            return sorted(found-{field})
        found.update(extra)

def minutes(t):
    if type(t) != str or not re.fullmatch(r'[0-9]{2}:[0-9]{2}',t):
        raise ValueError('use HH:MM')
    dt = datetime.strptime(t,'%H:%M')
    return dt.hour*60+dt.minute

def revise(card, ticket, base=1):
    if (ticket['approved'] is not True or ticket['role']!='赛事组'
        or ticket['event']!='R1' or ticket['fields']!=['time']):
        raise ValueError('approval or scope')
    if (type(ticket['base'])!=int or type(ticket['revision'])!=int
        or ticket['base']!=base or ticket['revision']!=base+1
        or ticket['old']!=card['time']):
        raise ValueError('stale revision')
    if not minutes(ticket['at']) < minutes(ticket['old']) < minutes(ticket['new']):
        raise ValueError('expect a same-day delay')
    return dict(card,time=ticket['new'])

def public_sources(deployment):
    spec = ASSETS['deployments'][deployment]
    runs = [r for r in ASSETS['runs'].values() if r['model']==spec['model']]
    if len(runs)!=1:
        raise ValueError('ambiguous history')
    used = set(ASSETS['snapshots'][runs[0]['data']]+ASSETS['indexes'][spec['index']])
    return sorted(s for s in used if '观众' not in ASSETS['sources'][s]['read'])

def order_tests():
    results = {}
    for name,key in [('旧版',lambda row:row[2]),('补丁B',lambda row:(row[1],row[2]))]:
        failed = []
        for case in ORDER:
            rows = sorted(case['rows'],key=key)
            if [x[0] for x in rows]!=case['want']:
                failed.append(case['case'])
        results[name] = {'passed':len(ORDER)-len(failed),'failed':failed}
    return results

def queue(capacity):
    if type(capacity)!=int or capacity<0:
        raise ValueError('nonnegative integer capacity')
    free = max(0,capacity-1)
    run,wait = [],[]
    for name,cost in [('查询',2),('排版',3),('剪辑',5)]:
        if free>=cost:
            run.append(name)
            free -= cost
        else:
            wait.append(name)
    return {'run':run,'wait':wait,'free':free}

def answer(card,q):
    field = model.choose(model.score(model.encode(q),model.WEIGHTS))
    return card[field] if field else '待现场确认'

def note(card):
    return f"湖畔夜跑，{answer(card,'几点开跑')}开跑，{card['place']}集合。"

def judge_notice(text,rev):
    # Check the two declared fields for each of the four notice prompts.
    return ('星湾公园东门' in text and re.findall('[0-9]{2}:[0-9]{2}',text)==[TARGET[rev]])

def phone(cache,now,online,required):
    safe = (online is True and isinstance(cache,dict) and type(cache.get('at'))==int
            and 0<=now-cache['at']<120 and cache.get('event')=='R1'
            and type(cache.get('rev'))==int and cache['rev']==required and required in TARGET
            and cache.get('time')==TARGET[required])
    return cache['time'] if safe else WARNING

def poster(card):
    if card not in (EVENT,revise(EVENT,TICKET)):
        raise ValueError('unapproved copy')
    page = (ROOT/'wide44.html').read_text(encoding='utf8')
    if page.count(EVENT['time'])!=2:
        raise ValueError('poster template drift')
    return page.replace(EVENT['time'],escape(card['time']))

def select_clip(card):
    rows = [k for k,v in FILMS.items() if v['time']==card['time']]
    if len(rows)!=1:
        raise ValueError('no verified clip')
    return int(rows[0])

def evidence(folder, rev, allow_offline=False):
    """Re-open the learner bundle and compare it with independent expectations."""
    def inspect(name):
        clock = TARGET[rev]
        record = load(folder/'record.json')
        versions = record['versions']
        if (record['event']!='R1' or type(record['release'])!=int or record['release']!=rev
            or not isinstance(versions,dict) or set(versions)!=set(CHANNELS) or type(versions[name])!=int):
            return '版本错误'
        if versions[name]!=rev and not (allow_offline and name=='手机' and rev==2 and versions[name]==1):
            return '版本错误'
        if name=='海报':
            html = (folder/'poster.html').read_text(encoding='utf8')
            if (re.findall(r'<time>(.*?)</time>',html)!=[clock] or html!=poster(dict(EVENT,time=clock))
                or sha(folder/'lake.png')!=sha(ROOT/'lake.png')):
                return '海报错误'
        if name=='问答':
            q = load(folder/'answers.json')
            expected = {k:(clock if v=='19:30' else v or '待现场确认') for k,v in model.CASES}
            if q!=expected:
                return '问答错误'
        if name=='短片':
            f = FILMS[str(rev)]
            vtt = folder/'clip.vtt'
            if (sha(folder/'clip.webm')!=f['sha256'] or sha(vtt)!=f['vtt_sha256']
                or f['time']!=clock or '10 月 18 日 '+clock+' 开跑' not in vtt.read_text(encoding='utf8')):
                return '短片错误'
        if name=='语音':
            text = (folder/'voice.txt').read_text(encoding='utf8')
            if not judge_notice(text,rev) or text!=f'湖畔夜跑，{clock}开跑，星湾公园东门集合。':
                return '播报稿错误'
        if name=='手机':
            device = load(folder/'phone.json')
            if type(device['online'])!=bool:
                return '手机错误'
            if allow_offline and device=={'online':False,'visible':WARNING} and record['versions'][name]==1:
                return '待查'
            if device!={'online':True,'visible':clock} or record['versions'][name]!=rev:
                return '手机错误'
        return '通过'
    def read(name):
        try:
            return inspect(name)
        except (OSError,ValueError,KeyError,TypeError):
            return '缺失或损坏'
    results = {k:read(k) for k in CHANNELS}
    passed = list(results.values()).count('通过')
    status = '同步' if passed==5 else '降级' if passed==4 and results['手机']=='待查' else '拦截'
    return {'status':status,'passed':passed,'channels':results}

def bundle(out,card,rev,cache,now,online):
    out.mkdir()
    clip = select_clip(card)
    shutil.copyfile(ROOT/'lake.png',out/'lake.png')
    shutil.copyfile(ROOT/f'v{clip}.webm',out/'clip.webm')
    (out/'clip.vtt').write_bytes(subtitles(card).encode('utf8'))
    (out/'poster.html').write_bytes(poster(card).encode('utf8'))
    (out/'voice.txt').write_text(note(card),encoding='utf8')
    write(out/'answers.json',{q:answer(card,q) for q,v in model.CASES})
    write(out/'phone.json',{'online':online,'visible':phone(cache,now,online,rev)})
    versions = dict.fromkeys(CHANNELS,rev)
    versions['手机'] = cache['rev']
    write(out/'record.json',{'event':'R1','release':rev,'versions':versions})

def replay(out):
    if public_sources('S3'):
        raise ValueError('source blocked')
    changed = revise(EVENT,TICKET)
    if EVENT['time']!=TARGET[1] or changed['time']!=TARGET[2]:
        raise ValueError('exercise answer key mismatch')
    out.mkdir()
    archive = {}
    def switch(stage, path, rev, unsafe_demo=False):
        result = evidence(path,rev,stage=='offline')
        if result['status']=='拦截' and not unsafe_demo:
            raise ValueError(result)
        tmp = out/'next.json'
        write(tmp,{'stage':stage,'path':path.name,'revision':rev})
        tmp.replace(out/'current.json')
        active = load(out/'current.json')
        archive[stage] = evidence(out/active['path'],rev,stage=='offline')
    cache = {'event':'R1','rev':1,'time':answer(EVENT,'几时'),'at':0}
    bundle(out/'base',EVENT,1,cache,0,True)
    switch('base',out/'base',1)
    bundle(out/'offline',changed,2,cache,60,False)
    switch('offline',out/'offline',2)
    cache = {'event':'R1','rev':2,'time':answer(changed,'几时'),'at':90}
    bundle(out/'synced',changed,2,cache,90,True)
    switch('synced',out/'synced',2)
    # Only an isolated exercise folder deliberately bypasses the local check.
    shutil.copytree(out/'synced',out/'fault')
    shutil.copyfile(out/'base'/'poster.html',out/'fault'/'poster.html')
    switch('fault',out/'fault',2,unsafe_demo=True)
    switch('rollback',out/'synced',2)
    if [s['status'] for s in archive.values()]!=['同步','降级','同步','拦截','同步']:
        raise ValueError('unexpected drill result')
    write(out/'timeline.json',archive)
    return archive

def verify(out):
    current = load(out/'current.json')
    if type(current['revision'])!=int or current!={'stage':'rollback','path':'synced','revision':2}:
        raise ValueError('unexpected active snapshot')
    result = evidence(out/'synced',2)
    if result['status']!='同步':
        raise ValueError(result)
    return result
