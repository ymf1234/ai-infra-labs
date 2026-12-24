# 球馆值班台 · 第 500 课配套工程

一张经过确认的预约单，经历换班、重复提交和回执丢失后，应该只减少一次库存。用本机 SQLite 文件、只读工具子进程和一套可重复运行的验收用例演示。三支球队和单日库存全部虚构，不下载模型，不需要密钥。进入本目录，用 Python 3.12 到 3.15 执行。

```sh
python3 -B desk.py demo
python3 -B -m unittest discover -v
```

第一条在自动清理的临时目录里演练交班。甲队偏好东馆，20 点余 2。改成 21 点的确认被挡下。第 0 拍发出的首份租约到第 3 拍失效，第二代接手。第 4 拍，第一代无法扣位，第二代写出 7 号回执。重新连接后再交一次，replayed 为 true，账中依然只有一张回执。撤回偏好后，助手改为询问场馆。

## 亲手换班

选一个新数据库文件。重复初始化会报错，避免重置已有账本。所有柜台命令只由可信的本机操作员调用。队名用于分组，不能用作真实身份证明。

```sh
python3 -B desk.py --db desk.db init
python3 -B desk.py --db desk.db remember 甲 东馆 15 --consent
python3 -B desk.py --db desk.db suggest 甲 20
python3 -B desk.py --db desk.db request 7 甲 东馆 20 1
python3 -B desk.py --db desk.db take
python3 -B desk.py --db desk.db approve 7 甲 东馆 20 1 10
python3 -B desk.py --db desk.db take
python3 -B desk.py --db desk.db advance 3
python3 -B desk.py --db desk.db take
python3 -B desk.py --db desk.db advance 1
python3 -B desk.py --db desk.db finish 7 2
python3 -B desk.py --db desk.db finish 7 2
python3 -B desk.py --db desk.db events
python3 -B desk.py --db desk.db forget 甲
python3 -B desk.py --db desk.db check
```

- 记忆和确认期限都是相对拍数，不含到期点。时钟只由 advance 推进，关机和等待不会自动过期。remember 要有明确同意，新偏好覆盖本队旧偏好。forget 只删除偏好，不撤回已经单独批准的业务单。工程没有向量副本，逻辑删除也不承诺抹除文件残留和备份。
- request 依次接收全局唯一委托号、队伍、馆名、小时、数量。approve 要求操作员逐项确认相同值，末尾 10 是有效拍数。任务号为 1 至 1000000 的整数。允许甲、乙、丙三队，每单 1 或 2 个位置。东馆 20 点有 2 个，东馆 21 点、西馆 20 点各 1 个。西馆 21 点未开放。
- 第一次 take 在批准之前，预期为空。按审批顺序领取，租约最多 3 拍，也受授权期限限制。最多领两次。到期后下次 take 重新评估，授权过期或机会耗尽便转 manual，无人会自动补订。
- finish 接收委托号与代次。在第 4 拍先试 finish 7 1，预期以状态码 2 拒绝。获胜代次重复执行只回放已提交回执。库存不足返回 manual。
- events 依次记录序号、拍数、委托、代次、事件类别。check 在同一读快照里核实固定容量、库存差额、审批消费、回执和逐单扣位事件。issues 非空时退出码为 1。人工待办本身不破坏账目平衡，还要另看 jobs 中的状态。这些规则不能检出所有人为篡改。
## 给模型的窗口

只有 [tools_stdio.py](tools_stdio.py) 是工具入口。[client.py](client.py) 启动固定脚本，完成初始化、就绪通知、发现和调用，验证工具清单与结构化回执，执行完关闭子进程。可在初始化后的数据库上直接跑协议。

```sh
python3 -I -B -S tools_stdio.py desk.db <<'EOF'
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","clientInfo":{"name":"lesson","version":"1"},"capabilities":{}}}
{"jsonrpc":"2.0","method":"notifications/initialized"}
{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"slots","arguments":{"hall":"东馆","hour":20}}}
EOF
```

应收到三条回复，就绪通知没有回复。完成上面演练后余 1。参数中夹带额外字段会被拒绝，私自改名为 approve 或 finish 也不会触达写路径。只读连接路径来自启动参数，协议请求不能指定文件或命令。

这里固定实现 [MCP 2025-11-25 初始化](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle)、[标准输入输出传输](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)和[工具](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)的教学子集。单页清单、单个只读工具，每条入站消息连同换行最多 8192 字节，客户端从启动子进程后设 6 秒总时限。查询使用已获同意的偏好和规则，不依赖大模型。未实现通用协议适配、远程服务、外部认证或不可信代码执行。

只运行受信任的固定程序。Python 隔离启动选项、超时和数据库只读模式都有各自边界，不能把子进程当成强安全沙箱。不要把 shell、宿主目录、网络凭据或可执行脚本交给模型。上生产前需独立身份校验、可信时钟、访问控制、进程级隔离与资源配额。幂等承诺仅在同一 SQLite 文件内成立，跨服务支付等外部副作用需要另行对账。

## 可选容器练习

```sh
docker build -t court-desk-local .
docker run --rm --network none --read-only --tmpfs /tmp:rw,nosuid,nodev,size=64m,mode=1777 --cap-drop ALL --security-opt no-new-privileges --pids-limit 48 --memory 256m --cpus 1 court-desk-local
```

构建需要可用的 Python 基础镜像。镜像以非特权用户运行临时演练，仅临时目录需要写入，不挂载个人文件。选项说明见 [Docker run 参考](https://docs.docker.com/reference/cli/docker/container/run/)。原生测试路径与容器相互独立。

[故障复盘与面试追问](复盘与面试.md) · [柜台代码](desk.py) · [并发与中断测试](test_desk.py) · [协议测试](test_stdio.py) · [命令行验收](test_cli.py)

## 交付前复跑

交付时使用本机的独立 Podman Linux 虚拟机，用 Python 3.13 slim 构建本目录的容器。演示在禁用外网、非特权用户和只读根文件系统下完成，临时目录可写。工程共通过 52 项自动测试。这些检查只覆盖课堂示例。
