"""Optional Chrome + Playwright checks. Uses offline file pages only."""
import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright

def check(path,out):
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True)
        print('Chrome',browser.version)
        for width in (390,1280):
            page=browser.new_page(viewport={'width':width,'height':1000},offline=True)
            errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(path.resolve().as_uri())
            for i,clock in enumerate(['19:30','20:00','20:00','20:00','20:00']):
                page.locator('nav button').nth(i).click()
                assert page.locator('#clock').text_content()==clock
                assert page.locator('#phone').text_content()==('数据可能过期，请现场确认' if i==1 else clock)
                assert page.locator('#voice').text_content()==f'湖畔夜跑，{clock}开跑，星湾公园东门集合。'
                correct=['同步','降级','同步','拦截','同步'][i]
                assert page.locator('#status').text_content().startswith(correct)
                for q,want in [('几时',clock),('取消报名','待现场确认'),('几点开跑',clock)]:
                    page.locator('select').select_option(q)
                    assert page.locator('#answer').text_content()==want
                target='19:30' if i==3 else clock
                frame=page.frame_locator('iframe')
                frame.locator('time').get_by_text(target,exact=True).wait_for(timeout=10000)
                assert frame.locator('img').evaluate('x=>x.complete&&x.naturalWidth===1536')
                assert frame.locator('body').evaluate("x=>x.scrollWidth<=window.innerWidth")
                assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
                clip=page.locator('#clip')
                page.wait_for_function('document.querySelector("video").readyState>=2',timeout=20000)
                assert abs(clip.evaluate('v=>v.duration')-12)<.1
                assert clock in page.locator('#cue').text_content()
                page.locator('#seek').click()
                page.wait_for_function('!document.querySelector("video").seeking')
                assert abs(clip.evaluate('v=>v.currentTime')-5)<.1
                if out and i in (0,2):page.wait_for_timeout(800)
                if out and width==1280 and i in (0,2):
                    clip.screenshot(path=str(out/f'second5-{i}.png'))
                if out and i==2:
                    page.screenshot(path=str(out/f'board-{width}.png'),full_page=True)
                if width==1280 and i in (0,2):
                    clip.evaluate('v=>{v.muted=true;v.currentTime=0;return v.play()}')
                    page.wait_for_function('document.querySelector("video").ended',timeout=35000)
                    assert clip.evaluate('v=>v.getVideoPlaybackQuality().totalVideoFrames')>=280
            assert not errors,errors
            page.close()
            print(width,'5 phases passed',flush=True)
        browser.close()

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('page',nargs='?',type=Path,default=Path(__file__).with_name('demo.html'))
    p.add_argument('--shots',type=Path)
    a=p.parse_args()
    if a.shots:a.shots.mkdir()
    check(a.page,a.shots)
