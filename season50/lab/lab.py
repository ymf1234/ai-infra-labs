"""Public CLI. All functions work on a copy of a fictitious event."""
import argparse
import json
from pathlib import Path
import tempfile
from race import (ROOT, EVENT, TICKET, FILMS, CHANNELS, ROUTES, PHASES, WARNING, TARGET,
                  ASSETS, NOTES, public_sources, queue, minutes, revise, impacted, phone, note,
                  order_tests, answer, judge_notice, poster, replay, verify, load, write, sha, model)


def text(obj):
    return json.dumps(obj,ensure_ascii=False,indent=2)

def board(out,archive,portable=False):
    rows = []
    reasons = [
        '请在第 5 秒暂停短片，对照海报、问答和播报稿。',
        '19:15 收到改期通知。手机仍在第一版，须遮住旧时刻并提示现场确认。',
        '恢复连接，手机回读第二版。对照五处时间后再签收。',
        '有人把第一版海报混入第二版目录。请放大海报，找到不一致的时间。',
        '恢复完整的第二版交付包，保留已批准的新赛程。'
    ]
    for i,stage in enumerate(PHASES):
        folder = 'synced' if stage=='rollback' else stage
        path = out/folder
        state = archive[stage]
        rec = load(path/'record.json')
        rev = rec['release']
        old_poster = stage in ('base','fault')
        rows.append(dict(
            rev=f'核定赛程 · 第 {rev} 版',clock=TARGET[rev],
            reason=reasons[i],ok=state['passed']==5,status=f"{state['status']}　{state['passed']}/5",
            phoneRev=f"缓存版本 {rec['versions']['手机']}",phone=load(path/'phone.json')['visible'],
            cue=(path/'clip.vtt').read_text(encoding='utf8').strip().split('\n\n')[2].splitlines()[-1],
            voice=(path/'voice.txt').read_text(encoding='utf8'),answers=load(path/'answers.json'),
            poster=('wide44.html' if old_poster else 'poster2.html') if portable else f'{folder}/poster.html',
            clip=f'v{rev}.webm' if portable else f'{folder}/clip.webm',
            caption=f'v{rev}.vtt' if portable else f'{folder}/clip.vtt'))
    return (ROOT/'board.tpl').read_text(encoding='utf8').replace('FRAMES_PLACEHOLDER',text(rows).replace('<','\\u003c'))

def dates():
    src = ASSETS['sources']
    if (NOTES['document']['event']!=EVENT['title'] or NOTES['document']['time']!=EVENT['time']
        or NOTES['document']['date']!=EVENT['date'].replace(' ','')
        or src['B1']['rows']!=[EVENT['place']]
        or src['A1']['rows']!=[NOTES['document']['date']+EVENT['time'],NOTES['document']['km']]):
        raise ValueError('inconsistent previous records')

def records(out,archive):
    dates()
    changed = revise(EVENT,TICKET)
    versions = [load(out/d/'record.json')['versions'] for d in ('base','offline','synced')]
    checks = []
    for card in (EVENT,changed):
        wrong = [q for q,v in model.CASES if answer(card,q)!=(card['time'] if v=='19:30' else v or '待现场确认')]
        checks.append({'time':card['time'],'passed':len(model.CASES)-len(wrong),'failed':wrong})
    cache = {'event':'R1','rev':1,'time':EVENT['time'],'at':0}
    notices = {case[0]:judge_notice(note(changed),2) for case in NOTES['cases']}
    return {str(k):v for k,v in {
        981:{'活动':EVENT,'核对':CHANNELS,'模拟手机离线':WARNING,'语音范围':'播报稿'},
        982:{'三条流程':ROUTES,'查询受影响出口':len(ROUTES['查询'])},
        983:{'课堂预算':'查询2 排版3 剪辑5 预留1，单位为教学点','最低查询':queue(3),'完整十一点':queue(11)},
        984:{'场次':TICKET['event'],'修订':[1,2],'共用底图':sha(ROOT/'lake.png'),'部署不合规来源':{s:public_sources(s) for s in ('S2','S3')}},
        985:{'初始':archive['base'],'改期后离线':archive['offline'],'首版文件':sorted(p.name for p in (out/'base').iterdir())},
        986:{'模型':'第46季十二短语线性分类器','题单':checks,'几时权重':model.WEIGHTS[1][5],'拒答':answer(changed,'取消报名')},
        987:{'来源':'第44季无字底图和页面模板','海报摘要':{d:sha(out/d/'poster.html') for d in ('base','synced')}},
        988:{'字幕':(out/'synced'/'clip.vtt').read_text(encoding='utf8'),'帧数':FILMS['2']['frames'],'采样点':FILMS['2']['samples']},
        989:{'课堂有效期秒':120,'同版联网显示':{str(t):phone(cache,t,True,1) for t in (-1,0,119,120)}},
        990:{'改期前':note(EVENT),'改期后':note(changed),'第47季四题共用字段规则':notices,'检查范围':'一份固定播报稿，未测外放'},
        991:{'改期单':TICKET,'距原开跑分钟':minutes(TICKET['old'])-minutes(TICKET['at']),'推迟分钟':minutes(TICKET['new'])-minutes(TICKET['old'])},
        992:{'变更字段':'time','影响':impacted('time'),'单独改地点对照':impacted('place')},
        993:{'首版':FILMS['1'],'改期版':FILMS['2'],'说明':'镜头复用以原始像素文件为准，两个成片都完整编码'},
        994:{'联网同版':phone(cache,60,True,1),'断网':phone(cache,60,False,1),'联网旧版':phone(cache,60,True,2),'演练':archive['offline']},
        995:{'先后阶段':['base','offline','synced'],'版本记录':versions,'重连':archive['synced']},
        996:{'跨日排序':order_tests(),'混入旧海报':archive['fault'],'越权来源':public_sources('S2')},
        997:{'教学点数调度':{str(c):queue(c) for c in (2,3,6,10,11)},'边界':'没有测量机器吞吐或时延'},
        998:{'错误快照':archive['fault'],'回退快照':archive['rollback'],'当前指向':load(out/'current.json')},
        999:{'本机复验命令':['python3 -B lab.py check','python3 -B lab.py replay my-run','python3 -B lab.py verify my-run'],
             '验收':verify(out),'边界':'未组织其他小组或外部设备验收'},
        1000:{'五阶段':archive,'核定时刻':changed['time'],'结论':'单机回放最终五项通过。手机为模拟，语音仅核播报稿，故障阶段被拦截。'}
    }.items()}

def check():
    with tempfile.TemporaryDirectory() as d:
        work = Path(d)/'run'
        steps = replay(work)
        data = records(work,steps)
        if json.loads(text(data))!=load(ROOT/'results.json'):
            raise ValueError('records changed')
        if (board(work,steps,True)!=(ROOT/'demo.html').read_text(encoding='utf8') or
            poster(revise(EVENT,TICKET))!=(ROOT/'poster2.html').read_text(encoding='utf8')):
            raise ValueError('demo changed')
        return {'records':len(data),'phases':len(steps),'final':verify(work)}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command',required=True)
    sub.add_parser('show').add_argument('lesson',type=int,choices=range(981,1001))
    sub.add_parser('check')
    for cmd in ('replay','verify'):
        sub.add_parser(cmd).add_argument('folder',type=Path)
    q = sub.add_parser('ask')
    q.add_argument('text')
    q.add_argument('--version',type=int,choices=(1,2),default=2)
    sub.add_parser('budget').add_argument('points',type=int)
    args = p.parse_args()
    if args.command=='show':
        return load(ROOT/'results.json')[str(args.lesson)]
    if args.command=='check':
        return check()
    if args.command=='verify':
        return verify(args.folder)
    if args.command=='budget':
        return queue(args.points)
    if args.command=='ask':
        return {'version':args.version,'q':args.text,'answer':answer(EVENT if args.version==1 else revise(EVENT,TICKET),args.text)}
    steps = replay(args.folder)
    (args.folder/'index.html').write_text(board(args.folder,steps),encoding='utf8')
    return {k:v['status'] for k,v in steps.items()}

if __name__=='__main__':
    try:
        print(text(main()))
    except (OSError,ValueError,KeyError,TypeError) as err:
        raise SystemExit(f'未通过 · {err}')
