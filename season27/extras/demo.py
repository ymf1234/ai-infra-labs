"""在临时库中完整演练，退出即清理。运行 python demo.py。"""

from tempfile import TemporaryDirectory
from pathlib import Path
from contextlib import closing
from counter import Store, allocate

EXPECTED = {
    "东店": [("一号", "v1", 9, 11), ("二号", "base", 11, 13)],
    "西店": [("一号", "v1", 7, 9)],
}


def check(ok, why):
    if not ok:
        raise ValueError(why)


def main(path):
    with closing(Store(path / "shops.db")) as svc:
        for shop, y in [("东店", 8), ("西店", 6)]:
            svc.register(shop, 2)
            svc.train(shop, "v1", [(10, y), (20, 2 * y)])
            svc.deploy(shop, "v1")
            svc.submit(shop, "一号", 11)
        old = svc.claim(0)
        west = svc.claim(1)
        check(old.shop == "东店" and west.shop == "西店", "轮转顺序错误")
        check(svc.finish(west, 2), "西店提交失败")
        print("西店已完成，东店工人中断。")
        svc.deploy("东店", "base")
        check(svc.submit("东店", "一号", 11) == "v1", "老单绑定被回滚改变")
        print("东店切回基础版，重试一号工单仍绑定 v1。")
        new = svc.claim(5)
        check(new.epoch == old.epoch + 1, "代次没有推进")
        check(not svc.finish(old, 6), "旧工人仍然可写")
        check(svc.finish(new, 6), "接手者写入失败")
        print("东店已接管，旧工人的回写被拒。")
        first = svc.deliver(lose_ack=True)
        check(first == ("西店", "一号") and first == svc.deliver(), "确认丢失后没有重投同一张")
        print("首张回执模拟丢失确认。重投命中同一张回执。")
        svc.snapshot(path / "copy.db")
        with closing(Store.restore(path / "copy.db")) as restored:
            # 两份库独立排空。逐店核对外部期望，不把两份表相加。
            for db in [svc, restored]:
                db.submit("东店", "二号", 11)
                t = db.claim(7)
                check(t.version == "base", "新单未使用回滚后的版本")
                check(db.finish(t, 8), "二号写入失败")
                while db.deliver():
                    pass
                check(db.check_delivery() == (3, 33), "合计不符")
                for shop, expected in EXPECTED.items():
                    check(db.report(shop) == expected, shop + "逐单核验失败")
            counts = {}
            for shop in EXPECTED:
                rows = svc.report(shop)
                counts[shop] = len(rows)
                print(shop, rows)
            split = allocate(10, counts)
            check(split == {"东店": 7, "西店": 3}, "按实际完成数分摊不符")
            print("验收通过，3 笔共 33 计费单位。另有 10 单位共享成本。")
            print("按完成工单数分摊", split)


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        main(Path(directory))
