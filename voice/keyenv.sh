# Sourced by assistant.sh and router/say.sh: va_load_eleven_key sets and exports
# ELEVENLABS_API_KEY without printing it. Order (the same as eleven.py's load_key):
#   1. ELEVENLABS_API_KEY already in the environment
#   2. ELEVENLABS_ENV_FILE, if set
#   3. ~/.config/android-assistant/env (ANDROID_ASSISTANT_ENV), written by phone/set-elevenlabs-key.sh
#   4. the old location /root/mia/apps/rpi-backend/.env.local (VA_LEGACY_ENV_FILE), with a
#      one-line deprecation warning on stderr that never contains the key.
# Returns 1 if no key was found; VA_KEY_SOURCE names the file it came from (or "environment").
va_env_value() {  # $1 = file: the last ELEVENLABS_API_KEY=... in it, quotes and CR stripped
  sed -n 's/^[[:space:]]*\(export[[:space:]]\+\)\?ELEVENLABS_API_KEY=//p' "$1" 2>/dev/null | tail -n1 | tr -d "\r\"'"
}
va_load_eleven_key() {
  VA_KEY_SOURCE=""
  if [ -n "${ELEVENLABS_API_KEY:-}" ]; then VA_KEY_SOURCE=environment; export ELEVENLABS_API_KEY; return 0; fi
  local own=${ANDROID_ASSISTANT_ENV:-$HOME/.config/android-assistant/env}
  local legacy=${VA_LEGACY_ENV_FILE:-/root/mia/apps/rpi-backend/.env.local}
  local f k
  for f in ${ELEVENLABS_ENV_FILE:+"$ELEVENLABS_ENV_FILE"} "$own" "$legacy"; do
    [ -r "$f" ] || continue
    k=$(va_env_value "$f")
    [ -n "$k" ] || continue
    ELEVENLABS_API_KEY=$k VA_KEY_SOURCE=$f
    export ELEVENLABS_API_KEY
    if [ "$f" = "$legacy" ] && [ "$f" != "${ELEVENLABS_ENV_FILE:-}" ]; then
      echo "warning: ElevenLabs key read from the old mia location $legacy; run phone/set-elevenlabs-key.sh to move it to $own" >&2
    fi
    return 0
  done
  return 1
}
