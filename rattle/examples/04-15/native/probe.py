"""在临时副本中故意破坏证明、规格或实现，并逐一验证编译器的诊断。"""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parent
# 每项记录要改动的工程、源码、原文、替换内容以及预期的诊断片段。
CHANGES = [
    ("scan", "specs/Lib.antt", "scan-eq tail (start + cup)", "scan-eq tail start",
     ("`omega`: the goal does not follow", "scan-eq tail start")),
    ("pick", "proofs/Lib.antt", "inl smaller ↦ grind_qf", "inl smaller ↦ ?",
     ("this hole needs", "larger known.args.x known.args.y")),
    ("lanes", "src/main.rt", "[ 0, 255, 2, 1 ]", "[ 255, 255, 2, 1 ]",
     ("`255` (expected)", "`0` (found)", "next_four-ensures-as-written")),
    ("shift", "src/main.rt", "n > 255 - current", "n >= 255 - current",
     ("goal returns-clause-accept,", "result ≡ (true, current + n)")),
]


def trial(driver, change):
    name, path, before, after, expected = change
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / name
        shutil.copytree(ROOT / name, folder)
        file = folder / path
        source = file.read_text(encoding="utf-8")
        if source.count(before) != 1:
            raise ValueError(f"请先检查 {name}/{path} 是否已被修改。")
        file.write_text(source.replace(before, after), encoding="utf-8")
        result = subprocess.run(
            [driver, "--proved", "--threads", "3", str(folder)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240,
            env={**os.environ, "XDG_CACHE_HOME": tmp},
        )
        text = (result.stdout + result.stderr).strip().replace(str(folder), name)
    print(f"== {name}/{path} ==")
    print(f"{before}  →  {after}")
    print(text)
    print(f"exit={result.returncode}\n", flush=True)
    if (result.returncode != 1 or result.stdout.strip() or "found 1 error" not in text
            or not all(key in text for key in expected)):
        raise ValueError(f"{name} 没有按预期拒绝。预期诊断包含 {expected!r}")


def main():
    driver = shutil.which("rattle-run")
    if not driver:
        raise SystemExit("请先按 native/README.md 配置 rattle-run。")
    for change in CHANGES:
        trial(driver, change)
    print(f"临时改动的 {len(CHANGES)} 个副本均按预期拒绝。")


if __name__ == "__main__":
    main()
