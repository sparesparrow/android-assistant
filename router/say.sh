#!/usr/bin/env bash
# Say one line on the phone speaker (ElevenLabs TTS + SoX through the mic server). Used by the
# panel's job watcher; the caller holds state/turn.lock (http_trigger.run_turn).
#   say.sh "text"
set -euo pipefail
VOICE=$(cd "$(dirname "$0")/../voice" && pwd)
set -a; . "$VOICE/audio.env"; set +a
. "$VOICE/keyenv.sh"
va_load_eleven_key || { echo "ElevenLabs key not found (phone/set-elevenlabs-key.sh)" >&2; exit 1; }
[ -n "${1:-}" ] || exit 0
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
printf '%s' "${1:0:600}" | "$VOICE/eleven.py" tts "$tmp/say.mp3"
play -q "$tmp/say.mp3"
