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
  if [ -z "$_AA_ROOT_AUTO" ] || [ "$_AA_ROOT_AUTO" = unknown ]; then   # an adb outage is not remembered
    local out rc
    out=$(timeout 10 adb -s "$_AA_SERIAL" shell 'command -v su' 2>&1); rc=$?
    if [ $rc -eq 0 ] && printf %s "$out" | grep -q '/su'; then _AA_ROOT_AUTO=yes
    elif [ $rc -eq 124 ] || printf %s "$out" | grep -qiE '^(error|adb): |no devices|device .*(offline|not found|unauthorized)'; then _AA_ROOT_AUTO=unknown
    else _AA_ROOT_AUTO=no; fi
  fi
  [ "$_AA_ROOT_AUTO" = yes ]
}
aa_require_root() {
  aa_root_mode && return 0
  local hint="ASSISTANT_ROOT=yes or no in ~/.config/android-assistant/config.env"
  if [ "$(aa_root_setting)" = no ]; then
    echo "$1 needs root; this phone is set to unrooted (ASSISTANT_ROOT=no in ~/.config/android-assistant/config.env)" >&2
  elif [ "$_AA_ROOT_AUTO" = unknown ]; then
    echo "$1 needs root; cannot tell whether this phone is rooted because adb is unreachable on $_AA_SERIAL ($hint skips the check)" >&2
  else
    echo "$1 needs root; no su binary was found on this phone (ASSISTANT_ROOT=auto; $hint overrides the check)" >&2
  fi
  exit 3
}
