"""Optional local check. Headless Chrome plays the film and loads the separate VTT."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import json
import threading
import http.server
from contextlib import contextmanager
from functools import partial
from tempfile import TemporaryDirectory
from shutil import copyfile

@contextmanager
def localhost(directory):
    handler=partial(http.server.SimpleHTTPRequestHandler,directory=str(directory))
    with http.server.ThreadingHTTPServer(('127.0.0.1',0),handler) as httpd:
        thread=threading.Thread(target=httpd.serve_forever,daemon=True)
        thread.start()
        try:yield 'http://127.0.0.1:%d/'%httpd.server_port
        finally:
            httpd.shutdown()
            thread.join()

def play():
    here=Path(__file__).resolve().parent
    with TemporaryDirectory() as temp:
        folder=Path(temp)
        for file in ('run.vtt','run.webm'):copyfile(here/file,folder/file)
        (folder/'index.html').write_text('''<!DOCTYPE html><meta charset="utf-8">
          <video id="film" muted controls src="run.webm">
          <track id="cc" src="run.vtt" kind="subtitles" default srclang="zh"></video>
          <script>
          window.seen=[];
          cc.track.mode='showing';
          cc.track.oncuechange=()=>{ for(const cue of cc.track.activeCues) seen.push(cue.text) }
          </script>''',encoding='utf8')
        with localhost(folder) as address,sync_playwright() as p:
            b=p.chromium.launch(channel='chrome',headless=True)
            try:
                page=b.new_page()
                page.goto(address)
                page.evaluate('film.play()')
                page.wait_for_function('film.ended',timeout=45000)
                result=page.evaluate('''({ended:film.ended, duration:film.duration,
                    width:film.videoWidth,height:film.videoHeight, captions:seen,
                    frames:film.getVideoPlaybackQuality().totalVideoFrames,
                    dropped:film.getVideoPlaybackQuality().droppedVideoFrames})''')
                result['version']=b.version
                assert result['ended'] and abs(result['duration']-12)<.05
                assert len(result['captions'])==3 and '19:30' in result['captions'][1]
                assert result['width']==960 and result['height']==540
                return result
            finally:b.close()

if __name__=='__main__':
    print(json.dumps(play(),ensure_ascii=False,indent=2))
