#!/usr/bin/env bash
# Serve Muse Glimmer 1.5 30B (INT4 GGUF) locally with an OpenAI-compatible API on :8080.
set -euo pipefail
cd "$(dirname "$0")/.."

# Prefer a copy on the Linux filesystem (loading 16 GB from /mnt/c over WSL's 9P bridge is very slow)
MODEL_DIR="${MODEL_DIR:-$( [ -f "$HOME/models/Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf" ] && echo "$HOME/models" || echo models )}"
MODEL="${MODEL:-$MODEL_DIR/Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf}"
MMPROJ="${MMPROJ:-$MODEL_DIR/mmproj-Muse-Glimmer-1.5-30B-INT4.gguf}"
CTX="${CTX:-16384}"
THREADS="${THREADS:-$(nproc)}"

export LD_LIBRARY_PATH="$PWD/tools/llama.cpp-linux:${LD_LIBRARY_PATH:-}"
exec tools/llama.cpp-linux/llama-server \
  -m "$MODEL" \
  --mmproj "$MMPROJ" \
  --alias muse-glimmer-1.5-30b \
  -c "$CTX" \
  -t "$THREADS" \
  --jinja \
  -fa on \
  -np 1 \
  -b 2048 -ub 512 \
  --host 127.0.0.1 --port 8080 \
  --metrics \
  "$@"
