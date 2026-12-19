#!/usr/bin/env bash
# One-time setup inside WSL2 Ubuntu (or any x86-64 Linux).
# Installs: uv (Python env manager), app dependencies, prebuilt llama.cpp (CPU build), sample charts.
set -euo pipefail
cd "$(dirname "$0")/.."

LLAMA_TAG="${LLAMA_TAG:-b13494}"          # first release with Muse Glimmer 1.5 vision support (PR #35153)
LLAMA_FLAVOR="${LLAMA_FLAVOR:-ubuntu-x64}" # or ubuntu-vulkan-x64 on hosts with a Vulkan GPU

if ! command -v uv >/dev/null; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e .

LLAMA_DIR="tools/llama.cpp-linux"
if [ ! -x "$LLAMA_DIR/llama-server" ]; then
  mkdir -p "$LLAMA_DIR"
  curl -L --fail -o /tmp/llama.tar.gz \
    "https://github.com/ggml-org/llama.cpp/releases/download/${LLAMA_TAG}/llama-${LLAMA_TAG}-bin-${LLAMA_FLAVOR}.tar.gz"
  tar -xzf /tmp/llama.tar.gz -C "$LLAMA_DIR" --strip-components=1
fi
# llama.cpp CPU build needs OpenMP; fetch it without sudo if the system lacks it
if ! ldconfig -p | grep -q libgomp.so.1 && [ ! -e "$LLAMA_DIR/libgomp.so.1" ]; then
  (cd /tmp && apt download libgomp1 && dpkg-deb -x libgomp1_*.deb /tmp/gomp)
  cp /tmp/gomp/usr/lib/x86_64-linux-gnu/libgomp.so.1* "$LLAMA_DIR/"
fi
LD_LIBRARY_PATH="$LLAMA_DIR" "$LLAMA_DIR/llama-server" --version

.venv/bin/python scripts/make_sample_charts.py
echo "Setup complete. Next: scripts/start_model.sh"
