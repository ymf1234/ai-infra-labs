"""快递站题单和仅连接本机回环地址的客户端。"""
import contextlib
import http.client
import json
import time

SYSTEM = "你是快递站值班员。只输出指定订单的取件码，保留开头的零，不要解释。"
DATA = [("甲", "0317"), ("乙", "7264"), ("丙", "8005"), ("丁", "0319")]

def tasks():
    for i, (order, answer) in enumerate(DATA):
        for prefix, count in (("S", 0), ("L", 12)):
            extra = "".join(f"旧单{j}已取走，无须办理。\n" for j in range(count))
            notice = "，".join(f"{k}单{v}" for k,v in DATA)
            user = f"{extra}今日取件码：{notice}。请给出{order}单取件码。"
            prompt = f"<|im_start|>system\n{SYSTEM}<|im_end|>\n<|im_start|>user\n{user}<|im_end|>\n<|im_start|>assistant\n"
            yield dict(id=f"{prefix}{i+1}", user=user, prompt=prompt, expected=answer)

def ms(start):
    return round((time.monotonic() - start) * 1000, 3)

@contextlib.contextmanager
def request(port, path, payload=None, timeout=60):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=timeout)
    try:
        body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode()
        conn.request('GET' if body is None else 'POST', path, body, {'Content-Type': 'application/json'})
        with conn.getresponse() as response:
            if response.status != 200:
                raise RuntimeError(f"{path} HTTP {response.status} {response.read(320)!r}")
            yield response
    finally:
        conn.close()

def api(*args):
    with request(*args) as r:
        return json.load(r)

def read_stream(lines, start, cutoff=0):
    chunks, done, reason = [], False, None
    for line in lines:
        if not line.startswith(b'data:'):
            continue
        data = line[5:].strip()
        if data == b'[DONE]':
            done = True
            break
        event = json.loads(data)
        if event.get('error'):
            raise RuntimeError(event['error'])
        for item in event.get('choices', []):
            reason = item.get('finish_reason') or reason
            if item.get('text'):
                chunks.append([ms(start),item['text']])
        if cutoff and len(chunks) >= cutoff:
            break
    if not chunks or (not cutoff and (not done or not reason)):
        raise RuntimeError("无内容或流提前结束")
    return dict(chunks=chunks, done=done, reason=reason, text=''.join(t for _,t in chunks),
                first_content_ms=chunks[0][0], total_ms=ms(start))

def stream(port, model, prompt, cutoff=0):
    start=time.monotonic()
    with request(port, '/v1/completions', dict(model=model, prompt=prompt, temperature=0,
                                              top_p=1.0, max_tokens=16, stream=True)) as r:
        return read_stream(r, start, cutoff)
