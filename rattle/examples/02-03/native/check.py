"""从任意目录调用 rattle-run --proved，核对成功输出与故意失败的证明目标。"""
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def receipt(values):
    keys = 'tea milk empty case blank solo other'.split()
    return '\n'.join(f'{k} = {v}' for k, v in zip(keys, values))


ok_till = 'accepted 255\nfull 255\nsaved 255'
OK = {
    'counter': receipt([2, 0, 0, 1, 2, 1, 0]),
    'miss': receipt([1, 0, 0, 0, 1, 0, 0]),
    'patch': receipt([2, 1, 0, 1, 2, 1, 1]),
    'fold': 'tea\ntea\ntea\nnormalized = 3',
    'cups': ok_till,
    'guard': ok_till,
    'gap': 'accepted 255\naccepted 0\nsaved 0',
    'sweep': '\n'.join(f'{n} -> {n+1}' for n in range(255))+'\n255 -> full',
}
REJECT = {
    'unchecked': r'goal overflow_add-result,.*args.n',
    'forbidden': r'goal (?:println!)?next-requires-clause-space,.*n = 255',
    'reset': r'goal returns-clause-full,.*result ≡ None',
    'stuck': r'goal returns-clause-room,.*result ≡ Some',
}


def run():
    driver = shutil.which("rattle-run")
    if not driver:
        sys.exit("找不到 rattle-run。请按 native/README.md 路线 A 安装并设置 PATH。")
    failures = []
    for case in [*OK, *REJECT]:
        try:
            result = subprocess.run(
                [driver, "--proved", "--threads", "3", str(ROOT / case)],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
            )
        except subprocess.TimeoutExpired:
            failures.append(case)
            print(f"[超时] {case}")
            continue
        details = result.stdout + "\n" + result.stderr
        if case in OK:
            passed = result.returncode == 0 and result.stdout.strip() == OK[case]
            label = "验证通过且输出一致"
        else:
            # 环境故障或普通语法错误不能算作预期的证明失败。
            passed = (result.returncode == 1 and
                      "has goals that its tactic doesn't prove" in details and
                      re.search(REJECT[case], details, re.I) is not None)
            label = "按预期拒绝"
        if passed:
            print(f"[{label}] {case}")
        else:
            failures.append(case)
            print(f"[异常] {case}，退出码 {result.returncode}\n{details.strip()}")
    if failures:
        sys.exit("请检查 " + ", ".join(failures))
    print(f"全部符合预期。{len(OK)} 个程序构建通过（含故意算错的程序），{len(REJECT)} 个反例。")


if __name__ == "__main__":
    run()
