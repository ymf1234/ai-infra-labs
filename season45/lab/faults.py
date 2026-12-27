"""端到端错误样本。黑帧注入解码流，延迟注入音轨，输出仅保留测量。"""
import json,subprocess
import numpy as np
from media import HERE,ENC,anchor_ms,guard

def exercise():
    file=HERE/'run.webm'
    # Preserve the sample count. Delay by 150 ms, then trim the tail.
    data=subprocess.check_output(ENC+['-i',file,'-map','0:a:0','-af','adelay=150:all=1,atrim=end=12',
                                    '-f','s16le','-'])
    audio=np.frombuffer(data,dtype='<i2')/32768.
    late=anchor_ms(audio)
    assert len(audio)==576000 and all(abs(x-y)<25 for x,y in zip(late,[650,4650,8650]))
    # Each drawbox covers one entire decoded frame. Test the exact luma gate.
    args=ENC+['-i',file,'-map','0:v:0','-vf',"drawbox=c=black:t=fill:enable='eq(n,108)',extractplanes=y",
              '-fps_mode','passthrough','-f','rawvideo','-']
    with subprocess.Popen(args,stdout=subprocess.PIPE) as p:
        flagged=[]
        n=0
        while buf:=p.stdout.read(960*540):
            if (np.frombuffer(buf,dtype=np.uint8)<25).mean()>.995:flagged.append(n)
            n+=1
        assert not p.wait()
    assert n==288 and flagged==[108]
    controls=[500,4500,8500]
    blocked=[]
    for bad,t in [(flagged,controls),([],late)]:
        try:guard(n,bad,t,controls,controls)
        except ValueError as exc:blocked.append(str(exc))
    assert len(blocked)==2
    return dict(audio_samples=len(audio),delayed_ms=late,black=flagged,blocked=blocked)

if __name__=='__main__':print(json.dumps(exercise(),indent=2))
