#!/bin/bash
# Store the ElevenLabs API key for the voice assistant without echoing it.
# Run in a terminal (not via Claude):   debian -- /root/phone/set-elevenlabs-key.sh
# It goes to ~/.config/android-assistant/env (ANDROID_ASSISTANT_ENV), mode 0600, outside every git
# checkout. voice/keyenv.sh and voice/eleven.py read it from there.
set -eu
F=${ANDROID_ASSISTANT_ENV:-$HOME/.config/android-assistant/env}
case $(cd "$(dirname "$F")" 2>/dev/null && git rev-parse --show-toplevel 2>/dev/null || true) in
  "") ;;
  *) echo "refusing: $F is inside a git checkout" >&2; exit 1 ;;
esac
read -rsp "Paste ElevenLabs API key (hidden), then Enter: " K; echo
K=$(printf '%s' "$K" | tr -d '[:space:]')
[ -n "$K" ] || { echo "empty, nothing saved"; exit 1; }
(umask 077; mkdir -p "$(dirname "$F")"; touch "$F")
chmod 600 "$F"
sed -i '/^[[:space:]]*\(export[[:space:]]\+\)\?ELEVENLABS_API_KEY=/d' "$F"
printf 'ELEVENLABS_API_KEY=%s\n' "$K" >> "$F"
echo "saved (${#K} characters) to $F"
echo "The old copy in /root/mia/apps/rpi-backend/.env.local (if any) is no longer needed by the voice assistant."
