"""show 仅需标准库。其余命令按需导入渲染依赖。"""
from pathlib import Path
import argparse,json

HERE=Path(__file__).resolve().parent

def main():
    p=argparse.ArgumentParser()
    cmd=p.add_subparsers(dest='mode',required=True)
    show=cmd.add_parser('show')
    show.add_argument('lesson',type=int,choices=range(881,901))
    cmd.add_parser('check')
    for name in ('replay','mix'):
        task=cmd.add_parser(name)
        task.add_argument('output',type=Path)
        if name=='mix':
            task.add_argument('voice_folder',type=Path)
    args=p.parse_args()
    if args.mode=='show':
        data=json.loads((HERE/'results.json').read_bytes())[str(args.lesson)]
        print(json.dumps(data,ensure_ascii=False,indent=2))
        return
    if not __debug__:
        p.error('Use plain Python without -O')
    from media import check,h,build
    if args.mode=='check':
        result=check(HERE/'run.webm',(HERE/'run.vtt').read_text(encoding='utf8'))
        ref=json.loads((HERE/'manifest.json').read_bytes())
        assert result['sha256']==ref['checks']['webm']['sha256']
        for prop,file in [('pipeline','media.py'),('sound',None),('captions','run.vtt'),('event','event.json')]:
            if file:assert h(HERE/file)==ref[prop]
        spec=ref['shots']['A']['spec']
        assert h(HERE/'scene.py')==spec['generator'] and h(HERE/'lake.png')==spec['asset']
        print(json.dumps({k:v for k,v in result.items() if k not in ['track','pts']},indent=2))
        return
    if args.output.exists():
        p.error('Output must be a new directory')
    if args.mode=='mix':
        args.output.mkdir()
        build(args.output/'mix',args.output/'cache',json.loads((HERE/'event.json').read_bytes()),
              web=True,voices=args.voice_folder)
    else:
        from experiments import replay
        replay(args.output)
    print(args.output)

if __name__=='__main__':main()
