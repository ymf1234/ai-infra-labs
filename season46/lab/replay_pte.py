"""Check the supplied artifacts in a fresh process, without exporting a new model."""
from pathlib import Path
from hashlib import sha256
import json
from assistant46 import CASES, WEIGHTS, EVENT, choose, encode, score

ROOT = Path(__file__).resolve().parent

def checked(root=ROOT):
    report = json.loads((root / "host-export.json").read_text(encoding="utf-8"))
    found = []
    for name in ("lake.pte", "portable.pte"):
        path = root / name
        row = report["artifacts"][name]
        data = path.read_bytes()
        if len(data) != row["bytes"] or sha256(data).hexdigest() != row["sha256"]:
            raise ValueError(f"{name} does not match host-export.json")
        found.append(path)
    return found

def main():
    paths = checked()
    import torch
    from executorch.runtime import Runtime
    torch.set_num_threads(1)
    for path in paths:
        program = Runtime.get().load_program(str(path))
        method = program.load_method("forward")
        answers = refusals = 0
        for question, expected in CASES:
            features = encode(question)
            x = torch.tensor([features], dtype=torch.float32)
            y, = method.execute([x])
            reference = torch.tensor([score(features, WEIGHTS)], dtype=torch.float32)
            torch.testing.assert_close(y, reference)
            key = choose(y[0].tolist())
            observed = EVENT[key] if key else None
            if observed != expected:
                raise ValueError(f"{path.name} failed: {question}")
            if key:
                answers += 1
            else:
                refusals += 1
        if (answers, refusals) != (12, 4):
            raise ValueError("Unexpected case counts")
        print(path.name, answers, "answers,", refusals, "refusals, all matched")

if __name__ == "__main__":
    main()
