#!/usr/bin/env bash
# Build a portable, offline-installable tree. No root, no network on first run.
set -euo pipefail
cd "$(dirname "$0")/.."
VERSION="$(grep -m1 '^version' pyproject.toml | cut -d'"' -f2)"
NAME="aster-${VERSION}-x86_64"
STAGE="${TMPDIR:-/tmp}/aster-pkg/${NAME}"
WHEELS="${ASTER_WHEELS:-$HOME/.cache/aster-bench/wheels}"
VOICES="${ASTER_VOICES:-$HOME/.cache/aster-bench/tts}"
DIST="dist"

rm -rf "${STAGE}"
mkdir -p "${STAGE}"/{src,persona,wheels,voices,scripts}

cp -a src/aster "${STAGE}/src/"
cp -a persona/. "${STAGE}/persona/"
cp -a scripts/run.sh "${STAGE}/scripts/"

# runtime wheels only (no pytest)
for w in pyside6_essentials shiboken6 piper_tts pathvalidate onnxruntime numpy \
         espeakng_loader phonemizer flatbuffers protobuf attrs joblib dlinfo cloudpickle; do
  cp "$WHEELS"/${w}-*.whl "${STAGE}/wheels/" 2>/dev/null || true
done

# voice models (primary + fallback)
cp "$VOICES"/en_US-libritts_r-medium.onnx* "${STAGE}/voices/" 2>/dev/null || true
cp "$VOICES"/en_GB-alba-medium.onnx* "${STAGE}/voices/" 2>/dev/null || true

cat > "${STAGE}/bootstrap.sh" <<'BOOT'
#!/usr/bin/env bash
# Creates the virtualenv from bundled wheels. Needs `uv` or python3.12 + venv.
set -euo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-python3.12}"
if command -v uv >/dev/null 2>&1; then
  uv venv --python 3.12 .venv
  VIRTUAL_ENV="$PWD/.venv" uv pip install --no-deps --offline --no-index \
    --find-links wheels pyside6-essentials shiboken6 piper-tts pathvalidate \
    onnxruntime numpy espeakng-loader phonemizer flatbuffers protobuf attrs \
    joblib dlinfo cloudpickle
else
  "$PY" -m venv .venv
  .venv/bin/python -m pip install --no-deps --no-index --find-links wheels \
    pyside6-essentials shiboken6 piper-tts pathvalidate onnxruntime numpy \
    espeakng-loader phonemizer flatbuffers protobuf attrs joblib dlinfo cloudpickle
fi
echo "ready: ./run.sh"
BOOT

cat > "${STAGE}/run.sh" <<'RUN'
#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONPATH="$PWD/src"
export ASTER_VOICE_DIR="$PWD/voices"
exec .venv/bin/python -m aster "$@"
RUN

chmod +x "${STAGE}/bootstrap.sh" "${STAGE}/run.sh" "${STAGE}/scripts/run.sh"

mkdir -p "${DIST}"
tar --zstd -cf "${DIST}/${NAME}.tar.zst" -C "$(dirname "${STAGE}")" "${NAME}"
echo "built ${DIST}/${NAME}.tar.zst ($(du -h "${DIST}/${NAME}.tar.zst" | cut -f1))"
