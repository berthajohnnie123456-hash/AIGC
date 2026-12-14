#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
export FORMA_HOME="$PWD/.tools/trellis"
export VIRTUAL_ENV="$HOME/.local/share/forma-trellis/venv"
export PYTHONPATH="$PWD/inference:$FORMA_HOME/runtime:$FORMA_HOME/dinov2-main"
export PATH="$VIRTUAL_ENV/bin:$PATH"
export ATTN_BACKEND=xformers SPCONV_ALGO=native
export HF_HUB_OFFLINE=1 XFORMERS_DISABLED=1
export OMP_NUM_THREADS=4
export LD_LIBRARY_PATH="$VIRTUAL_ENV/lib/python3.10/site-packages/nvidia/cuda_nvrtc/lib:${LD_LIBRARY_PATH:-}"
