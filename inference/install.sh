#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
test "$(uname -m)" = x86_64
/usr/bin/python3 -c 'import sys; assert sys.version_info[:2]==(3,10), "Ubuntu 22.04 with Python 3.10 required"'
nvidia-smi --query-gpu=name,memory.total --format=csv
/usr/bin/python3 inference/fetch.py
base="$HOME/.local/share/forma-trellis"
export UV_CACHE_DIR="$base/torchcache" UV_HTTP_TIMEOUT=300
uv="$PWD/.tools/trellis/uv"
if [[ ! -x "$base/venv/bin/python" ]]; then
  "$uv" venv --python /usr/bin/python3 --no-python-downloads "$base/venv"
fi
"$uv" pip install --python "$base/venv/bin/python" --no-deps \
  --index https://download.pytorch.org/whl/cu124 --index-strategy unsafe-first-match \
  --default-index https://pypi.org/simple --requirement inference/requirements-linux.lock
"$uv" pip check --python "$base/venv/bin/python"
source inference/env.sh
python -c 'import torch, worker, xformers.ops, spconv.pytorch, onnxruntime; print(torch.__version__,torch.cuda.get_device_name())'
