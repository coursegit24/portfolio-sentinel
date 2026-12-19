#!/usr/bin/env bash
# Download the INT4 GGUF weights (~15.7 GB) + vision projector (~1.7 GB) from Hugging Face. Resumable.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p models
BASE="https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-GGUF/resolve/main"
for f in mmproj-Muse-Glimmer-1.5-30B-INT4.gguf Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf; do
  until curl -L -C - --fail --retry 10 --retry-all-errors -o "models/$f" "$BASE/$f"; do
    echo "retrying $f ..."; sleep 5
  done
done
ls -lh models
