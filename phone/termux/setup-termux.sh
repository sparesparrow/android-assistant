#!/data/data/com.termux/files/usr/bin/sh
# Set up NATIVE Termux for android-assistant: wrappers, preferences, widget shortcuts, boot script,
# Tasker permissions and Android-visible links into the Debian PRoot. Idempotent: managed blocks are
# replaced, never duplicated, and nothing outside them is touched.
#
#   From the PRoot:  /root/phone/phone-services native sh \
#       /data/data/com.termux/files/usr/var/lib/proot-distro/containers/debian/rootfs/root/android-assistant/phone/termux/setup-termux.sh
#   From Termux:     sh $PREFIX/var/lib/proot-distro/containers/debian/rootfs/root/android-assistant/phone/termux/setup-termux.sh
set -eu
SRC=$(cd "$(dirname "$0")" && pwd)
ROOTFS=$PREFIX/var/lib/proot-distro/containers/debian/rootfs

# put_block FILE SNIPPET TAG: replace the ">>> TAG >>>" .. "<<< TAG <<<" block of FILE (or append it)
put_block() {
  touch "$1"
  awk -v t="$3" 'index($0, ">>> " t " >>>") {skip=1} !skip {print} index($0, "<<< " t " <<<") {skip=0}' "$1" >"$1.new"
  cat "$2" >>"$1.new"
  mv "$1.new" "$1"
}
# install_dir SRCDIR DESTDIR: copy the regular files, executable, owner only
install_dir() {
  mkdir -p "$2"; chmod 700 "$2"
  for f in "$1"/*; do
    if [ -f "$f" ]; then cp "$f" "$2/"; chmod 700 "$2/$(basename "$f")"; fi
  done
}

mkdir -p "$HOME/bin" "$HOME/.termux"
for f in "$SRC"/bin/*; do cp "$f" "$HOME/bin/"; chmod 755 "$HOME/bin/$(basename "$f")"; done
echo "bin: $(ls "$SRC/bin" | tr '\n' ' ')"

# allow-external-apps is what lets Tasker's RUN_COMMAND and Termux:Tasker start Termux scripts
grep -q '^allow-external-apps *= *true' "$HOME/.termux/termux.properties" 2>/dev/null ||
  echo 'allow-external-apps = true' >>"$HOME/.termux/termux.properties"
put_block "$HOME/.termux/termux.properties" "$SRC/termux.properties.snippet" android-assistant
put_block "$HOME/.bashrc" "$SRC/bashrc.snippet" phone-services
put_block "$HOME/.bashrc" "$SRC/dev.bashrc.snippet" "android-assistant dev"
echo "termux.properties and .bashrc blocks written"

install_dir "$SRC/shortcuts" "$HOME/.shortcuts"
install_dir "$SRC/shortcuts/tasks" "$HOME/.shortcuts/tasks"
install_dir "$SRC/tasker" "$HOME/.termux/tasker"
install_dir "$SRC/boot" "$HOME/.termux/boot"
# Termux:Tasker refuses a scripts dir other apps could write to
chmod 700 "$HOME/.termux/tasker" "$HOME"/.termux/tasker/* 2>/dev/null || true
echo "shortcuts: $(ls "$HOME/.shortcuts" | tr '\n' ' ')| boot: $(ls "$HOME/.termux/boot" | tr '\n' ' ')"

# Reachable from Android's Files app (Termux's DocumentsProvider shows $HOME) and from Termux itself
[ -d "$ROOTFS" ] && {
  ln -sfn "$ROOTFS" "$HOME/debian-rootfs"
  [ -d "$ROOTFS/root/android-assistant" ] && ln -sfn "$ROOTFS/root/android-assistant" "$HOME/android-assistant"
  echo "links: ~/debian-rootfs ~/android-assistant"
}

command -v termux-reload-settings >/dev/null 2>&1 && termux-reload-settings && echo "settings reloaded"
echo done
