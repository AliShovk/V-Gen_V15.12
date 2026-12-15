#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PYTHONUTF8=1 PIP_PROGRESS_BAR=off
if [ "$(uname -s)" = Darwin ]; then
    version=$(sw_vers -productVersion)
    if [ "${version%%.*}" -lt 13 ]; then
        echo "Требуется macOS 13 или новее (ONNX Runtime). Установлена macOS $version." >&2
        exit 1
    fi
fi
PYTHON=${PYTHON:-python3.12}
if ! command -v "$PYTHON" >/dev/null 2>&1; then
    echo "Установите Python 3.12 или укажите его путь в PYTHON." >&2
    exit 1
fi
if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
    echo "Установите FFmpeg: apt install ffmpeg (Ubuntu) или brew install ffmpeg (macOS)." >&2
    exit 1
fi
"$PYTHON" -m venv .venv
.venv/bin/python -m pip install -r упаковка/requirements-product.txt
.venv/bin/python упаковка/assets.py
.venv/bin/python генератор/tools/episode.py doctor
