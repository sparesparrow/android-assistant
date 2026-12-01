# Sourced by the voice scripts: va_python prints the Python interpreter for the voice pipeline.
# Order: $VA_PYTHON, /root/mia-venv (has the optional edge-tts and faster-whisper fallbacks on the
# reference phone), this repo's mcp/.venv, then python3 on PATH (CI).
va_python() {
  if [ -n "${VA_PYTHON:-}" ]; then printf '%s\n' "$VA_PYTHON"; return; fi
  local here c
  here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
  for c in /root/mia-venv/bin/python "$here/../mcp/.venv/bin/python"; do
    [ -x "$c" ] && { printf '%s\n' "$c"; return; }
  done
  command -v python3
}
