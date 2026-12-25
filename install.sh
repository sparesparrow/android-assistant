#!/usr/bin/env bash
# android-assistant: one-shot installer for a fresh Termux.
#
#   curl -fsSL https://raw.githubusercontent.com/sparesparrow/android-assistant/main/install.sh | bash
#   curl -fsSL .../install.sh | bash -s -- --dry-run          # show every step, change nothing
#   bash install.sh --help
#
# Run it in NATIVE Termux (installed from F-Droid or GitHub, not Google Play). It is idempotent: run it
# again to update. Steps:
#   1. Termux: update and upgrade packages, install dependencies, storage access, sshd host keys
#   2. proot-distro: install Debian
#   3. Debian PRoot: apt packages, Claude Code, android-assistant and vrassist clones, MCP venv,
#      `claude mcp add`, skills, /root/phone and /root/voice-assistant links, login profile
#      (with --map3d also sparesparrow/map3d: 3D maps for the headset)
#   4. Termux again: phone/termux/setup-termux.sh (properties, bashrc, widget shortcuts, boot script),
#      loopback sshd
#   5. Debian: phone-services ssh-key, agents/install.sh, phone-services ensure (skip: --skip-phone)
# Nothing here asks a question, so it also works from a pipe. It never touches ElevenLabs keys,
# Claude login or Magisk: the last lines of the output say what is left for you to do.
set -euo pipefail

REPO_AA=${AA_REPO_AA:-https://github.com/sparesparrow/android-assistant}
REPO_VR=${AA_REPO_VR:-https://github.com/sparesparrow/vrassist}
REPO_MAP3D=${AA_REPO_MAP3D:-https://github.com/sparesparrow/map3d}
REF=${AA_REF:-main}
DISTRO=debian
ROOT_MODE=auto          # ASSISTANT_ROOT: auto|yes|no, written to the PRoot's config.env
DRY=0 WITH_VR=1 WITH_MAP3D=0 WITH_CLAUDE=1 WITH_PHONE=1 PRINT_STAGE=0
LOG=${AA_LOG:-$HOME/android-assistant-install.log}
WARNINGS=()

usage() {
  sed -n '2,21p' "$0" 2>/dev/null | sed 's/^# \{0,1\}//' || true
  cat <<'EOF'

Options:
  --dry-run         print the steps, change nothing
  --ref REF         git branch or tag of android-assistant to check out (default: main)
  --root yes|no|auto  is the phone rooted? Written to ~/.config/android-assistant/config.env (default: auto)
  --no-vrassist     do not clone sparesparrow/vrassist
  --map3d           also install sparesparrow/map3d in /root/map3d (MCP server and skill)
  --no-claude       do not install Claude Code in the PRoot
  --skip-phone      skip phone-services ssh-key, agents/install.sh and phone-services ensure
  --print-stage     print the script that runs inside the PRoot and exit (for testing)
  -h, --help        this text
EOF
}

while [ $# -gt 0 ]; do
  case $1 in
    --dry-run) DRY=1 ;;
    --ref) REF=${2:?--ref needs a value}; shift ;;
    --root) ROOT_MODE=${2:?--root needs yes, no or auto}; shift
            case $ROOT_MODE in yes|no|auto) ;; *) echo "--root: yes, no or auto" >&2; exit 2 ;; esac ;;
    --no-vrassist) WITH_VR=0 ;;
    --map3d) WITH_MAP3D=1 ;;
    --no-claude) WITH_CLAUDE=0 ;;
    --skip-phone) WITH_PHONE=0 ;;
    --print-stage) PRINT_STAGE=1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown option: $1 (see --help)" >&2; exit 2 ;;
  esac
  shift
done

# ---------------------------------------------------------------------------------------------
# The script that runs INSIDE the Debian PRoot. Kept in a file in the rootfs and run as
# `bash file base|phone`, so nothing in it can swallow the installer's own stdin.
# ---------------------------------------------------------------------------------------------
stage_script() {
cat <<'STAGE'
#!/bin/bash
# android-assistant installer, PRoot side. Phases: base | phone. Env: AA_* set by install.sh.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
AA=/root/android-assistant
say()  { printf '\n==> %s\n' "$*"; }
warn() { printf 'WARN: %s\n' "$*" >&2; }

phase_base() {
  say "apt: update, upgrade, packages"
  # PRoot has no _apt sandbox user to drop to; without this apt prints a warning on every download
  echo 'APT::Sandbox::User "root";' >/etc/apt/apt.conf.d/01-proot
  apt-get update -q
  apt-get -y -q -o Dpkg::Options::=--force-confold upgrade
  apt-get -y -q --no-install-recommends install \
    git curl wget ca-certificates gnupg jq tmux nano less procps psmisc openssh-client openssh-server \
    python3 python3-venv python3-pip
  # nice to have: phone control (adb), microphone and speech (voice pipeline), offline TTS
  apt-get -y -q --no-install-recommends install adb || apt-get -y -q --no-install-recommends install android-tools-adb \
    || warn "no adb package: the droid CLI will report 'adb missing'"
  apt-get -y -q --no-install-recommends install sox libsox-fmt-pulse libsox-fmt-mp3 pulseaudio-utils espeak-ng ffmpeg \
    || warn "some audio packages failed (voice pipeline): apt install sox libsox-fmt-pulse libsox-fmt-mp3 pulseaudio-utils espeak-ng ffmpeg"

  if [ "${AA_CLAUDE:-1}" = 1 ]; then
    say "Claude Code"
    export PATH="$HOME/.local/bin:$PATH"
    if command -v claude >/dev/null 2>&1; then
      echo "claude already installed: $(claude --version 2>/dev/null || echo '?')"
    else
      for i in 1 2 3; do   # the download sometimes resets the connection on mobile data
        curl -fsSL https://claude.ai/install.sh | bash && break
        warn "native Claude installer failed (try $i of 3)"; sleep $((i * 5))
      done
      if ! command -v claude >/dev/null 2>&1; then
        warn "falling back to npm"
        apt-get -y -q --no-install-recommends install nodejs npm
        node -e 'process.exit(+process.versions.node.split(".")[0] >= 22 ? 0 : 1)' ||
          warn "Debian's Node $(node -v) is older than 22, which current Claude Code wants; re-run install.sh later for the native installer"
        npm install -g @anthropic-ai/claude-code
      fi
    fi
    claude --version || warn "claude is not runnable; see https://code.claude.com/docs/en/setup"
  fi

  say "git: android-assistant ($AA_REF)"
  sync_repo "$AA_REPO_AA" "$AA"
  git -C "$AA" checkout -q "$AA_REF" 2>/dev/null || warn "ref '$AA_REF' not found, staying on $(git -C "$AA" rev-parse --abbrev-ref HEAD)"
  git -C "$AA" merge --ff-only -q "origin/$AA_REF" 2>/dev/null || true
  if [ "${AA_VRASSIST:-1}" = 1 ]; then say "git: vrassist"; sync_repo "$AA_REPO_VR" /root/vrassist; fi

  say "android-assistant: venv and MCP server"
  [ -d "$AA/mcp/.venv" ] || python3 -m venv "$AA/mcp/.venv"
  "$AA/mcp/.venv/bin/pip" install -q --upgrade pip
  "$AA/mcp/.venv/bin/pip" install -q -r "$AA/mcp/requirements.txt" -r "$AA/voice/requirements.txt" \
    || warn "pip install failed (faster-whisper is the usual one); retry: $AA/mcp/.venv/bin/pip install -r $AA/mcp/requirements.txt -r $AA/voice/requirements.txt"
  if command -v claude >/dev/null 2>&1; then
    claude mcp get android-assistant >/dev/null 2>&1 ||
      claude mcp add -s user android-assistant -- "$AA/mcp/.venv/bin/python" "$AA/mcp/server.py"
    mkdir -p "$HOME/.claude/skills"
    ln -sfn "$AA/skill/android-assistant" "$HOME/.claude/skills/android-assistant"
    ln -sfn "$AA/skill/android-control"   "$HOME/.claude/skills/android-control"
    ln -sfn "$AA/skill/pico-headset"      "$HOME/.claude/skills/pico-headset"
    ln -sfn "$AA/skill/adb-restore"       "$HOME/.claude/skills/adb-restore"
  fi
  ln -sfn "$AA/phone" /root/phone
  ln -sfn "$AA/voice" /root/voice-assistant

  if [ "${AA_MAP3D:-0}" = 1 ]; then setup_map3d; fi

  say "Debian login profile and ASSISTANT_ROOT=$AA_ROOT"
  cat >/etc/profile.d/phone-services.sh <<'PROFILE'
# Installed by android-assistant/install.sh. Debian login: audio variables, claude on PATH, phone-services watcher.
export PULSE_SERVER=127.0.0.1 AUDIODRIVER=pulseaudio
# map3d's headset server defaults to 8791, which is mcp/remote.py's port
export MAP3D_HTTP_PORT=8793
case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) export PATH="$HOME/.local/bin:$PATH" ;; esac
# watch holds a lock, so a second copy exits at once
if [ -x /root/phone/phone-services ] && [ -z "${AA_NO_WATCH:-}" ]; then
  ( setsid /root/phone/phone-services watch >/dev/null 2>&1 & ) 2>/dev/null
fi
PROFILE
  if [ "$AA_ROOT" != auto ]; then
    mkdir -p "$HOME/.config/android-assistant"
    f="$HOME/.config/android-assistant/config.env"; touch "$f"
    grep -v '^ASSISTANT_ROOT=' "$f" >"$f.new" || true
    echo "ASSISTANT_ROOT=$AA_ROOT" >>"$f.new"; mv "$f.new" "$f"
  fi

  say "offline tests of the MCP server"
  (cd "$AA/mcp" && .venv/bin/python -m pytest -q -x) || warn "tests failed: the install is usable, but check 'cd $AA/mcp && .venv/bin/python -m pytest -q'"
}

# map3d next to android-assistant. Its HTTP port moves off 8791 (mcp/remote.py), and without the
# MIA venv its headset voice runs eleven.py with this repo's venv.
setup_map3d() {
  local dir=${AA_MAP3D_DIR:-/root/map3d}
  local envs=(-e MAP3D_HTTP_PORT=8793)
  say "git: map3d"
  apt-get -y -q --no-install-recommends install openssl iproute2 || warn "no openssl or iproute2: map3d cannot serve the headset"
  sync_repo "$AA_REPO_MAP3D" "$dir" || { warn "map3d clone failed, skipping it"; return 0; }
  [ -d "$dir/mcp/.venv" ] || python3 -m venv "$dir/mcp/.venv"
  "$dir/mcp/.venv/bin/pip" install -q "mcp>=2" pillow || { warn "map3d: pip install failed, skipping it"; return 0; }
  [ -x "${AA_MIA_PYTHON:-/root/mia-venv/bin/python}" ] || envs+=(-e "MAP3D_ELEVEN_PY=$AA/mcp/.venv/bin/python")
  if command -v claude >/dev/null 2>&1; then
    claude mcp get map3d >/dev/null 2>&1 ||
      claude mcp add -s user map3d "${envs[@]}" -- "$dir/mcp/.venv/bin/python" "$dir/mcp/server.py"
    mkdir -p "$HOME/.claude/skills"
    ln -sfn "$dir/skill/map3d" "$HOME/.claude/skills/map3d"
  fi
}

# sync_repo URL DIR: clone, or fast-forward an existing clone (never discards local changes)
sync_repo() {
  if [ -d "$2/.git" ]; then
    git -C "$2" fetch -q --all --tags
    git -C "$2" pull --ff-only -q || warn "$2: not fast-forwardable (local changes?), left as is"
  else
    git clone -q "$1" "$2"
  fi
}

phase_phone() {
  PS=/root/phone/phone-services
  [ -x "$PS" ] || { warn "phone-services missing, phase 'base' did not finish"; return 1; }
  say "phone-services ssh-key (PRoot key -> native Termux sshd)"
  "$PS" ssh-key
  say "agents: ~/.claude/agents, Termux wrappers, agent sshd"
  "$AA/agents/install.sh" || warn "agents/install.sh failed (is the native sshd on 127.0.0.1:8022 up?)"
  say "phone-services ensure and status"
  "$PS" ensure || true
  "$PS" status || true
}

case "${1:-base}" in
  base) phase_base ;;
  phone) phase_phone ;;
  *) echo "usage: $0 base|phone" >&2; exit 2 ;;
esac
STAGE
}

if [ "$PRINT_STAGE" = 1 ]; then stage_script; exit 0; fi

# ---------------------------------------------------------------------------------------------
# helpers (native Termux side)
# ---------------------------------------------------------------------------------------------
say()  { printf '\n\033[1m== %s\033[0m\n' "$*"; }
warn() { printf 'WARN: %s\n' "$*" >&2; WARNINGS+=("$*"); }
die()  { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
# run CMD...: echo it; in --dry-run stop there. stdin is /dev/null so no tool can eat a piped script.
run()  { printf '+ %s\n' "$*"; [ "$DRY" = 1 ] || "$@" </dev/null; }
# try CMD...: like run, but a failure is only a warning
try()  { run "$@" || warn "failed (continuing): $*"; }

[ "$DRY" = 1 ] && printf 'DRY RUN: nothing is changed.\n'
if [ "$DRY" = 0 ]; then
  mkdir -p "$(dirname "$LOG")"
  exec > >(tee -a "$LOG") 2>&1
  printf 'log: %s\n' "$LOG"
fi

# ---------------------------------------------------------------------------------------------
say "0/5 preflight"
check() { # check "message" cmd...: failure aborts, except in --dry-run, where it is a warning
  local msg=$1; shift
  if "$@"; then return 0; elif [ "$DRY" = 1 ]; then warn "$msg (ignored in --dry-run)"; else die "$msg"; fi
}
is_termux() { [ -n "${PREFIX:-}" ] && [ -d /data/data/com.termux ] && [ "$(id -u)" != 0 ]; }
check "this is not native Termux (need \$PREFIX, /data/data/com.termux, and not root). Run it in Termux, not in the PRoot." is_termux
[ "$(uname -m)" = aarch64 ] || warn "architecture is $(uname -m), not aarch64: untested"
free_kb=$(df -Pk "${PREFIX:-$HOME}" 2>/dev/null | awk 'NR==2{print $4}' || true)
[ "${free_kb:-0}" -ge 4000000 ] || warn "less than 4 GB free (${free_kb:-?} KB): Debian + Claude + venv need about 3 GB"
check "no network: cannot reach github.com" curl -fsI -m 15 -o /dev/null https://github.com
PREFIX=${PREFIX:-/data/data/com.termux/files/usr}     # only unset on a desktop --dry-run
command -v termux-wake-lock >/dev/null 2>&1 && [ "$DRY" = 0 ] && { termux-wake-lock || true; trap 'termux-wake-unlock 2>/dev/null || true' EXIT; }
echo "ref=$REF root=$ROOT_MODE vrassist=$WITH_VR map3d=$WITH_MAP3D claude=$WITH_CLAUDE phone=$WITH_PHONE"

# ---------------------------------------------------------------------------------------------
say "1/5 Termux: update, dependencies, storage, sshd"
export DEBIAN_FRONTEND=noninteractive
run apt-get update -q
run apt-get -y -q -o Dpkg::Options::=--force-confold upgrade
# git, ssh, proot(-distro) for Debian; termux-api is the CLI half (the Termux:API app is separate, F-Droid)
run apt-get -y -q -o Dpkg::Options::=--force-confold install \
  git openssh curl wget jq tmux vim procps openssl proot proot-distro termux-api
[ -d "$HOME/storage" ] || try termux-setup-storage     # shows an Android permission dialog
run mkdir -p "$HOME/bin" "$HOME/.termux" "$HOME/.ssh"
run chmod 700 "$HOME/.ssh"
# allow-external-apps lets Tasker's RUN_COMMAND and Termux:Tasker start Termux scripts. setup-termux.sh
# (step 4) writes the rest of termux.properties; the line itself is set here, once, at the top.
props=$HOME/.termux/termux.properties
if [ "$DRY" = 1 ]; then echo "+ set allow-external-apps = true in $props"
elif ! grep -q '^allow-external-apps *= *true' "$props" 2>/dev/null; then
  touch "$props"
  { echo 'allow-external-apps = true'; grep -v '^#\? *allow-external-apps' "$props" || true; } >"$props.new"
  mv "$props.new" "$props"
fi
try termux-reload-settings
run ssh-keygen -A                                      # sshd host keys; no-op when present

# ---------------------------------------------------------------------------------------------
say "2/5 proot-distro: $DISTRO"
rootfs=""
find_rootfs() {
  rootfs=""
  local d
  for d in "$PREFIX/var/lib/proot-distro/containers/$DISTRO/rootfs" "$PREFIX/var/lib/proot-distro/installed-rootfs/$DISTRO"; do
    [ -d "$d/root" ] && { rootfs=$d; return 0; }
  done
  return 1
}
if find_rootfs; then echo "$DISTRO already installed: $rootfs"; else run proot-distro install "$DISTRO"; fi
if [ "$DRY" = 0 ]; then find_rootfs || die "proot-distro did not create the $DISTRO rootfs"; else rootfs=$PREFIX/var/lib/proot-distro/containers/$DISTRO/rootfs; fi

# pd CMD...: run CMD in the PRoot as root, with Termux's app dir bound so termux-am (intents) works inside
pd() {
  local apps=/data/data/com.termux/files/apps bind=()
  [ -d "$apps" ] && bind=(--bind "$apps:$apps")
  proot-distro login "$DISTRO" --shared-tmp "${bind[@]}" -- "$@"
}
run_stage() { # run_stage PHASE
  local f=$rootfs/root/.aa-install-stage.sh
  if [ "$DRY" = 1 ]; then echo "+ (PRoot) bash /root/.aa-install-stage.sh $1   # $(stage_script | wc -l) lines, see --print-stage"; return 0; fi
  stage_script >"$f"; chmod 700 "$f"
  pd env AA_REPO_AA="$REPO_AA" AA_REPO_VR="$REPO_VR" AA_REF="$REF" AA_ROOT="$ROOT_MODE" \
     AA_VRASSIST="$WITH_VR" AA_MAP3D="$WITH_MAP3D" AA_REPO_MAP3D="$REPO_MAP3D" AA_CLAUDE="$WITH_CLAUDE" bash /root/.aa-install-stage.sh "$1" </dev/null
  local rc=$?
  rm -f "$f"
  return $rc
}

say "3/5 Debian PRoot: packages, Claude Code, repos, MCP server"
run_stage base || die "the PRoot stage failed; fix the error above and run install.sh again (it resumes)"

# ---------------------------------------------------------------------------------------------
say "4/5 Termux: wrappers, properties, shortcuts, boot script, loopback sshd"
setup=$rootfs/root/android-assistant/phone/termux/setup-termux.sh
if [ "$DRY" = 1 ] || [ -f "$setup" ]; then try sh "$setup"; else warn "setup-termux.sh not found in the clone (old ref '$REF'?): skipped"; fi
# the sshd that Claude in the PRoot uses to reach native Termux (key only, loopback only)
if ! pgrep -x sshd >/dev/null 2>&1; then
  try sshd -p 8022 -o ListenAddress=127.0.0.1 -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no
fi

say "5/5 Debian: phone-services and agents"
if [ "$WITH_PHONE" = 1 ]; then try run_stage phone; else echo "skipped (--skip-phone)"; fi

# ---------------------------------------------------------------------------------------------
say "done"
if [ "${#WARNINGS[@]}" -gt 0 ]; then
  printf 'Warnings (%d):\n' "${#WARNINGS[@]}"; printf '  - %s\n' "${WARNINGS[@]}"
fi
cat <<'EOF'

Left for you (nothing here can do it for you):
  1. Log in to Claude Code:        cc        (then /login; your own account, no API key is stored)
  2. Plugin apps from the SAME source as Termux (F-Droid): Termux:API, Termux:Boot, Termux:Tasker,
     Termux:Widget. Open Termux:Boot once. Mixed sources are refused; see phone/termux/README.md.
  3. Tasker: grant RUN_COMMAND:    adb shell pm grant net.dinglisch.android.taskerm com.termux.permission.RUN_COMMAND
  4. adb on loopback (needed for screen control; root or Wireless debugging): phone/README.md
  5. ElevenLabs key (voice):       phone/set-elevenlabs-key.sh      (never committed)
  6. Rooted phone: sudo sh ~/phone/setup-boot.sh in native Termux; otherwise re-run with --root no.
Check:  ps-status   (alias, after a new Termux session)   |   debian -- /root/phone/phone-services status
Logs:   ~/android-assistant-install.log
EOF
