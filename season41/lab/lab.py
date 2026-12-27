"""Course entry point. Viewing and generation use only the Python standard library."""
from pathlib import Path
import argparse
import json
from data41 import read

ROOT = Path(__file__).resolve().parent


def main():
    p = argparse.ArgumentParser()
    subs = p.add_subparsers(dest="task", required=True)
    show = subs.add_parser("show")
    show.add_argument("lesson", choices=[str(i) for i in range(801,821)])
    train = subs.add_parser("train")
    train.add_argument("directory", type=Path)
    subs.add_parser("check")
    a = p.parse_args()
    if a.task=="show":
        data = read(ROOT/"results.json")[a.lesson]
    elif a.task=="train":
        from training import run
        a.directory.mkdir(exist_ok=False)
        data = run(a.directory)["818"]
    else:
        from checks import verify
        data = verify(ROOT)
    print(json.dumps(data,ensure_ascii=False,indent=2))


if __name__ == "__main__":
    main()
