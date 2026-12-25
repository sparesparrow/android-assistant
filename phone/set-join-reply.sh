#!/bin/bash
# Store what agents/join-reply.py needs to send answers back through Join, without echoing the key.
# Run in a terminal (not via Claude):   debian -- /root/phone/set-join-reply.sh
# It goes to ~/.config/android-assistant/env (ANDROID_ASSISTANT_ENV), mode 0600, outside every git
# checkout.
set -eu
F=${ANDROID_ASSISTANT_ENV:-$HOME/.config/android-assistant/env}
case $(cd "$(dirname "$F")" 2>/dev/null && git rev-parse --show-toplevel 2>/dev/null || true) in
  "") ;;
  *) echo "refusing: $F is inside a git checkout" >&2; exit 1 ;;
esac
read -rsp "Paste Join API key (hidden), then Enter: " K; echo
read -rp "Id of the device that gets the answers, then Enter: " D
K=$(printf '%s' "$K" | tr -d '[:space:]')
D=$(printf '%s' "$D" | tr -d '[:space:]')
[ -n "$K" ] && [ -n "$D" ] || { echo "empty, nothing saved"; exit 1; }
(umask 077; mkdir -p "$(dirname "$F")"; touch "$F")
chmod 600 "$F"
sed -i '/^[[:space:]]*\(export[[:space:]]\+\)\?JOIN_\(API_KEY\|REPLY_DEVICE_ID\)=/d' "$F"
# an env file without a final newline would glue our first line to its last one
[ ! -s "$F" ] || [ -z "$(tail -c1 "$F")" ] || echo >>"$F"
printf 'JOIN_API_KEY=%s\nJOIN_REPLY_DEVICE_ID=%s\n' "$K" "$D" >>"$F"
echo "saved to $F"
