"""用 rustc 运行课堂三个 .rs 文件，核对固定用例与二元小票。只依赖 Python 3 和 Rust。"""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import shutil
import sys
import os

root = Path(__file__).resolve().parent
if not shutil.which('rustc'):
    sys.exit('请先安装 Rust 工具链并检查 rustc --version。')
print(subprocess.check_output(['rustc','--version'], text=True).strip())
EXPECTED = {
    'counter': (2,0,0,1,2,1,0),
    'miss': (1,0,0,0,1,0,0),
    'patch': (2,1,0,1,2,1,1),
}
# 每一行的 expected 只根据掩码中 1 的个数计算，不再扫描字符串。
checks = """
fn main() {
    let mut rows = 0usize;
    let mut incorrect = 0usize;
    for size in 0..=8usize {
        for bits in 0usize..(1 << size) {
            let mut sample = Vec::new();
            for pos in 0..size {
                sample.push(if bits & (1 << pos) != 0 { "coffee" } else { "tea" });
            }
            let oracle = size - bits.count_ones() as usize;
            if count(&sample, "tea") != oracle {
                if incorrect == 0 {
                    println!("first {:?}, tea should be {}", sample, oracle);
                }
                incorrect += 1;
            }
            rows += 1;
        }
    }
    println!("{} receipts / {} wrong", rows, incorrect);
}
"""
with TemporaryDirectory() as tmp:
    p = Path(tmp)
    exe = p / ('run.exe' if os.name == 'nt' else 'run')
    for label, values in EXPECTED.items():
        source = root / label / 'src' / 'main.rs'
        print('\n' + label)
        def compile_run(file):
            subprocess.run(['rustc','--edition=2021',str(file),'-o',str(exe)],check=True)
            r = subprocess.check_output([str(exe)],text=True).strip()
            print(r)
            return r
        lines = compile_run(source)
        expected = '\n'.join(f'{k} = {v}' for k,v in zip('tea milk empty case blank solo other'.split(),values))
        if lines != expected:
            sys.exit('固定样例与预期不符。')
        test = p / 'test.rs'
        test.write_text(source.read_text(encoding='utf-8').split('fn main()')[0]+checks,encoding='utf-8')
        report = compile_run(test)
        if report != {
           'counter':'511 receipts / 0 wrong',
           'miss':'first ["tea"], tea should be 1\n511 receipts / 255 wrong',
           'patch':'first ["coffee"], tea should be 0\n511 receipts / 255 wrong',
        }[label]:
            sys.exit('二元小票结果与预期不符。')
