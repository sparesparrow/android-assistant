# Sourced by scripts: the user's rooted/unrooted setting (same rules as mcp/mode.py).
#
#   ASSISTANT_ROOT=auto|yes|no     environment first, then ~/.config/android-assistant/config.env
#   aa_root_setting                prints yes, no or auto
#   aa_root_mode                   exit 0 if rooted (auto: a `su` binary exists on the phone; su is never run)
#   aa_require_root FEATURE        if unrooted: message on stderr and exit 3
_AA_SERIAL=${DROID_SERIAL:-127.0.0.1:5555}
_AA_ROOT_AUTO=
aa_root_setting() {
  local v=${ASSISTANT_ROOT-} f=${ASSISTANT_CONFIG:-$HOME/.config/android-assistant/config.env}
  if [ -z "$v" ] && [ -r "$f" ]; then
    v=$(sed -n "s/^[[:space:]]*ASSISTANT_ROOT[[:space:]]*=[[:space:]]*//p" "$f" | tail -1 | tr -d "'\" \r")
  fi
  case "$(printf %s "${v:-auto}" | tr A-Z a-z)" in yes) echo yes ;; no) echo no ;; *) echo auto ;; esac
}
aa_root_mode() {
  case "$(aa_root_setting)" in
    yes) return 0 ;;
    no) return 1 ;;
  esac
  if [ -z "$_AA_ROOT_AUTO" ]; then
    if timeout 10 adb -s "$_AA_SERIAL" shell 'command -v su' 2>/dev/null | grep -q '/su'; then
      _AA_ROOT_AUTO=yes; else _AA_ROOT_AUTO=no; fi
  fi
  [ "$_AA_ROOT_AUTO" = yes ]
}
aa_require_root() {
  aa_root_mode && return 0
  echo "$1 needs root; this phone is set to unrooted (ASSISTANT_ROOT=no in ~/.config/android-assistant/config.env)" >&2
  exit 3
}
