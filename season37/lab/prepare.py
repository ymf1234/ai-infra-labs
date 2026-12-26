"""只在显式传入 --download 时获取清单固定的六份外部材料。"""
import argparse
import hashlib
from pathlib import Path
import shutil
import tempfile
from urllib.request import urlopen
import lab

REPOS={
    'asr':('csukuangfj/sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01',
           '763e4e5169ede1a08c65ee03b20ee6adb797ad0a'),
    'tts':('csukuangfj/vits-melo-tts-zh_en','a0d5c6a264c0ef92d70d8661d8cc502d79627cd6'),
    'gguf':('Qwen/Qwen2.5-0.5B-Instruct-GGUF','9217f5db79a29953eb74d5343926648285ec7e67')
}

def download(root,group):
    for name,(size,digest) in lab.load(lab.HERE/'manifest.json')[group].items():
        path=root/name
        if path.exists():
            continue
        key=name.split('/')[0] if group=='speech' else 'gguf'
        repo,revision=REPOS[key]
        url=f'https://huggingface.co/{repo}/resolve/{revision}/{path.name}?download=true'
        path.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=path.parent) as temp:
            tmp=Path(temp)/'data.part'
            with urlopen(url,timeout=240) as response, tmp.open('wb') as f:
                shutil.copyfileobj(response,f)
            with tmp.open('rb') as f:
                actual=hashlib.file_digest(f,'sha256').hexdigest()
            if size!=tmp.stat().st_size or actual!=digest:
                raise ValueError('下载不完整或版本不符 '+name)
            tmp.replace(path)
            print('取得',name,flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('speech',type=Path)
    parser.add_argument('gguf',type=Path)
    parser.add_argument('--download',action='store_true')
    args=parser.parse_args()
    print('核心材料',len(lab.verify(lab.HERE,'core')))
    for group,folder in [('speech',args.speech),('gguf',args.gguf)]:
        if args.download:
            download(folder,group)
        print(group,len(lab.verify(folder,group)))
