---
name: adb-restore
description: Get the phone's adb link (127.0.0.1:5555) back when it drops. Use whenever phone-services status shows "adb : DOWN", port 5555 is closed or refused, droid or phone_status reports no adb backend or an offline or unauthorized device, phone screen tools suddenly stop working, or screen control, mic and voice all went quiet after a reboot or an adbd restart, even if the user only says "the phone stopped responding" or "nefunguje adb". Not for the Pico headset's link (use pico-headset).
---

# Restore the adb link

Screen control, notifications and the mic server all go through adb to this phone on
`127.0.0.1:5555` (`DROID_SERIAL` overrides it). `adbd` restarts on every lock and unlock
(`../android-assistant/references/ops.md`), so a drop of a few seconds is normal and heals itself.
A link that stays down needs the steps below. As soon as `status` shows `adb : OK`, skip to step 4.

This link is how you see and tap the screen, so while it is down you have only a shell. Do not try
screen tools to fix it.

## 1. Look

```bash
/root/phone/phone-services status
```

The `adb` line says which case this is, and the `native` line says whether PRoot can reach Termux
(`/root/phone/phone-services native <cmd>`), which works without adb.

| `adb` line | Meaning | Go to |
|---|---|---|
| `OK` | nothing to restore; if something else is down, step 4 brings it back | 4 |
| `DOWN (port 5555 open)` | adbd is listening but refuses or lost this client | 2 |
| `DOWN (port 5555 closed)` | adbd is not listening on TCP | 3 |

A different port or address in that line means `DROID_SERIAL` is set. A port from the Wireless
debugging screen changes at every reboot, so a stale one looks exactly like a closed port.

## 2. Port open

```bash
/root/phone/phone-services ensure
adb devices
```

- `unauthorized`: the user has to accept the "Allow USB debugging" prompt on the phone.
- `offline`: `adb disconnect 127.0.0.1:5555 && adb connect 127.0.0.1:5555`.

Name the serial in every command. A headset or emulator may also be attached, and `adb kill-server`
would drop their links too.

## 3. Port closed

Run `/root/phone/phone-services ensure` once and wait ten seconds: it may only be a restart in progress.
`ensure` prints nothing; what it did is in `/root/phone/logs/ensure.log`.
Still closed means something has to put adbd back on TCP, which needs either root or Wireless
debugging. Unless the user already said which, check `ASSISTANT_ROOT` in
`~/.config/android-assistant/config.env`, or `/root/phone/phone-services native 'command -v su'` (adb cannot
answer this while it is down).

### Rooted

Both commands below run as root (`sudo` here is Magisk `su`) and restart adbd. Show both and get one
yes before running either. The user may also have to approve a Magisk prompt on the phone.

A headless run (voice turn, Tasker, agent sshd) runs neither. Say in one sentence that screen control
needs a fix with root, and to ask again in a terminal session. Do not read commands aloud.

1. The boot script, if installed:
   ```bash
   /root/phone/phone-services native 'sudo sh /data/adb/service.d/99-droid-adb.sh'
   ```
2. If the script is missing (this repository does not install it), or the port is still closed,
   set the TCP port again as well:
   ```bash
   /root/phone/phone-services native 'su -c "setprop service.adb.tcp.port 5555; stop adbd; start adbd"'
   ```

### Not rooted (or su is refused)

Only the user can do this, on the phone. It needs Android 11 or newer, Wi-Fi and Developer options.
Give them these steps:

1. Settings > Developer options > Wireless debugging: on. Note the port on that screen.
2. First time only: tap "Pair device with pairing code". The code disappears if the dialog closes,
   so use split screen with the terminal, and run `adb pair 127.0.0.1:<pairing port>` there.
3. ```bash
   adb connect 127.0.0.1:<port from step 1>
   adb -s 127.0.0.1:<that port> tcpip 5555
   adb connect 127.0.0.1:5555
   ```

Port 5555 is then reachable from the Wi-Fi network too (only authorised adb keys get in), so do not
do this on a network you do not trust. It closes at the next reboot.

### `native` is down too

PRoot has no way out. Ask the user to open a new Termux session (it starts `sshd`), then start over
at step 1.

## 4. Bring the rest back and confirm

```bash
/root/phone/phone-services ensure
/root/phone/phone-services status
```

The mic server dies with adbd. `ensure` restarts it as a child of adb, which dies at the next
restart. For one that lasts, the user runs `/root/phone/phone-services pa-restart` in a terminal (rooted only).

Report what was wrong, what fixed it, and the `status` output. If it is still down, report the
exact error and stop; repeating the same commands will not change the result.
