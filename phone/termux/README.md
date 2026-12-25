# Native Termux setup

`setup-termux.sh` configures **native Termux** (outside the Debian PRoot) for android-assistant. It is
idempotent: managed blocks (`>>> name >>>` … `<<< name <<<`) are replaced, nothing else is touched.

```bash
# from the PRoot
/root/phone/phone-services native sh \
  /data/data/com.termux/files/usr/var/lib/proot-distro/containers/debian/rootfs/root/android-assistant/phone/termux/setup-termux.sh
```

| What | Where it lands |
|---|---|
| `cc`, `debian` wrappers | `~/bin` |
| extra keys, 10 000 scrollback rows, `allow-external-apps` (Tasker `RUN_COMMAND`) | `~/.termux/termux.properties` |
| native sshd on 127.0.0.1:8022, `deb`/`aa` aliases | `~/.bashrc` |
| Termux:Widget shortcuts (`Claude`, `Remote-control`, `Debian`, `Phone-status`, `Update-termux`, background `tasks/Ensure-phone-services`) | `~/.shortcuts` |
| Tasker target `remote-control` (starts Remote Control, see `docs/join-agent.md`) | `~/.termux/tasker` |
| Termux:Boot script: wake lock, sshd, `phone-services watch` | `~/.termux/boot` |
| `~/debian-rootfs`, `~/android-assistant` links | visible in Android's Files app under Termux (its DocumentsProvider shows `$HOME`) |

## Plugin apps: F-Droid, not GitHub
Termux:API, Boot, Tasker, Widget, Styling and Float share Termux's Android user id, so they must carry
**the same signing certificate** as the installed Termux. The F-Droid Termux build (`22:8F:B2:CF…`) and
the GitHub builds (`B6:DA:01:48…`) differ: mixing them is refused, and switching Termux between sources
means uninstalling it, which wipes `/data/data/com.termux` including the PRoot. Install the plugins
from the same source as Termux, and compare `keytool -printcert` of the APK with the installed one.

## Android side (adb, no root)
```bash
adb shell pm grant net.dinglisch.android.taskerm com.termux.permission.RUN_COMMAND   # Tasker -> Termux
for p in com.termux com.termux.boot com.termux.tasker com.termux.api com.termux.widget; do
  adb shell "cmd deviceidle whitelist +$p; cmd appops set $p RUN_ANY_IN_BACKGROUND allow"; done
adb shell cmd appops set com.termux SYSTEM_ALERT_WINDOW allow   # open sessions from the background
```
Open Termux:Boot once after installing it, or Android never delivers `BOOT_COMPLETED` to it.
Root (`su`, `tsu`) stays a human step at a terminal: headless callers never run su.
