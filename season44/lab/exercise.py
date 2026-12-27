"""Replay lesson 880 through the real local HTTP routes, then close the server."""
import json
from threading import Thread
from urllib.request import ProxyHandler, Request, build_opener
from urllib.error import HTTPError
from service import server, EVENT, SIZES


def run():
    with server() as app:
        client = build_opener(ProxyHandler({}))
        address = f"http://127.0.0.1:{app.server_port}"
        worker = Thread(target=app.serve_forever,kwargs={"poll_interval":.02})
        worker.start()

        def call(path, body=None, expected=200):
            data = None if body is None else json.dumps(body).encode()
            req = Request(address+path,data=data,headers={"Content-Type":"application/json"})
            try:
                response = client.open(req,timeout=20)
            except HTTPError as e:
                response = e
            with response:
                text = response.read().decode()
                if response.code != expected:
                    raise RuntimeError((path,expected,response.code))
                return json.loads(text) if response.headers.get_content_type()=="application/json" else text

        try:
            for key in "ABC":
                assert call("/jobs",dict(key=key))["state"]=="queued"
            new = dict(key="D",time="20:00")
            call("/jobs",new,429)
            call("/jobs/A/wide",expected=409)
            assert call("/step",{})["done"]==1
            assert call("/step",{})["done"]==2
            assert call("/cancel",dict(key="A"))["state"]=="cancelling"
            assert call("/jobs/A")["done"]==2
            assert call("/step",{})["state"]=="cancelled"
            assert call("/jobs",new)["state"]=="queued"
            for index in range(24):
                row = call("/step",{})
                assert row["key"]=="BCD"[index//8] and row["done"]==index%8+1
            assert call("/step",{}) is None
            for shape in SIZES:
                call("/jobs/A/"+shape,expected=409)
            delivered = {}
            for key in "BCD":
                time = "20:00" if key=="D" else "19:30"
                for shape in SIZES:
                    path = "/jobs/"+key+"/"+shape
                    doc = call(path)
                    for field in ("title","place","distance","date"):
                        assert EVENT[field] in doc
                    assert f'<time>{time}</time>' in doc
                    assert ("19:30" if key=="D" else "20:00") not in doc
                    assert "data:image/png;base64," in doc
                    assert "AI 生成底图" in doc and f'<main class="{shape}">' in doc
                    delivered[path]=time
            return dict(first_codes=[200,200,200,429],cancelled_steps=call("/jobs/A")["done"],
                        A_download_status=409,verified_pages=delivered)
        finally:
            app.shutdown()
            worker.join()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so that assertions are active")
    print(json.dumps(run(),ensure_ascii=False,indent=2))
