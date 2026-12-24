#!/bin/sh
# Version-specific opt-in launcher. Only run on a separate, prepared Linux GPU host.
set -eu
if [ "$#" -lt 1 ] || [ "$#" -gt 2 ]; then
  echo 'usage: sh serve_gpu.sh /absolute/model-directory [cache|no-cache]' >&2
  exit 2
fi
case "$1" in
  /*) ;;
  *) echo 'model directory must be an absolute path' >&2; exit 2;;
esac
case "$1" in
  *,*) echo 'the bind mount path must not contain a comma' >&2; exit 2;;
esac
folder=$1
for item in config.json tokenizer_config.json tokenizer.json model.safetensors; do
  test -s "$folder/$item" || { echo "missing $item" >&2; exit 2; }
done
case "${2:-cache}" in
  cache) set -- ;;
  no-cache) set -- --disable-radix-cache ;;
  *) echo 'unknown mode' >&2; exit 2;;
esac
image='lmsysorg/sglang@sha256:9a1525eb67f65fcee6c80e217520086f39c3e6cbb8b33e6dd5c8def3a6bf17b6'
exec docker run --rm --pull=never --gpus 'device=0' \
  --shm-size=4g --publish 127.0.0.1:30000:30000 \
  --mount "type=bind,src=$folder,dst=/weights,readonly" \
  --env HF_HUB_OFFLINE=1 --env TRANSFORMERS_OFFLINE=1 \
  --entrypoint python3 "$image" -m sglang.launch_server \
  --model-path /weights --host 0.0.0.0 --port 30000 \
  --context-length 2048 --dtype float16 --mem-fraction-static 0.65 \
  --disable-cuda-graph "$@"
