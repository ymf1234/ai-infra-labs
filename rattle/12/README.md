# Rattle 12 · 两把锁与两张回执

[第 12 课互动课堂](https://ymf1234.github.io/ai-infra-labs/rattle/12/) · [B 站 P12](https://www.bilibili.com/video/BV1GbUDzKEBA/?p=12) · [在 Colab 运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/rattle/12/lab/12.ipynb) · [下载实验代码](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/practice.zip)

[全 15 课](https://ymf1234.github.io/ai-infra-labs/rattle/) · [字幕](12.srt)

两位店员同时出餐，怎样避免互相等下去？亲手排一次拿锁顺序，再轮询两个独立的异步任务。


## 1　两杯库存，两个店员　00:00

[指南 §1.5.6](https://firstpair.org/read/rattle-guide/#threads)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#threads)

吧台只剩两杯，两名店员各接一单，最后库存为零，售出两杯。还有一个数是进入服务流程的次数。它也等于二，就能拿来代替销量吗？

把初始库存改成一，第二个人即使没有拿到货，也会走到访问计数那一行。读并发程序，先把每个数到底在数什么说清楚。

`free 0   sold 2` → `visits 2` → `stock = 1` → `visits ≠ sold`

用三列记下`库存、销量、访问`。只有两笔都成交才走出 `(2,0,0) → (1,1,1) → (0,2,2)`。若只剩一杯，后一个调用仍会把访问次数从 1 改为 2。


**随堂练习 1**　初始库存一杯，两个调用都执行完毕，卖出与访问各是多少？

- A　卖出一杯，访问两次
- B　都为一
- C　都为二

<details><summary>查看答案</summary>

A　访问计数的更新写在成交条件外面。

</details>

## 2　拿到两把钥匙再改数　00:25

[指南 §1.5.6](https://firstpair.org/read/rattle-guide/#threads)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#threads)

店员先锁住库存，得到一个守卫。守卫还在手里，另一人就得等。接下来再锁住销量，拿齐两把锁才查看能否成交。

检查第一条。库存大于零，扣一才不会下溢。再看销量是否还有空间。两条都成立，才让两个数一起变化。

`stock.lock()` → `sold.lock()` → `left > 0` → `done < 255`

留意 `seen.fetch_add` 的缩进。它在条件分支之后，仍在函数之内。访问次数也没有参与计算库存和销量的条件。

[native/workers/src/main.rt](../examples/04-15/native/workers/src/main.rt)

```rattle
use std::sync::Mutex;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::thread;

fn serve(stock: &Mutex<u8>, sold: &Mutex<u8>, seen: &AtomicUsize) {
    let mut left = stock.lock();
    let mut done = sold.lock();
    if *left > 0 && *done < 255 {
        *left -= 1;
        *done += 1;
    }
    seen.fetch_add(1, Ordering::Relaxed);
}
```

**随堂练习 2**　销量已经是二百五十五时会扣库存吗？

- A　会，之后销量回到零
- B　会，先扣再检查
- C　不会

<details><summary>查看答案</summary>

C　两个条件共同控制整个更新分支。

</details>

## 3　倒过来拿会怎样　00:49

[指南 §1.5.6](https://firstpair.org/read/rattle-guide/#threads)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#threads)

试着改坏第二个店员的拿锁顺序。先让甲拿到库存锁。这时换乙上场，他先拿走销量锁。现在每人手中各有一把。

甲要取得销量锁才能往下走。只要乙不放手，甲就无法继续。可乙也在等甲交出库存锁。两个线程都守着资源等对方，这就构成了死锁。

`甲持库存` → `乙持销量` → `甲等销量` → `乙等库存`

手绘两条等待边。甲等乙持有的销量锁，乙等甲持有的库存锁，两条边构成闭环。课堂程序两个调用都按同一顺序拿锁，反向顺序只在网页模拟，不会让实际实验进程挂起。


**随堂练习 3**　把乙的顺序反过来会导致每次运行都卡住吗？

- A　有可能，取决于调度
- B　每次都卡住
- C　永远不会卡住

<details><summary>查看答案</summary>

A　只要其中一人先独自走完就可能成功。但已经存在能形成环的执行顺序。

</details>

[打开实验](https://ymf1234.github.io/ai-infra-labs/rattle/12/#experiment)　选相反拿锁顺序，让甲乙各拿到第一把锁。恢复相同顺序，观察谁能继续取得第二把锁。

## 4　能不能排除这个环　01:15

[指南 §1.5.6](https://firstpair.org/read/rattle-guide/#threads)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#threads)

普通互斥锁允许写出刚才那个环。指南提供了可以标明层级的锁。例如库存定为二，销量定为一，要求从高往低拿。

层级只能一路下降，就无法绕回起点。还需要逐一证明守卫得到释放。整段程序要拿到无死锁保证，入口还得是全函数。课堂入口会打印，不能这样宣称。

`Mutex<T, Leveled>` → `stock 2 → sold 1` → `释放每个守卫` → `#[total] main`

带层级的 `Mutex<T, Leveled>` 用逻辑参数记录层级，持有这种锁时，调用的函数必须满足全性要求。打印示例使用普通互斥锁，本课没有将它改造成全程序无死锁的证明。


**随堂练习 4**　这份打印结果的课堂程序拿到了全程序无死锁证明吗？

- A　打印成功一次就有
- B　没有
- C　用两把普通锁就有

<details><summary>查看答案</summary>

B　课堂程序使用普通锁和 unconfined 入口。层级锁与 total 入口是另一个证明任务。

</details>

## 5　等到两人收工　01:43

[指南 §1.5.6](https://firstpair.org/read/rattle-guide/#threads)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#threads)

例子用并行汇合操作，等两个闭包都走完，再取出库存和销量。另有一种常见写法会拿到线程句柄。直接丢掉句柄会让线程脱离等待。

访问次数用原子操作累加。这里的宽松原子有获取或释放语义。即便一次加一是原子的，也不能靠这个动作保证另外两个字段同时更新。

`thread::join` → `JoinHandle` → `Relaxed` → `原子 ≠ 交易`

两个闭包分别借用相同的三个对象。等它们结束后才取出两个互斥锁内部的值，输出 `free 0 sold 2 visits 2`。请按这里的官方规则理解 `Relaxed`，跨语言移植时重新核对语义。

[native/workers/src/main.rt](../examples/04-15/native/workers/src/main.rt)

```rattle
#[unconfined]
fn main() {
    let stock = Mutex::new(2u8);
    let sold = Mutex::new(0u8);
    let seen = AtomicUsize::new(0);
    thread::join(
        || serve(&stock, &sold, &seen),
        || serve(&stock, &sold, &seen),
    );
    let left = stock.into_inner();
    let done = sold.into_inner();
    println!("free {} sold {} visits {}", left, done, seen.load(Ordering::Relaxed));
}
```

**随堂练习 5**　直接丢弃 JoinHandle 会发生什么？

- A　一定等待执行完成
- B　线程脱离句柄继续独立运行
- C　立刻取消线程

<details><summary>查看答案</summary>

B　要区分脱离线程与等待线程结束。

</details>

## 6　轮询两张回执　02:10

[指南 §1.5.7](https://firstpair.org/read/rattle-guide/#pinning-and-async)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#pinning-and-async)

现在离开线程示例。第一个异步任务会等待一个永远不就绪的操作。轮询使用固定的可变引用，让可能依赖原位置的状态能够留在原处。

第一次问它有没有回执，得到的答复是还没好。程序没有再问它。接着创建另一个任务，它跳过等待，立刻交出七号回执。总共是两个任务，各问一次。

`receipt(true)` → `&pin mut order` → `Poll::Pending` → `receipt(false) → 7`

逐次跟踪局部变量 `order` 的生命周期。`inspect(true)` 轮询后退出，第一个任务随之丢弃。`inspect(false)` 再次创建任务。`Waker::noop()` 没有排队恢复任务的功能。固定一个值也不意味着自动固定全部字段，字段有自己的 `pin` 标记。

[native/pause/src/main.rt](../examples/04-15/native/pause/src/main.rt)

```rattle
use core::future::{Future, pending, ready};
use core::task::{Context, Poll, Waker};

async fn receipt(wait: bool) -> u8 {
    if wait {
        pending::<()>().await;
    }
    ready(7u8).await
}

#[unconfined]
fn inspect(wait: bool) {
    let mut order = receipt(wait);
    let mut context = Context::from_waker(Waker::noop());
    match Future::poll(&pin mut order, &mut context) {
        Poll::Pending => println!("pending"),
        Poll::Ready(id) => println!("ready {}", id),
    }
}

#[unconfined]
fn main() {
    inspect(true);
    inspect(false);
}
```

**随堂练习 6**　输出 ready 7 的是哪一次创建的任务？

- A　第一次被自动唤醒
- B　第二次
- C　两次合并后的结果

<details><summary>查看答案</summary>

B　每次 inspect 都会新建一个 future。本例没有执行器，也没有重新轮询第一个任务。

</details>

## 独立复现

用 [Jupyter 笔记本](lab/12.ipynb) 或 [Python 脚本](lab/12.py) 找出最后一道题里的错误。网页和 Python 都是教学模型。以下命令从解压后的 `Rattle完结` 目录执行，第一行只需 Python 3.9 或更新版本。原生复测需要按[环境说明](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/native/README.html)准备 Linux 工具链。

原生工程　[workers](../examples/04-15/native/workers/src/main.rt) · [pause](../examples/04-15/native/pause/src/main.rt) · [完整诊断与输出](../examples/04-15/native/%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt)

```bash
python3 lab/12.py
python3 native/check.py --verbose workers pause
```

[实验手册](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/lab/README.html) · [数学与报表](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/math/README.html) · [核查记录](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/checks.html)

[上一课](https://ymf1234.github.io/ai-infra-labs/rattle/11/) · [第 13 课](https://ymf1234.github.io/ai-infra-labs/rattle/13/)
