"""Optional four-shot render and full media verification. No network."""
import argparse
import json
import tempfile
from pathlib import Path
import media45 as m

def remake(out):
    out.mkdir()
    card = json.loads((m.HERE/'event.json').read_bytes())
    notice = json.loads((m.HERE/'notice.json').read_bytes())
    rows = {}
    with tempfile.TemporaryDirectory(dir=out) as d:
        cache = Path(d)
        m.score(cache/'music.wav')
        for rev,clock in enumerate([card['time'],notice['new']],1):
            data = dict(card,time=clock)
            dest = out/f'v{rev}.webm'
            vtt = dest.with_suffix('.vtt')
            vtt.write_text(m.subtitles(data),encoding='utf8')
            parts = {s:m.render(cache,s,data) for s in 'ABC'}
            hits = [s for s,p in parts.items() if p[2]]
            m.encode([x[0] for x in parts.values()],dest,16,cache/'music.wav',vtt)
            checked = m.check(dest,m.subtitles(data))
            rows[str(rev)] = {
                'time':clock,'reused':hits,'shot_sha256':{s:x[1]['sha256'] for s,x in parts.items()},
                'vtt_sha256':m.h(vtt),
                **{k:checked[k] for k in ('sha256','bytes','frames','codecs','samples','video_ms','audio_ms','sub_ms','black')}
            }
            print(dest,'reused',hits,checked['frames'],flush=True)
    assert rows['2']['reused']==['A','C']
    assert rows['1']['shot_sha256']['B'] != rows['2']['shot_sha256']['B']
    m.save(out/'films.json',rows)

def check():
    rows = json.loads((m.HERE/'films.json').read_bytes())
    for rev,row in rows.items():
        f = m.HERE/f'v{rev}.webm'
        vtt = f.with_suffix('.vtt')
        actual = m.check(f,vtt.read_text(encoding='utf8'))
        assert m.h(vtt)==row['vtt_sha256']
        for key in ('sha256','bytes','frames','codecs','samples','black'):
            assert actual[key]==row[key],key
        print(f.name,actual['frames'],actual['samples'],'OK')

if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Do not use -O')
    p = argparse.ArgumentParser()
    p.add_argument('new_folder',nargs='?',type=Path)
    args = p.parse_args()
    remake(args.new_folder) if args.new_folder else check()
