# Running Aster on Windows

Status: **untested**. Linux is the proven target; this is the checklist and the
known gaps. Treat the first Windows run as a spike.

## 1. Prerequisites

- Python **3.12** (python.org installer, tick "Add python.exe to PATH")
- [uv](https://docs.astral.sh/uv/) (recommended) or plain `python -m venv`
- Git

Verify: `python --version` → 3.12.x

## 2. Create the environment

```powershell
cd C:\path\to\aster
uv venv --python 3.12 .venv
$env:VIRTUAL_ENV="$PWD\.venv"
uv pip install --no-deps `
  "$HOME\.cache\aster-bench\wheels\pyside6_essentials-*-win_amd64.whl" `
  "$HOME\.cache\aster-bench\wheels\shiboken6-*-win_amd64.whl"
```

The Linux wheels bundled in `dist/` do **not** work on Windows. You need the
`win_amd64` variants of: `pyside6-essentials`, `shiboken6`, `piper-tts`,
`onnxruntime`, `numpy`, `espeakng-loader`, `phonemizer`, `flatbuffers`,
`protobuf`, `attrs`, `joblib`, `dlinfo`, `cloudpickle`, `pathvalidate`.

Simplest path: let uv resolve them from PyPI (a mirror may be needed):
`uv pip install pyside6-essentials piper-tts onnxruntime numpy phonemizer espeakng-loader`.

## 3. Credentials

```powershell
mkdir "$HOME\.config\aster" -Force
notepad "$HOME\.config\aster\env"
```

```
OPENCODE_GO_BASE_URL=https://opencode.ai/zen/go/v1
OPENCODE_GO_API_KEY=oc_sk_...
```

## 4. Voice models

Copy `en_US-libritts_r-medium.onnx`, its `.onnx.json`, and
`en_GB-alba-medium.onnx(.json)` into one folder, then:

```powershell
$env:ASTER_VOICE_DIR="C:\path\to\voices"
```

## 5. Run and test

```powershell
$env:PYTHONPATH="src"
.\.venv\Scripts\python.exe -m aster
$env:PYTHONPATH="src"; .\.venv\Scripts\python.exe -m pytest -q
```

## Known gaps on Windows

| Area | State |
| --- | --- |
| Audio playback | `audio.py` uses `winsound` on Windows; written, not yet run |
| Screen capture / OCR | not implemented for Windows (tesseract must be installed) |
| `scripts/package.sh` | Linux only (`tar --zstd`); no `.zip` variant yet |
| Voice/DATA paths | per-user paths; verified on Linux only |
| Qt platform | expects PySide6 6.12; untested on Windows |

Anything that fails here is a porting bug, not a design decision. Record the fix
in `docs/decisions.md` when it lands.
