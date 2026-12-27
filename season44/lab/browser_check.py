"""Optional browser verification. Screenshots are taken directly by Chrome."""
from playwright.sync_api import sync_playwright
from pathlib import Path
import json
from service import ROOT, EVENT, SIZES

def check(out):
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel='chrome', headless=True)
        print('Chrome', browser.version)
        for layout, size in SIZES.items():
            page = browser.new_page(viewport=dict(zip(['width','height'],size)), device_scale_factor=1)
            page.goto((ROOT/f'{layout}.html').as_uri())
            page.evaluate("document.fonts.ready")
            assert page.locator("img").evaluate("e=>e.complete && e.naturalWidth==1536")
            for key,tag in [('title','h1'),('date','span'),('place','b'),('time','time'),('distance','header')]:
                assert EVENT[key] in page.locator(tag).text_content()
            for width in (size[0],390):
                page.set_viewport_size(dict(width=width,height=size[1]))
                rects = page.evaluate("""() => [...document.querySelectorAll('main,header,h1,footer,aside')].map(e=>{
                    const r=e.getBoundingClientRect()
                    return [r.left,r.top,r.right,r.bottom]})""")
                m = rects[0]
                for i,(x,y,a,b) in enumerate(rects[1:],1):
                    assert m[0]<=x<a<=m[2] and m[1]<=y<b<=m[3]
                    assert all(a<=X or A<=x or b<=Y or B<=y for X,Y,A,B in rects[i+1:])
                if width==size[0]:
                    assert m==[0,0,*size]
                    page.locator("main").screenshot(path=str(out/f"{layout}.png"))
                    print(layout, rects)
            page.close()
        browser.close()

if __name__ == '__main__':
    import sys
    check(Path(sys.argv[1]))
