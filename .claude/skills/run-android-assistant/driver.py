#!/usr/bin/env python3
"""Run android-assistant with no phone: the real MCP server, droid CLI, HTTP trigger and
assistant.sh, with adb, claude and ElevenLabs replaced by stubs in a temp sandbox.

  driver.py smoke                          end-to-end check of everything below; exit 1 on failure
  driver.py tools                          list the MCP tools
  driver.py call TOOL JSON [TOOL JSON...]  call tools in one server session
  driver.py droid ARGS...                  the droid CLI against the fake phone
  driver.py voice TEXT                     POST /ask to the HTTP trigger, then GET /status

--screen FILE (before the command): what the fake phone shows. FILE is uiautomator XML, or a
droid node list such as mcp/fixtures/chatbots/*/*.json.  --keep: keep the sandbox.
"""
import asyncio, json, os, shutil, socket, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
from xml.sax.saxutils import quoteattr

ROOT = Path(__file__).resolve().parents[3]
PY = ROOT / "mcp/.venv/bin/python"
DROID = ROOT / "skill/android-control/scripts/droid"
REPLY = "Stub reply: the lights are on."

FAKE_ADB = r'''#!/usr/bin/env python3
import base64, os, sys
sb = os.environ["FAKE_PHONE"]
args = sys.argv[1:]
if args[:1] == ["-s"]:
    args = args[2:]
if args[:1] != ["shell"]:
    sys.exit(0)
cmd = " ".join(args[1:])
with open(sb + "/adb.log", "a") as f:
    f.write(cmd + "\n")
if cmd == "id":
    print("uid=2000(shell)")
elif "uiautomator dump" in cmd:
    sys.stdout.write(open(sb + "/screen.xml").read())
elif "mCurrentFocus" in cmd:
    print("mCurrentFocus=Window{1 u0 com.example.fake/.Main}")
elif cmd.startswith("screencap"):
    sys.stdout.buffer.write(base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="))
elif "dumpsys battery" in cmd:
    print("  level: 80\n  status: 2")
'''

STUB_CLAUDE = f'''#!/bin/sh
printf '%s\\n' "$@" > "$FAKE_PHONE/claude.args"
echo '{{"type":"system","subtype":"init","model":"stub","session_id":"stub-session"}}'
echo '{{"type":"result","subtype":"success","is_error":false,"result":"{REPLY}","session_id":"stub-session"}}'
'''
STUB_ELEVEN = '#!/bin/sh\n[ "$1" = tts ] && { cat >/dev/null; echo mp3 >"$2"; }\n'

DEFAULT_NODES = [{"text": "Fake phone", "id": "title", "cls": "TextView", "x": 540, "y": 200},
                 {"text": "OK", "id": "ok", "cls": "Button", "click": True, "x": 540, "y": 900},
                 {"text": "", "id": "input", "cls": "EditText", "click": True, "x": 540, "y": 1200}]


def to_xml(nodes):
    out = ["<?xml version='1.0' encoding='UTF-8'?><hierarchy>"]
    for n in nodes:
        x, y = n["x"], n["y"]
        attrs = {"text": n.get("text", ""), "content-desc": n.get("desc", ""), "resource-id": n.get("id", ""),
                 "class": "android.widget." + n.get("cls", "View"), "package": n.get("pkg", "com.example.fake"),
                 "clickable": str(bool(n.get("click"))).lower(), "bounds": f"[{x-1},{y-1}][{x+1},{y+1}]"}
        out.append("<node " + " ".join(f"{k}={quoteattr(v)}" for k, v in attrs.items()) + "/>")
    return "".join(out) + "</hierarchy>"


def script(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)
    path.chmod(0o755)


def sandbox(screen):
    sb = Path(tempfile.mkdtemp(prefix="aa-run-"))
    bin_ = sb / "bin"
    script(bin_ / "adb", FAKE_ADB)
    script(bin_ / "claude", STUB_CLAUDE)
    for name in ("phone-services", "mosquitto_pub"):
        script(bin_ / name, f'#!/bin/sh\necho "{name} $*" >> "$FAKE_PHONE/adb.log"\necho "{name}: stub"\n')
    if screen:
        text = Path(screen).read_text()
        xml = text if text.lstrip().startswith("<?xml") else to_xml(json.loads(text))
    else:
        xml = to_xml(DEFAULT_NODES)
    (sb / "screen.xml").write_text(xml)
    (sb / "adb.log").touch()
    env = {**os.environ,
           "PATH": f"{bin_}:{os.environ['PATH']}", "HOME": str(sb), "FAKE_PHONE": str(sb),
           "DROID": str(DROID), "DROID_BACKEND": "adb", "DROID_OUT": str(sb / "droid"),
           "PHONE_SERVICES": str(bin_ / "phone-services"), "ASSISTANT_STATE": str(sb / "state"),
           "VA_LOCK_FILE": str(sb / "turn.lock"), "RECORDINGS_DIR": str(sb / "recordings")}
    return sb, env


async def mcp_session(env, fn):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=str(PY), args=[str(ROOT / "mcp/server.py")], env=env)
    async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        return await fn(s)


async def call(s, name, args):
    res = await s.call_tool(name, args)
    return "\n".join(c.text if c.type == "text" else f"<{c.type}: {len(c.data)} base64 chars>" for c in res.content)


def voice(sb, env, text):
    """The real http_trigger.py and assistant.sh, from a copy so eleven.py can be stubbed."""
    for d in ("voice", "router"):
        shutil.copytree(ROOT / d, sb / d, ignore=shutil.ignore_patterns("state", "logs", "__pycache__"))
    script(sb / "voice/eleven.py", STUB_ELEVEN)
    (sb / "prompt.json").write_text(json.dumps({"content": "stub prompt"}))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {**env, "VA_HTTP_PORT": str(port),
           "VA_OUT_DIR": str(sb / "out"), "VA_PROMPT_FILE": str(sb / "prompt.json"), "VA_CLAUDE_CWD": str(sb),
           "VA_PYTHON": str(PY), "ELEVENLABS_API_KEY": "stub", "CLIPHIST_TOKEN_FILE": str(sb / "none")}
    # VA_STATE_DIR / VA_LOG_DIR stay unset: assistant.sh always logs next to itself, and /status reads there.
    for k in ("VA_STATE_DIR", "VA_LOG_DIR", "VA_PHASE_FILE", "VA_TURN_LOCKED"):
        env.pop(k, None)
    (sb / "voice/state").mkdir()
    (sb / "voice/state/http-token").write_text("T")
    srv = subprocess.Popen([str(PY), "-I", str(sb / "voice/http_trigger.py")], env=env)

    def req(path, data=None):
        r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, headers={"X-Token": "T"})
        with urllib.request.urlopen(r, timeout=30) as res:
            return res.read().decode().strip()

    try:
        for _ in range(50):
            try:
                req("/health")
                break
            except OSError:
                time.sleep(0.1)
        mp3 = req("/ask?new=1", json.dumps({"text": text}).encode())
        return mp3, json.loads(req("/status"))
    finally:
        srv.terminate()
        srv.wait(timeout=10)


def check(label, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + label + ("" if ok else f"\n{detail}"))
    if not ok:
        sys.exit(1)


def smoke(sb, env):
    async def flow(s):
        names = [t.name for t in (await s.list_tools()).tools]
        check(f"server starts and lists {len(names)} tools", "screen" in names and "act" in names, names)
        out = await call(s, "screen", {})
        check("screen reads the fake phone through droid", "'Fake phone'" in out, out)
        out = await call(s, "act", {"action": "tap", "target": "OK"})
        check("act taps the element", "input tap 540 900" in (sb / "adb.log").read_text(), out)
        out = await call(s, "screen", {"mode": "shot"})
        check("screenshot comes back as an image", out.startswith("<image"), out)
        out = await call(s, "run_tasker_task", {"name": "Claude Say"})
        check("Tasker task asks before running",
              "NEEDS CONFIRMATION" in out and "am broadcast" not in (sb / "adb.log").read_text(), out)
        token = out.split('confirm="')[1].split('"')[0]
        out = await call(s, "run_tasker_task", {"name": "Claude Say", "confirm": token})
        check("Tasker task runs with the token", "am broadcast" in (sb / "adb.log").read_text(), out)

    asyncio.run(mcp_session(env, flow))
    mp3, status = voice(sb, env, "are the lights on?")
    check("voice turn returns an mp3 path", mp3.endswith(".mp3") and Path(mp3).is_file(), mp3)
    check("status shows the reply", status.get("reply") == REPLY, status)
    args = (sb / "claude.args").read_text()
    check("claude gets --permission-mode dontAsk and --strict-mcp-config",
          "dontAsk" in args and "--strict-mcp-config" in args, args)


def main():
    argv, screen, keep = sys.argv[1:], None, False
    while argv and argv[0].startswith("--"):
        flag = argv.pop(0)
        if flag == "--screen" and argv:
            screen = argv.pop(0)
        elif flag == "--keep":
            keep = True
        else:
            sys.exit(__doc__)
    if not argv:
        sys.exit(__doc__)
    cmd, rest = argv[0], argv[1:]
    if not PY.exists():
        sys.exit(f"missing {PY}: see SKILL.md, Setup")
    if cmd in ("smoke", "tools", "call") and Path(sys.executable) != PY:
        os.execv(PY, [str(PY), __file__, *sys.argv[1:]])
    sb, env = sandbox(screen)
    try:
        if cmd == "smoke":
            smoke(sb, env)
        elif cmd == "tools":
            async def fn(s):
                for t in (await s.list_tools()).tools:
                    print(t.name, "-", (t.description or "").split("\n")[0])
            asyncio.run(mcp_session(env, fn))
        elif cmd == "call" and rest and len(rest) % 2 == 0:
            async def fn(s):
                for name, args in zip(rest[::2], rest[1::2]):
                    print(f"=== {name} {args}\n{await call(s, name, json.loads(args))}")
            asyncio.run(mcp_session(env, fn))
            print("=== adb.log\n" + (sb / "adb.log").read_text(), end="")
        elif cmd == "droid":
            rc = subprocess.run([sys.executable, str(DROID), *rest], env=env).returncode
            sys.exit(rc)
        elif cmd == "voice" and rest:
            mp3, status = voice(sb, env, " ".join(rest))
            print(mp3, json.dumps(status, indent=1), sep="\n")
        else:
            sys.exit(__doc__)
    finally:
        if keep:
            print(f"sandbox kept: {sb}", file=sys.stderr)
        else:
            shutil.rmtree(sb, ignore_errors=True)


if __name__ == "__main__":
    main()
