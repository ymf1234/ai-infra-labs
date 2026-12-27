"""Compare repeated runs both as files and as decoded media."""
import hashlib, json, subprocess,sys
from pathlib import Path

def digest(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def decoded(path):
    output=['ffmpeg','-nostdin','-v','error','-xerror','-i',path]
    raw=subprocess.check_output(output+['-map','0:v','-map','0:a','-c:v','rawvideo',
        '-c:a','pcm_s16le','-fps_mode','passthrough','-f','streamhash','-hash','sha256','-'])
    sub=subprocess.check_output(output+['-map','0:s','-f','webvtt','-'])
    stamps=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v',
        '-of','json','-show_entries','stream=time_base:frame=pts',path]))
    return dict(audio_video=raw.decode().splitlines(),subtitles=hashlib.sha256(sub).hexdigest(),
                timestamps=hashlib.sha256(json.dumps(stamps,sort_keys=True).encode()).hexdigest())

def compare(left,right):
    a,b=decoded(left),decoded(right)
    report=dict(files=[digest(left),digest(right)],decoded_match=a==b,reference=a)
    if a!=b:report['other']=b
    return report

if __name__=='__main__':
    r=compare(Path(__file__).with_name('run.webm'),Path(sys.argv[1]))
    print(json.dumps(r,indent=2))
    if not r['decoded_match']:raise SystemExit(1)
