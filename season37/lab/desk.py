"""本地文字前台与录音回放。按来源、版本和原文匹配随包的合成答复。"""
import argparse
from pathlib import Path
import lab
from voice import read_wav,save_wav

def demonstration(version,minute,out):
    lab.verify(lab.HERE,'core')
    pack=lab.load(lab.HERE/f'v{version}.json')
    memo=lab.load(lab.HERE/'results.json')
    cache={}
    requests=[]
    for i,stem in enumerate(['hours','court70']):
        text=memo['726']['files'][stem+'.wav']['final']
        requests.append((text,{}))
        item=memo['729']['tts'][i]
        data=read_wav(lab.HERE/(stem+'-answer.wav'))
        if lab.sha(data)!=item['pcm_sha256']:
            raise ValueError('合成音频与记录不匹配')
        source=memo['727']['answers'][i]['source']
        cache[(7,source,item['text'])]=data
        print(stem+'.wav','已存的识别结果',text)
    out.mkdir(parents=True,exist_ok=False)
    requests+=[('团体票报价',dict(counts=[5,5,0])),
              ('还有余位吗',{}),('失物招领在哪里',{})]
    report=[]
    with lab.service(pack) as port:
        for i,(text,kw) in enumerate(requests,1):
            row=lab.ask(port,text,minute,**kw)
            audio=cache.get((row['version'],row.get('source'),row['text']))
            if audio:
                save_wav(out/f'{i}.wav',audio)
            report.append(dict(input=text,answer=row,audio=f'{i}.wav' if audio else None))
            print(text,'→',row['text'],row.get('source','无出处'),report[-1]['audio'] or '文字')
    lab.write(out/'report.json',report)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--version',type=int,choices=[7,8],default=7)
    parser.add_argument('--minute',type=int,default=30)
    args=parser.parse_args()
    demonstration(args.version,args.minute,args.out)
