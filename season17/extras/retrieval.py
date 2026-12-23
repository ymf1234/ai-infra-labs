"""第 331–335 课：按场馆、比赛日和受控中文短语检索规定。"""

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction

_GATES = frozenset({"北门", "南门"})
_TOPICS = frozenset({"停车", "检票", "存包"})
_VOCAB = _GATES.union(_TOPICS)
_FIELDS = {"hall", "rid", "start", "end", "title", "answer"}
_DECLINE = ("拒答", None, None)
_CLARIFY = ("追问", None, None)


def _terms(text: str) -> frozenset[str]:
    # 词表恰好都是双字词。有未知片段就拒绝整句，不能删掉“不能”再回答。
    compact = "".join(text.split())
    words = frozenset(compact[i:i + 2] for i in range(0, len(compact), 2))
    return words if words <= _VOCAB else frozenset()


@dataclass(frozen=True, slots=True)
class _Rule:
    rid: str
    start: int
    end: int
    words: frozenset[str]
    answer: str


def _read(row: dict) -> tuple[str, _Rule]:
    if type(row) is not dict or row.keys() != _FIELDS:
        raise ValueError("规则字段须为 hall, rid, start, end, title, answer")
    for name in ("hall", "rid", "title", "answer"):
        value = row[name]
        if type(value) is not str or not value.strip() or not value.isprintable():
            raise ValueError(f"规则 {name} 须为非空可见字符串")
        if value != value.strip():
            raise ValueError(f"规则 {name} 首尾不能有空白")
    start, end = row["start"], row["end"]
    if type(start) is not int or type(end) is not int or not 1 <= start < end:
        raise ValueError("规则有效期须为正整数且 start < end")
    words = _terms(row["title"])
    if len(words & _GATES) != 1 or len(words & _TOPICS) != 1:
        raise ValueError("标题须包含一个入口和一项已知业务")
    rule = _Rule(row["rid"], start, end, words, row["answer"])
    return row["hall"], rule


class Index:
    """构建一次后可复用。每条规则在 start 当天生效，在 end 当天失效。"""

    def __init__(self, rows: list[dict]):
        if type(rows) is not list:
            raise ValueError("规则须为列表")
        groups = defaultdict(list)
        for row in rows:
            hall, rule = _read(row)
            groups[hall, rule.rid].append(rule)

        postings = defaultdict(list)
        for (hall, rid), history in groups.items():
            # 同馆同号的相邻版本必须连续。不同球馆可以复用编号。
            history.sort(key=lambda rule: rule.start)
            for old, new in zip(history, history[1:]):
                if old.end != new.start:
                    raise ValueError(f"{hall} {rid} 的有效期重叠或有空档")
            for rule in history:
                for word in rule.words:
                    postings[hall, word].append(rule)
        # 只保留不可变记录，不借用调用方的字典或列表。
        self._postings = {key: tuple(items) for key, items in postings.items()}

    def _rank(self, hall: str, day: int, words: frozenset[str]):
        # 先按馆和日期取有效候选。并集去重，不能把跨版本的两个词凑在一起。
        candidates = {
            rule
            for word in words
            for rule in self._postings.get((hall, word), ())
            if rule.start <= day < rule.end
        }
        scores = [(Fraction(len(words & r.words), len(words)), r) for r in candidates]
        return sorted(scores, key=lambda pair: (-pair[0], pair[1].rid))

    def ask(self, hall: str, day: int, text: str) -> tuple:
        """返回（动作，地点，引用）。拒答和追问都不携带地址或引用。"""
        if type(hall) is not str or type(text) is not str:
            raise ValueError("hall 和 text 须为字符串")
        if type(day) is not int or day < 1:
            raise ValueError("day 须为正整数")
        words = _terms(text)
        if not words:
            return _DECLINE
        full = [rule for score, rule in self._rank(hall, day, words) if score == 1]
        if not full:
            return _DECLINE
        # 截榜前查完所有满分答案。即使只有一条规定也不能代猜入口。
        if len(words) < 2 or len({r.answer for r in full}) > 1:
            return _CLARIFY
        best = full[0]
        return "答复", best.answer, (hall, best.rid, best.start)
