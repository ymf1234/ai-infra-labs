"""对照实验。保留逐帧记录，所有统计只对应本片。"""
import numpy as np
from media import (Path,HERE,BPF,W,H,N,RATE,ENC,FILTER,json,h,key,save,score,
                   timestamps,subprocess,encode,receipt,guard,build,draw,pos,SAMPLES,COLORS)
from temporal import trial

def rate_distortion(out,raw):
    # Both references go through the same RGB-to-YUV conversion.
    rows=[]
    for crf in [18,34]:
        file=out/f'crf{crf}.mp4'
        encode([raw],file,crf)
        data=subprocess.check_output(ENC+['-i',file,'-vf','extractplanes=y','-f','rawvideo','-'])
        ref=subprocess.check_output(ENC+['-f','rawvideo','-s','960x540','-pix_fmt','rgb24','-i',raw,
                                         '-vf',FILTER+',extractplanes=y','-f','rawvideo','-'])
        assert len(data)==len(ref)==N*W*H
        err=0
        for start in range(0,len(data),W*H):
            x,y=[np.frombuffer(a,dtype=np.uint8,offset=start,count=W*H).astype(np.int32) for a in (data,ref)]
            err+=int(np.sum((x-y)**2,dtype=np.int64))
        rows.append(dict(crf=crf,bytes=file.stat().st_size,sse=err,frames=N,
                         mse=round(err/len(data),6),psnr=round(float(10*np.log10(255**2*len(data)/err)),3)))
    return rows

def vfr(out):
    target=out/'gaps.mkv'
    # 25 Hz input, remove the third sample without closing the gap.
    subprocess.run(ENC+['-f','lavfi','-i','testsrc2=s=96x54:r=25:d=0.24',
                    '-vf',"select='not(eq(n,2))'",'-fps_mode','passthrough','-c:v','ffv1',target],check=True)
    base,pts=timestamps(target)
    assert (base,pts)==('1/1000',[0,40,120,160,200])
    return dict(base=base,pts=pts)

def movement(web):
    data=subprocess.check_output(ENC+['-i',web,'-an','-vf','extractplanes=y,crop=960:1:0:490',
                                      '-f','rawvideo','-'])
    rail=np.frombuffer(data,dtype=np.uint8).reshape(-1,W).astype(int)
    def mad(a,b):return round(float(np.abs(a-b).mean()),3)
    a,b=rail[47],rail[48]
    first=a[469:480]
    aligned=b[481:492]
    same=b[469:480]
    flashed=aligned-65
    return dict(previous=first.tolist(),same=same.tolist(),compensated=aligned.tolist(),
                raw_mad=mad(first,same),aligned_mad=mad(first,aligned),injected_mad=mad(first,flashed))

def splice(raw,inputs):
    # Two independently rendered windows, 8 shared frames.
    duplicate=0
    with raw.open('rb') as source:
        for k in (range(52),range(44,96)):
            for i in k:
                source.seek(BPF*i)
                assert source.read(BPF)==draw('B',i,inputs).tobytes()
                duplicate+=1
    return dict(rendered=duplicate,overlap=8,retained=N,all_equal=True)

def snapshot(out,prior,current):
    m=current['checks']['webm']
    mp=current['checks']['mp4']
    raw=out/'cache'/(current['shots']['B']['key']+'.rgb')
    counts=[]
    oldraw=out/'cache'/(prior['shots']['B']['key']+'.rgb')
    with raw.open('rb') as f,oldraw.open('rb') as g:
        for i in range(N):
            a,b=[np.frombuffer(s.read(BPF),dtype=np.uint8).reshape(-1,3) for s in (f,g)]
            counts.append(int(np.sum(np.any(a!=b,axis=1))))
    delta=[k for k in 'ABC' if prior['shots'][k]['sha256']!=current['shots'][k]['sha256']]
    assert delta==['B'] and min(counts)>0
    before=prior['shots']['B']['spec']['inputs']['time']
    after=current['shots']['B']['spec']['inputs']['time']
    assert before!=after and before not in (out/'new/run.vtt').read_text()
    assert prior['sound']==current['sound'] and current['receipts']==[1,0,0]
    errors=[]
    for n,black,t in [(287,[],500),(288,[108],500),(288,[],640)]:
        try:guard(n,black,[t,4500,8500],[500,4500,8500],[500,4500,8500])
        except ValueError as e:errors.append(str(e))
    assert len(errors)==3
    old=m['track'][:96]
    bad=old.copy()
    bad[48]+=90
    def jumps(a):return [i for i in range(1,len(a)) if abs(a[i]-a[i-1])>20]
    assert jumps(bad)==[48,49] and not jumps(old)
    order=current['trace']
    return {
       '881':dict(facts=json.loads((out/'new/event.json').read_bytes()),shots={k:v['spec']['inputs'] for k,v in current['shots'].items()}),
       '882':dict(fps=24,frames=m['frames'],per_shot=N,rgb_bytes_per_frame=BPF,raw_bytes=BPF*288),
       '883':trial(),
       '884':dict(camera='3.4 场景单位每秒',focal_pixels=370,rail_bounds=[80,880],track_sample=old[:16]),
       '885':dict(planned=[pos(i) for i in (0,47,48,95)],observed=[old[i] for i in (0,47,48,95)]),
       '886':dict(max_position_error=m['track_max_error'],example='白点轨迹，未测真人身份',tracked=len(m['track'])),
       '887':dict(points=SAMPLES,RGB=COLORS,ref_sha256=h(HERE/'lake.png')),
       '888':movement(out/'new/run.webm'),
       '889':splice(raw,current['shots']['B']['spec']['inputs']),
       '890':dict(measured=old[46:51],baseline=jumps(old),injected=bad[46:51],flags=jumps(bad)),
       '891':dict(gap_fixture=vfr(out),time_base=m['time_base'],pts=m['pts'][:9],mp4_base=mp['time_base'],mp4_pts=mp['pts'][:9]),
       '892':dict(width=W,height=H,pix_fmt='yuv420p',matrix='bt709',range='tv',verified=['mp4','webm']),
       '893':dict(audio=m['audio_ms'],caption=m['sub_ms'],video=m['video_ms'],unit='ms',source=current['score'],sample_rate=RATE),
       '894':dict(codec='libx264',preset='veryfast',luma_peak=255,rows=rate_distortion(out,raw)),
       '895':dict(graph=current['dependencies'],order=order),
       '896':dict(key=current['shots']['B']['key'],raw_sha256=h(raw),pillow=current['shots']['B']['spec']['pillow'],ffmpeg=current['encoder']),
       '897':dict(changed=delta,new=order[:3],pixels_changed=[min(counts),max(counts)],sound_identical=True),
       '898':dict(local_sqlite_insertions=current['receipts'],remote=False),
       '899':dict(guards=errors,tracks=m['codecs'],frames=m['frames'],black=m['black'],mp4_samples=mp['samples'],webm_samples=m['samples']),
       '900':dict(before=before,after=after,redrawn=delta,webm=m['sha256'],mp4=mp['sha256'],bytes=m['bytes'])
    }

def replay(out):
    out.mkdir()
    final=json.loads((HERE/'event.json').read_text())
    old=build(out/'old',out/'cache',dict(final,time='19:00'))
    new=build(out/'new',out/'cache',final,web=True)
    assert [r[1] for r in new['trace'][:3]]==['hit','draw','hit']
    save(out/'results.json',snapshot(out,old,new))
