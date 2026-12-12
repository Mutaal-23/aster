#!/usr/bin/env bash
# Install runtime deps from a local wheel cache (pip's index is unreachable here).
set -euo pipefail
cd "$(dirname "$0")/.."
W="${ASTER_WHEELS:-$HOME/.cache/aster-bench/wheels}"
uv venv --python 3.12 .venv >/dev/null 2>&1 || true
VIRTUAL_ENV="$PWD/.venv" uv pip install -q --no-deps \
  "$W"/pyside6_essentials-*.whl "$W"/shiboken6-*.whl \
  "$W"/piper_tts-*.whl "$W"/pathvalidate-*.whl "$W"/onnxruntime-*.whl \
  "$W"/numpy-*.whl "$W"/espeakng_loader-*.whl "$W"/phonemizer-*.whl \
  "$W"/flatbuffers-*.whl "$W"/protobuf-*.whl "$W"/attrs-*.whl \
  "$W"/joblib-*.whl "$W"/dlinfo-*.whl "$W"/cloudpickle-*.whl
VIRTUAL_ENV="$PWD/.venv" uv pip install -q --no-deps \
  "$W"/pytest-*.whl "$W"/pluggy-*.whl "$W"/iniconfig-*.whl "$W"/pygments-*.whl
echo "deps installed into .venv"
