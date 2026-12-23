"""教材复核。命令行参数是 firstpair/rattle-eats-rust 仓库的本地路径。"""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

if len(sys.argv) != 2:
    sys.exit('请传入原书仓库的本地路径，见 native/README.md。')
book = Path(sys.argv[1]).resolve() / 'examples'
proof = '24e82b583806c68ea74ac941ecfc520565b0177c4fa8bf7edc2d8073eaa7659f'
inputs = {
    'counter/src/main.rs': 'e2401bdc7694bb4531d76e3a3dd88185c7212d292fdd285d16baca950df36509',
    'counter/proofs/Lib.antt': proof,
    'quota/src/lib.rt': '66b798c145ab198131aac6bf1f6f26a806641f229dfccb5085a1949a653f83d4',
    'quota/proofs/Lib.antt': proof,
    'till/src/main.rs': 'd14424f6c06d2d32c02d83363a25c1fa93ef1ad7154eb56012298d3fbd02b6a1',
}
files = {}
for rel, digest in inputs.items():
    payload = (book / rel).read_bytes()
    if hashlib.sha256(payload).hexdigest() != digest:
        sys.exit(rel + ' 与本课固定的首版不一致，请检查版本或换行符。')
    files[rel] = payload
print('教材的 5 个文件摘要相符。')
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    def put(rel, data):
        path = tmp / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    put('original/src/main.rs', files['counter/src/main.rs'])
    put('original/proofs/Lib.antt', files['counter/proofs/Lib.antt'])
    put('originalmix/src/main.rs', b'mod quota;\n' + files['till/src/main.rs'])
    put('originalmix/src/quota.rt', files['quota/src/lib.rt'])
    put('originalmix/proofs/Lib.antt', files['quota/proofs/Lib.antt'])
    if shutil.which('rustc'):
        subprocess.run(['rustc','--edition=2021',str(tmp / 'original/src/main.rs'),'-o',str(tmp / 'counter')],check=True)
        if subprocess.check_output([str(tmp / 'counter')], text=True).strip() != 'tea: 2\nmilk: 0':
            sys.exit('Rust 的计数结果与原书不符。')
        print('rustc 原书对照输出相同。')
    if not shutil.which('rattle-run'):
        sys.exit('缺少 rattle-run，尚未验证 Rattle。请按 native/README.md 配置。')
    for name, expected in [('original','tea: 2\nmilk: 0'), ('originalmix','accepted 255\nfull')]:
        print('运行',name,flush=True)
        got = subprocess.check_output(['rattle-run','--proved','--threads','3',str(tmp / name)], text=True)
        print(got.strip())
        if got.strip() != expected:
            sys.exit('请核对此版的标准输出。')
