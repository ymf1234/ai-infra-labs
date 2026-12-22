# 第 120 课 · 球馆分流服务与回滚演练

跑完一次演练，你会看到三轮请求全部返回 HTTP 200，业务判对数却依次是 **6、4、6**。每次启动都用第 102 课的六句话训练字符朴素贝叶斯模型。v2 故意把失物转给退费柜台，错在第 5、6 题。

## 先在本机验收

进入本目录，使用 Python 3.12 标准库。无需下载权重、配置密钥或连接外部服务。

```sh
python3 -B replay.py --drill
```

脚本依次在本机随机空闲端口启动 v1、v2、v1。每轮用同样的六题预热，再正式判卷，结束后关闭监听。演练模式要求准确复现两道错题和恢复结果。它不会改动正在运行的服务。

## 连续观察一个实例

在第一个终端运行 `python3 -B server.py`。默认仅监听本机 8080 端口。在第二个终端进入同一目录，执行以下命令。

```sh
curl -fsS http://127.0.0.1:8080/ready
curl -fsS -H 'Content-Type: application/json' -d '{"text":"球拍丢了"}' http://127.0.0.1:8080/v1/route
python3 -B replay.py --clients 4 --rounds 5 --limit-ms 1000
curl -fsS http://127.0.0.1:8080/metrics
```

应得到 `{"label":"失物","model":"v1"}`。仅接受 512 字节以内的 JSON 请求体，去掉首尾空白后正文为 1 至 64 个字符。没有已知字符或分类并列时返回 422 和 `clarify`。指标按版本和状态码计数，含预热与手工请求，不记录问题内容。单看状态码发现不了 v2 错分。

回放器固定连接本机，每轮六题，允许 1–4 个并发客户端和 1–20 轮。有效吞吐量为状态、版本、标签和时限全部合格的条数除以整段正式用时。单条计时从客户端开始执行算起，包含新建连接和读回结果。不同设备的吞吐量会变化。

按 Ctrl+C 停止，换用 `python3 -B server.py --model v2`。执行 `python3 -B replay.py --model v2` 应报告 4/6 并以状态码 1 退出。停止后重新启动 v1，再运行 `python3 -B replay.py`，要求恢复到 6/6。

## 将同一份程序打进容器

第一次构建需要已有指定摘要的基础镜像或联网拉取。下面用 Podman，Docker 用户可以把命令名换为 `docker`。先停掉占用 8080 的本机进程。

```sh
podman build -t localhost/gym-route:lesson120 .
podman run --rm --name gym-lab --read-only --cap-drop=all -p 127.0.0.1:8080:8080 localhost/gym-route:lesson120
```

服务在容器内部监听 8080，映射只绑定宿主机回环地址。程序以用户 10001 运行。另开终端执行同一套回放。可在镜像名前添加 `-e MODEL_VERSION=v2` 启动故障版，演练后停掉实例并去掉该变量重启。不要把故障版接入业务流量。

## 可选的 Kubernetes 隔离实验

仅在独立教学集群中使用。先核对当前上下文，用 `kubectl create namespace gym-lab` 创建独立的教学命名空间。将同一标签的镜像导入每个候选节点的容器运行时，清单设为 `imagePullPolicy: Never`，缺失会导致启动失败。先做服务端试运行。

```sh
kubectl config current-context
kubectl -n gym-lab apply --dry-run=server -f k8s.yaml -f hpa.yaml
```

检查通过后才执行下面的部署。Service 为集群内部的 ClusterIP，端口转发仅绑定本机。另一个终端用回放器验证。端口转发通常选定一个 Pod，无法证明所有副本都已通过。

```sh
kubectl -n gym-lab apply -f k8s.yaml
kubectl -n gym-lab rollout status deployment/gym-route
kubectl -n gym-lab port-forward --address 127.0.0.1 service/gym-route 8080:8080
```

`/startup` 在模型预热后通过，`/live` 检查 HTTP 进程是否响应，`/ready` 在排空时返回 503。服务收到停止信号后留两秒观察窗口，端点传播时间需在实际集群复测。

如需在这个隔离环境复现一次故障，先验收 v1，再停止端口转发。执行以下命令将整个实验部署切换到 v2。

```sh
kubectl -n gym-lab set env deployment/gym-route MODEL_VERSION=v2
kubectl -n gym-lab rollout status deployment/gym-route
kubectl -n gym-lab rollout history deployment/gym-route
```

重新建立端口转发，用 `python3 -B replay.py --model v2` 确认第 5、6 题错分并停止转发。回滚前先确认上一修订是已验收的 v1，再执行 `kubectl -n gym-lab rollout undo deployment/gym-route`，等待发布完成，重建端口转发并复测。

如已提供资源指标 API，可单独运行 `kubectl -n gym-lab apply -f hpa.yaml`，然后查看 `kubectl -n gym-lab get hpa`。HPA 按 CPU 请求量的 60% 为目标，在 2–6 个副本间调整。短时间本机回放不保证触发扩容。启用 HPA 后，更新清单时应避免反复覆盖副本数。

**适用范围**　本包只用于受控实验。没有生产级认证、TLS、跨实例并发配额或持久化监控。仅使用虚构数据，不要将标准库 HTTP 服务暴露到公网。六道题只覆盖这次回归，无法评估真实问题的总体准确率。

可对照 [Python HTTP 服务](https://docs.python.org/3/library/http.server.html)、[Kubernetes 探针](https://kubernetes.io/docs/concepts/workloads/pods/probes/)、[Deployment 回滚](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/) 与 [HPA 算法](https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/)。
