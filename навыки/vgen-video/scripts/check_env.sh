#!/usr/bin/env bash
# Проверка окружения Vgen. Печатает, что не так, и выходит с кодом 1.
VGEN_HOME="${VGEN_HOME:-$HOME/Vgen_041126}"
bad=0
say() { echo "$1"; }
fail() { echo "✗ $1"; bad=1; }

[ -d "$VGEN_HOME/vgen" ] && say "✓ репозиторий: $VGEN_HOME" || fail "нет репозитория: git clone https://github.com/AliShovk/Vgen_041126 $VGEN_HOME"
PY="${VGEN_PY:-}"
if [ -z "$PY" ]; then
  for cand in "$VGEN_HOME/.venv/bin/python" "$VGEN_HOME/.venv/Scripts/python.exe"; do
    [ -x "$cand" ] && PY="$cand" && break
  done
fi
[ -n "$PY" ] && [ -x "$PY" ] && say "✓ venv: $PY" || fail "нет venv: cd \"$VGEN_HOME\" && uv venv --python 3.11 .venv && uv pip install --python .venv/Scripts/python.exe -r requirements.txt skia-python (Windows) / .venv/bin/python (Unix)"
if [ -x "$PY" ]; then
  for m in PIL numpy edge_tts imageio_ffmpeg skia; do
    "$PY" -c "import $m" 2>/dev/null && say "✓ python: $m" || fail "нет python-модуля $m: $PY -m pip install ${m/PIL/pillow}"
  done
  "$PY" -c "import sys; sys.path.insert(0,'$VGEN_HOME'); from vgen.palette import font_path; print('✓ шрифт:', font_path())" 2>/dev/null \
    || fail "нет шрифта с кириллицей: задай FONT_BOLD=/путь/к/DejaVuSans-Bold.ttf (apt install fonts-dejavu-core)"
  [ -f "$VGEN_HOME/vgen/kit.py" ] && say "✓ vgen/kit.py" || fail "нет vgen/kit.py: git apply crane_v2.patch"
fi
command -v ffmpeg >/dev/null && say "✓ ffmpeg" || say "• ffmpeg не в PATH (возьмётся из imageio-ffmpeg или задай FFMPEG=)"
command -v inkscape >/dev/null && say "✓ inkscape" || say "• inkscape не найден (нужен только для SVG-слоёв старых эпизодов)"
curl -sI --max-time 6 https://speech.platform.bing.com >/dev/null && say "✓ интернет для Edge TTS" || fail "нет доступа к сети для Edge TTS"
[ -n "$CLOUDFLARE_API_TOKEN" ] && say "✓ CLOUDFLARE_API_TOKEN задан (AI-фоны доступны)" || say "• CLOUDFLARE_* не заданы (AI-фоны отключены, это не обязательно)"
exit $bad
