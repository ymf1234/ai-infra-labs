"""Download only the five pinned public files or verify an existing local copy."""
import argparse
import hashlib
from pathlib import Path
from urllib.request import urlopen
from shutil import copyfileobj

BASE = Path(__file__).resolve().parent
SOURCES = {
    'asr': ('sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01',
            '763e4e5169ede1a08c65ee03b20ee6adb797ad0a'),
    'tts': ('vits-melo-tts-zh_en', 'a0d5c6a264c0ef92d70d8661d8cc502d79627cd6'),
}


def ready(root, fetch=False):
    rows = (BASE/'models.sha256').read_text(encoding='ascii').splitlines()
    for row in rows:
        expected, rel = row.split()
        family, name = rel.split('/')
        repo, revision = SOURCES[family]
        url = f'https://huggingface.co/csukuangfj/{repo}/resolve/{revision}/{name}?download=true'
        destination = root/rel
        if fetch and not destination.exists():
            destination.parent.mkdir(parents=True,exist_ok=True)
            tmp = destination.with_suffix(destination.suffix+'.part')
            with urlopen(url,timeout=180) as inp, tmp.open('wb') as out:
                copyfileobj(inp,out)
            if hashlib.sha256(tmp.read_bytes()).hexdigest() != expected:
                raise ValueError(f'Unexpected response for {rel}')
            tmp.rename(destination)
        if not destination.is_file():
            raise FileNotFoundError(f'Missing {rel}. Download from {url}')
        if hashlib.sha256(destination.read_bytes()).hexdigest() != expected:
            raise ValueError(f'Unexpected file in {rel}. Check model revision.')
        print('OK',rel)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--download',action='store_true',help='Use the network for missing files')
    args=parser.parse_args()
    ready(args.directory,args.download)
