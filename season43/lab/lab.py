"""Inspect a recorded lesson or repeat the experiment in a newly created directory."""
import argparse
from pathlib import Path
from storage43 import ROOT, read, write
import json


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_subparsers(dest="mode",required=True)
    mode.add_parser("show").add_argument("lesson",type=int,choices=range(841,861))
    mode.add_parser("run").add_argument("new_folder",type=Path)
    args = parser.parse_args()
    if args.mode == "show":
        rec = read(ROOT/"results.json")[str(args.lesson)]
    else:
        from distributed43 import run
        folder = args.new_folder.resolve()
        folder.mkdir(exist_ok=False)
        report = run(folder)
        write(folder/"results.json",report)
        rec = report["860"]
    print(json.dumps(rec,ensure_ascii=False,indent=2))


if __name__ == "__main__":
    main()
