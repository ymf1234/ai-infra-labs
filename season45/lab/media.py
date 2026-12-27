"""离线实验。以原始 RGB 缓存消除有损中间编码，编码前逐块送入 FFmpeg。"""
from pathlib import Path
from fractions import Fraction
from graphlib import TopologicalSorter
import hashlib, json, math, os, re, shutil, sqlite3, subprocess, sys, wave
import numpy as np
import PIL
from scene import HERE, W, H, FPS, N, SAMPLES, COLORS, FONT, draw, pos

RATE=48000
BPF=W*H*3
READS={'A':['title','distance'],'B':['date','time'],'C':['place']}
GRAPH={'A':[], 'B':[], 'C':[], 'sound':[], 'text':['A','B','C'],
       'mux':['A','B','C','sound','text'], 'check':['mux'], 'receipt':['check']}
FILTER='scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709'
TAGS=['-color_range','tv','-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709']
RAW=['-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-']
ENC=['ffmpeg','-nostdin','-y','-v','error','-xerror','-filter_threads','1']

def h(path):
    with open(path,'rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def key(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True).encode()).hexdigest()

def save(p,obj):
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf8')

def render(cache,shot,data):
    spec=dict(shot=shot,frames=N,rate=FPS,width=W,height=H,
              start='ABC'.index(shot)*N,inputs={k:data[k] for k in READS[shot]},
              asset=h(HERE/'lake.png'),generator=h(HERE/'scene.py'),font=h(FONT),
              font_index=int(os.environ.get('LAKE_INDEX','0')),pillow=PIL.__version__,
              python=sys.version.split()[0])
    digest=key(spec)
    out=cache/(digest+'.rgb')
    meta=cache/(digest+'.json')
    if out.exists() and meta.exists() and out.stat().st_size==N*BPF:
        old=json.loads(meta.read_bytes())
        if old['spec']==spec and old['sha256']==h(out):
            return out,old,True
    stage=out.with_suffix('.part')
    with stage.open('wb') as f:
        for i in range(N):
            f.write(draw(shot,i,spec['inputs']).tobytes())
    assert stage.stat().st_size==N*BPF
    row=dict(key=digest,spec=spec,sha256=h(stage))
    stage.replace(out)
    save(meta,row)
    return out,row,False

def subtitles(data):
    lines=[data['title']+' · '+data['distance'],data['date']+' '+data['time']+' 开跑',
           data['place']+' 集合']
    return 'WEBVTT\n\n'+'\n\n'.join(
        f'00:00:{i*4:02}.500 --> 00:00:{i*4+3:02}.500\n{s}' for i,s in enumerate(lines))+'\n'

def score(dest,voices=None):
    # Each anchor starts exactly at an integer sample. The 1320 Hz cue is measurable.
    a=np.zeros(RATE*12)
    def note(at,hz,size,amp,decay):
        t=np.arange(round(size*RATE))/RATE
        env=np.minimum(1,t*300)*np.minimum(1,(size-t)*50)*np.exp(-t*decay)
        offset=round(at*RATE)
        a[offset:offset+len(t)] += amp*env*np.sin(2*np.pi*hz*t)
    for j,root in enumerate((220,196,174.614,196,220,261.626)):
        for k in (1,1.5,2):
            note(j*2,k*root,1.99,.035,1.2)
        for k,m in enumerate((1,1.5,2,1.25)):
            note(j*2+k*.5,root*m*2,.465,.092,5.0)
            note(j*2+k*.5,80,.14,.105,18)
    for j in range(3):
        start=(4*j+.5)
        note(start,1320,.21,.14,11)
        if voices:
            with wave.open(str(voices/('ABC'[j]+'.wav')),'rb') as f:
                if (f.getnchannels(),f.getsampwidth(),f.getframerate())!=(1,2,RATE):
                    raise ValueError('expected mono 48 kHz signed 16-bit PCM')
                if not 0<f.getnframes()<=RATE*3:
                    raise ValueError('voice must fit the three-second cue')
                v=np.frombuffer(f.readframes(f.getnframes()),dtype='<i2')/32768.
            i=round(start*RATE)
            a[i:i+len(v)]+=v*.56
    if np.max(np.abs(a))>=1:
        raise ValueError('sample peak overflow')
    with wave.open(str(dest),'wb') as f:
        f.setparams((1,2,RATE,0,'NONE','NONE'))
        f.writeframes(np.round(a*32767).astype('<i2').tobytes())

def encode(paths,dest,crf,audio=None,subs=None):
    webm=dest.suffix=='.webm'
    args=ENC+RAW
    if audio:
        args+=['-i',audio,'-i',subs,'-map','0:v','-map','1:a','-map','2:s',
               '-c:a','libopus' if webm else 'aac','-b:a','96k','-c:s','webvtt' if webm else 'mov_text',
               '-metadata:s:s:0','language=zho']
    args+=['-vf',FILTER,*TAGS,'-threads:v','2','-g','96','-crf',str(crf)]
    if webm:
        args+=['-c:v','libvpx-vp9','-b:v','0','-deadline','good','-cpu-used','4']
    else:
        args+=['-c:v','libx264','-preset','veryfast','-movflags','+faststart']
    with subprocess.Popen(args+[dest],stdin=subprocess.PIPE) as p:
        for src in paths:
            with src.open('rb') as f:
                shutil.copyfileobj(f,p.stdin,1024*1024)
        p.stdin.close()
        if p.wait():
            raise RuntimeError('encoder failed')

def probe(file,*opts):
    return json.loads(subprocess.check_output(['ffprobe','-v','error','-of','json',*opts,file]))

def timestamps(file):
    d=probe(file,'-select_streams','v:0','-show_entries','frame=pts:stream=time_base')
    return d['streams'][0]['time_base'],[r['pts'] for r in d['frames']]

def anchor_ms(samples):
    # Non-overlapping 10 ms windows. 1320 Hz correlation peak near each cue.
    t=np.arange(480)/RATE
    bins=abs(samples[:len(samples)//480*480].reshape(-1,480) @ np.exp(2j*np.pi*1320*t))
    result=[]
    for start in [50,450,850]:
        search=bins[start-30:start+31]
        if len(search)==0 or max(search)<8: raise ValueError('missing sync tone')
        result.append(int(np.argmax(search)+start-30)*10)
    return result

def guard(count,black,anchors,frames,cues):
    if count!=288 or black:raise ValueError('bad frame count or black frame')
    for j,ms in enumerate((500,4500,8500)):
        if max(abs(ms-s[j]) for s in [anchors,frames,cues])>42:
            raise ValueError('sync error beyond one nominal frame (42 ms budget)')

def check(file,caption):
    streams=probe(file,'-show_streams')['streams']
    video,audio,sub=streams
    codecs=[s['codec_name'] for s in streams]
    if file.suffix=='.webm':
        assert codecs==['vp9','opus','webvtt']
    else:
        assert codecs==['h264','aac','mov_text']
    assert (video['width'],video['height'],video['pix_fmt'],video['color_space'],
            video['color_range'],audio['sample_rate'])==(W,H,'yuv420p','bt709','tv','48000')
    assert video['color_primaries']==video['color_transfer']=='bt709'
    base,pts=timestamps(file)
    assert all(a<b for a,b in zip(pts,pts[1:]))
    vt=[round(1000*Fraction(base)*p) for p in pts]
    assert max(abs(t-1000*i/FPS) for i,t in enumerate(vt))<3
    data=subprocess.check_output(ENC+['-i',file,'-map','0:a:0','-f','s16le','-'])
    x=np.frombuffer(data,dtype='<i2')/32768.
    assert abs(len(x)-RATE*12)<RATE/24
    anchors=anchor_ms(x)
    text=subprocess.check_output(ENC+['-i',file,'-map','0:s:0','-f','webvtt','-']).decode()
    assert [r for r in text.splitlines() if r and '-->' not in r]==[
        r for r in caption.splitlines() if r and '-->' not in r]
    pairs=re.findall(r'(?:00:)?00:(\d\d\.\d+) --> (?:00:)?00:(\d\d\.\d+)',text)
    assert len(pairs)==3,text
    starts=[round(float(a)*1000) for a,b in pairs]
    assert all(abs(round(float(b)*1000)-starts[j]-3000)<=2 for j,(a,b) in enumerate(pairs))
    # Full luma plane. Locate the bright dot directly on the decoded rail.
    black=[]
    track=[]
    widths=[]
    with subprocess.Popen(ENC+['-i',file,'-map','0:v','-vf','extractplanes=y',
                              '-fps_mode','passthrough','-f','rawvideo','-'],stdout=subprocess.PIPE) as p:
        while buf:=p.stdout.read(W*H):
            y=np.frombuffer(buf,dtype=np.uint8).reshape(H,W)
            if (y<25).mean()>.995:black.append(len(track))
            bright=np.flatnonzero(y[490,65:895]>207)+65
            assert len(bright)>0
            widths.append(len(bright))
            track.append(int(round(float(bright.mean()))))
        assert not p.wait()
    errors=[abs(j-pos(i%96)) for i,j in enumerate(track)]
    assert max(errors)<=2
    frames=[vt[j+int(np.argmax(widths[j:j+N]))] for j in (0,N,2*N)]
    guard(len(track),black,anchors,frames,starts)
    return dict(codecs=codecs,bytes=file.stat().st_size,sha256=h(file),frames=len(track),
                time_base=base,pts=pts,black=black,track=track,track_max_error=max(errors),
                samples=len(x),audio_ms=anchors,video_ms=frames,sub_ms=starts,
                peak=round(float(np.max(np.abs(x))),4))

def receipt(db,rev,artifact):
    # Single-host transaction. The stable identifier is the logical release.
    con=sqlite3.connect(db)
    try:
        with con:
            con.execute('CREATE TABLE IF NOT EXISTS receipts (rev TEXT PRIMARY KEY, digest TEXT NOT NULL)')
            inserted=con.execute('INSERT OR IGNORE INTO receipts VALUES(?,?)',(rev,artifact)).rowcount
            existing=con.execute('SELECT digest FROM receipts WHERE rev=?',(rev,)).fetchone()[0]
            if existing!=artifact:
                raise ValueError('different file under the same release id')
            return inserted
    finally:
        con.close()

def build(out,cache,data,web=False,voices=None):
    out.mkdir()
    cache.mkdir(exist_ok=True)
    save(out/'event.json',data)
    paths=[]
    shots={}
    trace=[]
    checks={}
    for node in TopologicalSorter(GRAPH).static_order():
        action='run'
        if node in READS:
            path,shots[node],hit=render(cache,node,data)
            paths.append(path)
            action='hit' if hit else 'draw'
        elif node=='sound':
            score(out/'beat.wav',voices)
        elif node=='text':
            caption=subtitles(data)
            (out/'run.vtt').write_text(caption,encoding='utf8')
        elif node=='mux':
            targets=[('mp4',18)]+([('webm',29)] if web else [])
            for ext,q in targets:
                encode(paths,out/('run.'+ext),q,out/'beat.wav',out/'run.vtt')
        elif node=='check':
            for ext,_ in targets:
                checks[ext]=check(out/('run.'+ext),caption)
        elif node=='receipt':
            digest=key({k:v['sha256'] for k,v in checks.items()})
            attempts=[receipt(out/'local.db',out.name,digest) for i in range(3)]
        trace.append([node,action])
    result=dict(shots=shots,trace=trace,checks=checks,receipts=attempts,
                event=h(out/'event.json'),sound=h(out/'beat.wav'),captions=h(out/'run.vtt'),
                pipeline=h(Path(__file__)),encoder=subprocess.check_output(['ffmpeg','-version']).decode().splitlines()[0],
                targets=targets,score='cues' if not voices else 'cues + voice',numpy=np.__version__,
                samples=SAMPLES,palette=COLORS,dependencies=GRAPH)
    save(out/'manifest.json',result)
    return result
