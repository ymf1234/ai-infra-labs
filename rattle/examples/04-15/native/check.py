"""用固定版本的 rattle-run 检查课堂程序，并辨认每个反例失败的原因。"""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
GOAL = "has goals that its tactic doesn't prove"
DROP = "a value that can't be dropped is lost here"
# 字符串是应逐行匹配的输出。元组是编译失败时必须同时出现的诊断。
CASES = {
    "ticket": "seen 7\nseen 7\npaid 7",
    "reuse": ("this value may have been moved", "redeem(ticket)", "the move is at"),
    "lost": (DROP, "let ticket = Ticket"),
    "allowdrop": "seen 7",
    "at": "1",
    "badindex": (GOAL, "goal in_bounds-orders,", "args.i < (length args.orders.now)"),
    "lookup": "found 0\nfound 1\nmissing\nmissing",
    "scan": "9",
    "pick": "max 5\ntie 5\nboxes 254",
    "pickbad": ("grind_qf", "the goal does not follow", "max-ensures-as-written"),
    "even": "2",
    "odd": (GOAL, "goal invariant_of-result,", "Even-invariant-Even-as-written"),
    "stay": (GOAL, "goal returns-clause-step,", "result ≡ self + 2"),
    "tally": "empty 0\ntea 2\nabove 1 2",
    "tallybad": (GOAL, "goal loop-x-preserved,", "count_above.loop-x"),
    "thin": (GOAL, "goal overflow_add-count,", "(loop-x.count + 1) < (address_space target)"),
    "pair": "7 300",
    "unbound": (DROP, "let (keep, unused) = pair"),
    "workers": "free 0 sold 2 visits 2",
    "pause": "pending\nready 7",
    "lanes": "0 255 2 1",
    "shift": (
        "7 + 0 rejected 7\n"
        "7 + 2 accepted 9\n"
        "253 + 2 accepted 255\n"
        "254 + 2 rejected 254\n"
        "255 + 1 rejected 255"
    ),
}


def invoke(driver, folder):
    return subprocess.run(
        [driver, "--proved", "--threads", "3", str(folder)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240,
    )


def check(driver, name, verbose):
    expected = CASES[name]
    result = invoke(driver, ROOT / name)
    text = result.stdout + "\n" + result.stderr
    if isinstance(expected, str):
        ok = result.returncode == 0 and result.stdout.splitlines() == expected.splitlines()
        label = "通过并核对输出"
    else:
        ok = (result.returncode == 1 and not result.stdout.strip()
              and all(key in text for key in expected) and "found 1 error" in text)
        label = "按预期拒绝"
    if verbose or not ok:
        print(f"== {name} ==")
        print(text.strip())
        print(f"exit={result.returncode}")
    print(f"[{label if ok else '异常'}] {name}", flush=True)
    if not ok:
        raise ValueError(f"期望输出或诊断为 {expected!r}")


# 保留 shift 中的计算、契约和显示函数，只把演示用的五次调用换成双层遍历。
SWEEP = """#[unconfined]
fn main() {
    let mut current = 0u8;
    loop {
        let mut n = 0u8;
        loop {
            show(current, n);
            if n == 255 { break; }
            n += 1;
        }
        if current == 255 { break; }
        current += 1;
    }
}
"""


def sweep(driver):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "shift"
        shutil.copytree(ROOT / "shift", folder)
        src = folder / "src/main.rt"
        prefix, sep, _ = src.read_text(encoding="utf-8").partition("#[unconfined]\nfn main()")
        if not sep:
            raise ValueError("未找到 shift 演示入口，请检查本地改动。")
        src.write_text(prefix + SWEEP, encoding="utf-8")
        result = invoke(driver, folder)
    if result.returncode:
        raise ValueError(f"遍历程序退出码 {result.returncode}\n{result.stderr}")
    lines = result.stdout.splitlines()
    if len(lines) != 256 * 256:
        raise ValueError(f"期望 65536 行，实际为 {len(lines)} 行")
    accepted = 0
    for index, line in enumerate(lines):
        current, n = divmod(index, 256)
        if n > 0 and current + n <= 255:
            expected = f"{current} + {n} accepted {current + n}"
            accepted += 1
        else:
            expected = f"{current} + {n} rejected {current}"
        if line != expected:
            raise ValueError(f"第 {index+1} 行，期望 {expected!r}，实际 {line!r}")
    print(f"[逐行相符] shift 共 {len(lines)} 组，接受 {accepted} 组，拒绝 {len(lines)-accepted} 组。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", nargs="*", help="示例目录名，可写多个。留空检查全部。")
    parser.add_argument("--verbose", action="store_true", help="显示输出、错误和退出码")
    parser.add_argument("--sweep", action="store_true", help="另外遍历 shift 的所有字节输入")
    args = parser.parse_args()
    unknown = set(args.cases) - CASES.keys()
    if unknown:
        parser.error(f"未知示例 {sorted(unknown)}。可选 {', '.join(CASES)}")
    driver = shutil.which("rattle-run")
    if not driver:
        sys.exit("未找到 rattle-run，请按 native/README.md 路线 A 配置工具链。")
    names = list(dict.fromkeys(args.cases or CASES))
    errors = []
    # 独立缓存让不同次运行互不影响，退出后由系统临时目录清理。
    with tempfile.TemporaryDirectory() as cache:
        os.environ["XDG_CACHE_HOME"] = cache
        for name in names:
            try:
                check(driver, name, args.verbose)
            except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
                print(f"[检查失败] {name}  {exc}", flush=True)
                errors.append(name)
        if args.sweep:
            try:
                sweep(driver)
            except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
                print(f"[检查失败] shift 遍历  {exc}", flush=True)
                errors.append("shift 遍历")
    if errors:
        sys.exit("请检查 " + ", ".join(errors))
    count = sum(isinstance(CASES[name], str) for name in names)
    print(f"共 {len(names)} 个工程。{count} 个通过并核对输出，{len(names)-count} 个按预期拒绝。")


if __name__ == "__main__":
    main()
