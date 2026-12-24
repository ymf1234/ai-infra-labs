"""课程的两个模拟模型服务。字段和计量特意不同于线上接口。"""
from dataclasses import dataclass
from threading import Lock

from net import call


@dataclass(frozen=True)
class Model:
    name: str
    version: str
    input_price: int
    output_price: int
    vision: bool
    window: int
    max_new: int
    duration_ms: int

    def price(self, inputs, outputs):
        return inputs * self.input_price + outputs * self.output_price


FAST = Model("快", "fast-v1", 1, 4, False, 32, 8, 10)
DEEP = Model("精", "deep-v1", 2, 2, True, 64, 16, 20)
REGISTRY = {"guide": (FAST, DEEP), "detail": (DEEP,)}
FAULTS = ("ok", "busy", "timeout", "missing", "partial", "malformed", "invalid")


def units(text, image):
    return len(text) + (4 if image else 0)


class Backend:
    """每次调用消费脚本中的下一个事件。耗时是数据，避免靠 sleep 判定教学结果。"""

    def __init__(self, model, events=()):
        if any(x not in FAULTS for x in events):
            raise ValueError("未知模拟事件")
        self.model = model
        self.events = list(events)
        self.calls = 0
        self.lock = Lock()

    def __call__(self, method, path, data):
        if method != "POST" or path != "/generate":
            return 404, {"state": "unknown_path"}
        try:
            if self.model == FAST:
                text, cap, image = data["prompt"], data["limit"], None
            else:
                text, cap, image = data["messages"][0]["content"], data["max"], data["map"]
            if not (type(text) is str and text.strip() and type(cap) is int
                    and 1 <= cap <= self.model.max_new and image in (None, "east-map")
                    and units(text, image) + cap <= self.model.window):
                raise ValueError("模拟服务参数不合格")
        except (ValueError, KeyError, TypeError, IndexError):
            return 400, {"state": "invalid"}
        with self.lock:
            self.calls += 1
            event = self.events.pop(0) if self.events else "ok"
        inputs = units(text, image)
        if event == "busy":
            return 503, {"state": "busy", "usage": [inputs, 0]}
        if event == "invalid":
            return 400, {"state": "invalid", "usage": [0, 0]}
        if event == "timeout":
            return 504, {"state": "timeout"}
        if event == "malformed":
            return 200, {"answer": "", "usage": [-1, True]}
        full = {"南门在哪": "右侧", "北门在哪": "左侧"}.get(text, "未知")
        if image and text == "绿区在哪":
            full = "东侧"
        answer = full[:1 if event == "partial" else cap]
        status = "ok" if answer == full else "partial"
        result = {"state": status, "version": self.model.version}
        if self.model == FAST:
            result["answer"] = answer
        else:
            result["result"] = {"content": answer}
        if event != "missing":
            result["usage"] = [inputs, len(answer)]
        return 200, result


def invoke(model, port, req):
    """统一出站参数，并在模型响应进入结算前验证结构。"""
    if model == FAST:
        data = {"prompt": req["text"], "limit": req["cap"]}
    else:
        data = {"messages": [{"role": "user", "content": req["text"]}],
                "max": req["cap"], "map": req["image"]}
    status, result, _ = call(port, "/generate", data)
    state = result["state"]
    if (status, state) not in {(200, "ok"), (200, "partial"), (400, "invalid"),
                               (503, "busy"), (504, "timeout")}:
        raise ValueError("未知回执")
    text = ""
    if status == 200:
        if result["version"] != model.version:
            raise ValueError("版本漂移")
        text = result["answer"] if model == FAST else result["result"]["content"]
        if type(text) is not str or not text.strip() or len(text) > req["cap"]:
            raise ValueError("正文异常")
    usage = result.get("usage")
    if usage is not None:
        if (type(usage) is not list or len(usage) != 2
                or any(type(x) is not int or x < 0 for x in usage)
                or usage[0] != (0 if state == "invalid" else units(req["text"], req["image"]))
                or usage[1] != len(text)):
            raise ValueError("无法核对用量")
    return state, text, usage
