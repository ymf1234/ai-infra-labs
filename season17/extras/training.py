"""虚构球馆每天一场。第四天清晨训练，第四、五天只用于事后评分。

每张报表拼接了两路独立记录。made 和 seen 分别是预约快照的生成、
首次可读时刻，单位为相对开赛的分钟。label_day 是入场统计可读的夜晚。
同场 version 是递增的整数版号，重发保留最初的值和时间。
"""

from collections import defaultdict
from fractions import Fraction

CUTOFF = -60
FREEZE_DAY = 4
FIELDS = ("day", "version", "booked", "actual", "made", "seen", "label_day")


def _people(n: int) -> int:
    # bool 能与整数相等，必须在比较取值和去重前排除。
    if type(n) is not int or not 0 <= n <= 500:
        raise ValueError("expected an integer headcount in [0, 500]")
    return n


def _check(row: dict) -> None:
    if type(row) is not dict or set(row) != set(FIELDS):
        raise ValueError("fields")
    for name in FIELDS:
        if type(row[name]) is not int:
            raise ValueError(name)
    if not 1 <= row["day"] <= 5 or row["version"] < 1:
        raise ValueError("day or version")
    if row["made"] > row["seen"] or row["label_day"] < row["day"]:
        raise ValueError("time order")
    _people(row["booked"])
    _people(row["actual"])


def prepare(rows: list) -> tuple[list, list, dict]:
    """逐行隔离坏数据。同场同版若有不同正文，整批停止，等待上游裁决。"""
    if type(rows) is not list:
        raise ValueError("expected a list of games")

    history = defaultdict(dict)
    issues = []
    duplicates = 0
    for line, row in enumerate(rows, 1):
        try:
            _check(row)
        except ValueError as exc:
            issues.append({"row": line, "reason": str(exc)})
            continue
        day, version = row["day"], row["version"]
        prior = history[day].get(version)
        if prior is None:
            history[day][version] = row
        elif prior == row:
            duplicates += 1
        else:
            raise ValueError(f"conflict: day {day}, version {version}")

    train, held = [], []
    audit = {
        "rows": len(rows), "quarantined": len(issues), "issues": issues,
        "duplicates": duplicates,
        # 更正数按收齐的不同版本计，包括在相应截止点尚不可用的更正。
        "corrections": sum(len(v) - 1 for v in history.values()),
        "late_features": 0, "late_labels": 0,
        "train_days": [], "held_days": [], "skipped_days": [],
    }
    for day in range(1, 6):
        records = history.get(day, {}).values()
        # 先筛可见性，再选最新快照。直接选最高版会把迟到的三张票带回过去。
        features = [r for r in records if r["seen"] <= CUTOFF]
        training = day < FREEZE_DAY
        labels = [r for r in records if not training or r["label_day"] < FREEZE_DAY]
        audit["late_features"] += len(records) - len(features)
        audit["late_labels"] += len(records) - len(labels)
        if not features or not labels:
            audit["skipped_days"].append(day)
            continue
        feature = max(features, key=lambda r: (r["made"], r["version"]))
        label = max(labels, key=lambda r: r["version"])
        pair = (feature["booked"], label["actual"])
        if training:
            train.append(pair)
            audit["train_days"].append(day)
        else:
            held.append(pair)
            audit["held_days"].append(day)
    return train, held, audit


def _weight(w: Fraction) -> Fraction:
    # 本项目模型只接收零到一的系数。超出时复查模型假设，不悄悄截断。
    if type(w) is not Fraction or not 0 <= w <= 1:
        raise ValueError("expected a Fraction in [0, 1]")
    return w


def fit(train: list) -> Fraction:
    """按预约人数的平方加权，求过原点的最小二乘系数。"""
    if not isinstance(train, (list, tuple)):
        raise ValueError("expected training pairs")
    xy = xx = 0
    for pair in train:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError("expected a (booked, actual) pair")
        x, y = map(_people, pair)
        xy += x * y
        xx += x * x
    if not xx:
        raise ValueError("no positive bookings")
    return _weight(Fraction(xy, xx))


def predict(w: Fraction, booked: int) -> int:
    """对非负有理数加半后向下取整，避免处在半人边界时取偶。"""
    return int(_weight(w) * _people(booked) + Fraction(1, 2))
