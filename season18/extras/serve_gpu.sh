#!/bin/sh
# 仅供已备好官方镜像和本地模型的 Linux NVIDIA 测试机。
set -eu
[ "$#" -eq 1 ] || { echo 'usage: sh serve_gpu.sh /absolute/local/model' >&2; exit 2; }
case "$1" in
    *,*|*:*|/) echo '请使用独立的绝对模型路径，不能含逗号或冒号。' >&2; exit 2 ;;
    /*) ;;
    *) echo '必须给出绝对路径。' >&2; exit 2 ;;
esac
folder=$1
for name in config.json tokenizer.json tokenizer_config.json model.safetensors; do
    [ -s "$folder/$name" ] && [ ! -L "$folder/$name" ] || { echo "缺少本地普通文件 $name" >&2; exit 2; }
done
image='docker.io/vllm/vllm-openai@sha256:d9a5c1c1614c959fde8d2a4d68449db184572528a6055afdd0caf1e66fb51504'
exec docker run --rm --pull=never --gpus 'device=0' --shm-size=4g \
    --publish 127.0.0.1:8001:8000 --mount "type=bind,src=$folder,dst=/model,readonly" \
    --env HF_HUB_OFFLINE=1 --env TRANSFORMERS_OFFLINE=1 --env VLLM_NO_USAGE_STATS=1 \
    "$image" /model --served-model-name gym --host 0.0.0.0 --port 8000 \
    --max-model-len 2048 --dtype float16 --gpu-memory-utilization 0.65 \
    --max-num-seqs 8 --enforce-eager --generation-config vllm
