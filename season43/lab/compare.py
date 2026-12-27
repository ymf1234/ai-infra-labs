"""Compare a fresh run with the recorded experiment using only the standard library."""
import argparse
import json
import math
from pathlib import Path
from storage43 import ROOT, read, require, inputs


def compare(current):
    original = read(ROOT/"results.json")
    require(set(current) == set(original), "lesson coverage")
    require(current["860"]["input_sha256"] == inputs(), "input bundle")
    for lesson in ("841","842","844","846","849","850","851","852","856","857","859"):
        require(current[lesson] == original[lesson], "changed evidence: "+lesson)
    for lesson, keys in (("843",["opens","byte_equal","sha256"]),
                         ("847",["chunks","tensors"]),
                         ("853",["adam_step","next_lr"]),
                         ("854",["cursor","prefix","source","target","ordered_equal"]),
                         ("855",["batch","valid","local_valid_before","local_valid_after","tolerance"]),
                         ("858",["last_completed","replayed_steps"]),
                         ("860",["recovered_step","compared_step","weights_sha256","passed"])):
        for key in keys:
            require(current[lesson][key] == original[lesson][key], lesson+" "+key)
    obs = current["855"]
    tol = obs["tolerance"]
    require(abs(obs["reference_loss"]-obs["resumed_loss"]) == obs["loss_abs"], "loss record")
    require(abs(obs["reference_loss"]-original["855"]["reference_loss"]) <= tol, "reference loss")
    require(set(obs["max_abs"]) == set(original["855"]["max_abs"]), "metrics")
    require(all(0 <= e <= tol for e in [obs["loss_abs"],*obs["max_abs"].values()]), "numeric drift")
    bad = current["860"]["controls"]
    require(set(bad) == set(original["860"]["controls"]), "controls")
    require(all(math.isfinite(e["delta_error"]) and e["delta_error"] > tol for e in bad.values()),
            "negative control missed")
    require(current["860"]["max_update_error"] == obs["max_abs"]["delta"], "update record")
    require(all(0 < t < u for t,u in zip(current["858"]["selection_to_loaded_ns"],
                                          current["858"]["selection_through_update_ns"])),
            "timing boundaries")
    return dict(passed=True, max_update_error=obs["max_abs"]["delta"],
                caught=sorted(bad), observations_only=["times","serialized sizes","host"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("report", type=Path)
    data = read(cli.parse_args().report)
    print(json.dumps(compare(data),ensure_ascii=False,indent=2))
