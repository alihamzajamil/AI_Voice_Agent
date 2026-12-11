#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

server=".local/tools/llama-b12977/llama-server"
model="models/qwen2.5-1.5b-instruct-q4_k_m.gguf"
if [[ ! -x "$server" || ! -f "$model" ]]; then
    printf 'Install llama.cpp and the model with bash scripts/setup-llama.sh.\n' >&2
    exit 1
fi

exec "$server" --model "$model" --alias qwen2.5-1.5b-instruct \
    --host 127.0.0.1 --port "${LLAMA_PORT:-9931}" --offline \
    --device none --n-gpu-layers 0 --fit off --ctx-size 4096 --jinja \
    --threads 4 --threads-batch 4 --parallel 1 \
    --no-ui --no-agent --cors-origins localhost
