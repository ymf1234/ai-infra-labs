"""第 900 课换地点练习。先完成 lab.py replay，再传入该次输出目录。"""
import sys,json
from pathlib import Path
from media import build,save,h

def change_gate(folder):
    old=folder/'new'
    data=json.loads((old/'event.json').read_bytes())
    manifest=json.loads((old/'manifest.json').read_bytes())
    if data['place']!='星湾公园东门':
        raise ValueError('Run the original replay before the gate exercise')
    out=folder/'west'
    if out.exists():
        raise FileExistsError('west already exists, use a fresh replay')
    data['place']='星湾公园西门'
    new=build(out,folder/'cache',data,web=True)
    # Only accept the expected hits for an intact warm cache with identical tools.
    assert [a[1] for a in new['trace'][:3]]==['hit','hit','draw']
    changed=[k for k in 'ABC' if manifest['shots'][k]['sha256']!=new['shots'][k]['sha256']]
    assert changed==['C']
    text=(out/'run.vtt').read_text(encoding='utf8')
    assert '19:30' in text and data['place'] in text and '东门' not in text
    return dict(exercise='替换集合地点',new_gate=data['place'],changed=changed,
                status=new['trace'][:3],webm=h(out/'run.webm'),frames=new['checks']['webm']['frames'],
                caption=text.splitlines()[-1])

if __name__=='__main__':
    print(json.dumps(change_gate(Path(sys.argv[1])),indent=2,ensure_ascii=False))
