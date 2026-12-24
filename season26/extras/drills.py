"""默认合成数据的故障演练。每次重读原案例，所有修改只存在于内存。"""

from venue import load

FAULTS = {
    "budget": "总账超预算一分",
    "regression": "修好第八张，却把第一张带错路",
    "conflict": "九号同一事件出现两个耗时",
    "gap": "告警刚触发就丢失下一分钟的观察",
    "idle": "只按忙碌时间计费，漏了基准版的空闲支出",
    "no-good": "收紧末字时限，导致零合格",
    "trace": "九号并行检查的父跨度断开",
}


def exercise(fault):
    data = load()
    if fault == "budget":
        data["acceptance"]["max_bill_fen"] = 809
    elif fault == "regression":
        for row in data["expanded"]["events"]:
            if row["q"] == 1:
                row["answer"] = "南门"
            elif row["q"] == 8:
                row["answer"] = "东馆"
    elif fault == "conflict":
        event = next(x for x in data["baseline"]["events"] if x["q"] == 9 and x["final"])
        event["elapsed_ms"] += 1
    elif fault == "gap":
        data["monitoring"]["windows"][10].update(total=None, bad=None)
    elif fault == "idle":
        data["baseline"]["bill"]["statement_fen"] = 650
    elif fault == "no-good":
        data["acceptance"]["deadline_ms"] = 1
    elif fault == "trace":
        for span in data["baseline"]["trace"]["spans"]:
            if span["stage"] == "guard":
                span["parent"] = None
    else:
        raise ValueError("未知演练")
    return data
