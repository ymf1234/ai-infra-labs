"""从任意目录调用 rattle-run --proved，核对成功输出与故意失败的证明目标。"""
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
OK = {
    "hello": "Hello, Rattle!",
    "weak": "0",
    "single": "7",
    "gate": "sold out\nok 0\nok 7\nok 254",
    "many": "ok 5\nreject\nreject\nok 0",
    "borrow": "7",
    "quota": "3\n2",
}
REJECT = {
    "wrong": r"goal returns,.*result = 0",
    "bad_call": r"goal (?:println!)?take-requires,.*left = 0",
    "unsafe_sub": r"goal overflow_sub-result,.*1 ≤ args.left",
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
    print(f"全部符合预期。{len(OK)} 个正例，{len(REJECT)} 个反例。")


if __name__ == "__main__":
    run()
