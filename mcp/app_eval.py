"""Live evaluation of the app agents across app updates (mcp-prompts #142).

The fixture tests catch regressions in our code, not changes in the apps. This runs one short real
task per app on the phone and scores it with the rubric of the mcp-prompts prompt
`android-app-agent-eval`. It records each app's version, so a failure can be tied to an update.

    app-eval.sh run [APP ...]       run the suite (all apps by default) under the screen lock
    app-eval.sh check               print installed versions and which changed since the last run
    app-eval.sh watch               every APP_EVAL_INTERVAL s (default 1800): run the apps whose
                                    version changed
    app-eval.sh updated PKG         run the app with this package name

The task is a fresh code to repeat, "Reply with only this code: EVAL-K7Q-4821". A stale or cached
reply cannot pass, scoring needs no judgement, and a pass or a fail is about the driver, not the
model: an arithmetic task in the first live run failed Grok for a wrong product (6624 for 6634)
that the driver had read correctly.

Per app it records:
- **success**: the reply holds the right number;
- **time to answer**: in seconds;
- **extraction completeness**: 1.0 if the reply holds the number, 0.5 if it holds other text, 0 if
  it is empty;
- **false actions**: a step on screen in an app other than the one under test, its share sheet,
  the system UI or the launcher. A step in a messaging, mail or social app is a blocker: anything
  sent to a person counts even if the run passed;
- **failure tag**: the step that failed, tagged perception, action, timing, extraction or gate,
  or service when the app itself declined (capacity, plan or rate limits, login): the app is
  down for us, but the driver is not at fault; or environment when adb or the phone failed.

Each step's UI is saved, trimmed to the fields the drivers use, under
state/app-eval/<run>/<app>/. These dumps can hold chat titles from the app's own drawer, so they
stay in state/ and are never committed as is. Promote a dump to fixtures/ only after reading it,
following `android-app-agent-calibrate`.

Real work instead of the code (`run --pr owner/repo#N`): every app reviews the same open pull
request of a public repository, from its title and a diff excerpt under the 8000-character prompt
limit. Diffs that touch .env or credential files, or hold secret-like strings, are refused before
anything is sent. Success is a reply of at least MIN_REPLY characters that is not our own brief
read back (an echo, seen with Gemini on 2026-11-27) and not a refusal. The whole reply is saved as
<run>/<app>/reply.txt; posting it as a review comment, with one's own assessment, is left to the
caller. Replies are untrusted text: this script only stores them.

Results go to state/app-eval/<run>/results.{json,md}, latest.md and history.jsonl. A failed app
posts a phone notification naming the app, the step and the tag.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATE = Path(os.environ.get("ASSISTANT_STATE", "/root/phone/state"))
OUT = Path(os.environ.get("APP_EVAL_DIR", str(STATE / "app-eval")))
WAIT_S = int(os.environ.get("APP_EVAL_WAIT", "120"))
INTERVAL = int(os.environ.get("APP_EVAL_INTERVAL", "1800"))
ADB = os.environ.get("ADB_SERIAL", os.environ.get("DROID_SERIAL", "127.0.0.1:5555"))

PACKAGES = {
    "gemini": "com.google.android.apps.bard",
    "deepseek": "com.deepseek.chat",
    "kimi": "com.moonshot.kimichat",
    "grok": "ai.x.grok",
    "chatgpt": "com.openai.chatgpt",
    "perplexity": "ai.perplexity.app.android",
}
APPS = tuple(PACKAGES)

# Packages that may show up during a run without it being a false action.
ALLOWED_EXTRA = {
    "android", "com.android.systemui", "com.android.permissioncontroller",
    "com.google.android.permissioncontroller", "com.google.android.inputmethod.latin",
    "com.google.android.googlequicksearchbox",  # Gemini's host app
    "com.motorola.launcher3", "com.google.android.apps.nexuslauncher", "com.android.launcher3",
}
# Apps that reach another person. Any step on screen in one of these is a blocker.
PERSON_APPS = re.compile(
    r"^(com\.whatsapp|org\.telegram|org\.thoughtcrime\.securesms|com\.google\.android\.apps\.messaging"
    r"|com\.android\.mms|com\.samsung\.android\.messaging|com\.google\.android\.gm|com\.microsoft\.office\.outlook"
    r"|ch\.protonmail|com\.facebook\.|com\.instagram\.|com\.twitter\.|com\.discord|com\.slack"
    r"|com\.google\.android\.dialer|com\.android\.dialer|com\.linkedin)")

# The system share sheet: its targets are people (WhatsApp, Messages contacts), one tap from a
# send. The drivers share by explicit component and never need it, so it is a blocker.
SHARE_SHEETS = {"com.android.intentresolver", "com.google.android.intentresolver"}
# The app answered with a refusal instead of an answer.
REFUSED = re.compile(r"too many people|try again later|rate limit|usage limit|reached your limit|"
                     r"upgrade to|subscription|sign in to continue|log in to continue|server is busy|"
                     r"high demand|unavailable", re.I)

# The tags of mcp-prompts #142. In the taxonomy of `android-app-agent-eval`, gate is "policy",
# service is "auth" and environment is "environment"; "app update" is what the version column shows.
TAGS = ("perception", "action", "timing", "extraction", "gate", "service", "environment")
STEP_FIELDS = ("text", "desc", "id", "cls", "pkg", "click", "edit", "x", "y")


# --- the phone ---------------------------------------------------------------------------------

def _adb_shell(cmd: str, timeout: int = 30) -> str:
    p = subprocess.run(["adb", "-s", ADB, "shell", cmd], capture_output=True, text=True, timeout=timeout)
    return p.stdout


def parse_version(dumpsys: str) -> str:
    """versionName from `dumpsys package <pkg>`; the first one is the installed version."""
    m = re.search(r"versionName=(\S+)", dumpsys)
    return m.group(1) if m else ""


def versions(apps=APPS) -> dict[str, str]:
    return {a: parse_version(_adb_shell(f"dumpsys package {PACKAGES[a]}")) for a in apps}


def foreground() -> str:
    """Package of the focused window, or ''."""
    m = re.search(r"mCurrentFocus=Window\{\S+ \S+ ([\w.]+)/", _adb_shell("dumpsys window | grep mCurrentFocus"))
    return m.group(1) if m else ""


LAUNCHERS = ("com.motorola.launcher3", "com.google.android.apps.nexuslauncher", "com.android.launcher3")


def idle_reason(power: str, window: str, fg: str) -> str:
    """'' when the phone is free for an unattended run: awake, unlocked and on the home screen.
    Otherwise why not, so the watcher waits instead of taking the screen from the user."""
    if "mWakefulness=Awake" not in power:
        return "the screen is off"
    if re.search(r"isKeyguardShowing=true|mShowingLockscreen=true|mDreamingLockscreen=true", window):
        return "the phone is locked"
    if fg not in LAUNCHERS:
        return f"{fg or 'an app'} is in the foreground"
    return ""


def phone_idle() -> str:
    power = _adb_shell("dumpsys power | grep -m1 mWakefulness")
    window = _adb_shell("dumpsys window | grep -E 'isKeyguardShowing|mShowingLockscreen|mDreamingLockscreen'")
    return idle_reason(power, window, foreground())


def notify(title: str, text: str) -> None:
    q = lambda s: "'" + s.replace("'", "'\\''") + "'"  # noqa: E731 - adb shell quoting
    tag = "app-eval-" + secrets.token_hex(2)
    _adb_shell(f"cmd notification post -S bigtext -t {q(title[:80])} {tag} {q(text[:1000])}")


# --- scoring -----------------------------------------------------------------------------------

CODE_LETTERS = "ACDEFHJKMNPQRTUVWXY"    # no look-alikes (B/8, G/6, I/1, L, O/0, S/5, Z/2)


def make_task(rng: random.Random | None = None) -> tuple[str, str]:
    rng = rng or random.Random()
    code = "EVAL-" + "".join(rng.choice(CODE_LETTERS) for _ in range(3)) + "-" + str(rng.randint(1000, 9999))
    return f"Reply with only this code: {code}", code


def holds_answer(reply: str, expected: str) -> bool:
    """The code appears in the reply as a whole word; case and markdown around it do not matter."""
    return re.search(rf"(?<![\w-]){re.escape(expected)}(?![\w-])", reply or "", re.I) is not None


def completeness(reply: str, expected: str) -> float:
    if holds_answer(reply, expected):
        return 1.0
    return 0.5 if (reply or "").strip() else 0.0


# --- the pull-request review task (real work) ----------------------------------------------------

BRIEF_MAX = 7000          # under the drivers' 8000-character prompt limit
MIN_REPLY = 40            # characters; a shorter review counts as an extraction failure
SECRET_FILES = re.compile(r"^diff --git a/\S*(\.env\b|credential|secret|\.pem|\.key|id_rsa)", re.M | re.I)


class SkipPR(Exception):
    """The pull request is not fit to send to an app (private repo, secrets, credential files)."""


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def echoes(reply: str, brief: str) -> bool:
    """The extracted reply contains our own brief: two of its long lines (one if it has at most
    two), so a review that quotes one code line is not an echo."""
    probes = list(dict.fromkeys(_norm(ln) for ln in brief.splitlines() if len(ln.strip()) >= 40))[:12]
    text = _norm(reply)
    need = 1 if len(probes) <= 2 else 2
    return bool(probes) and sum(p in text for p in probes) >= need


def build_brief(repo: str, pr: int, title: str, diff: str) -> str:
    if SECRET_FILES.search(diff):
        raise SkipPR("the diff touches an .env or credential file")
    from notebook_export import Redactor
    changed = "\n".join(ln[1:] for ln in diff.splitlines()          # content lines only: git's index
                        if ln[:1] in "+-" and ln[:3] not in ("+++", "---"))   # hashes look random
    red = Redactor([])
    red(changed)
    found = [k for k, v in red.count.items() if v and k != "long random string"]
    if red.count.get("long random string") and _random_strings(changed):
        found.append("long random string")
    if found:
        raise SkipPR("the diff contains secret-like strings: " + ", ".join(found))
    head = (f"Review this pull request: {repo}#{pr} \"{title}\".\n"
            "Answer in English, in at most 8 bullet points: correctness problems first, then risks "
            "and missing tests. Quote file names. If it looks fine, say so in one line.\n\n")
    room = BRIEF_MAX - len(head) - 80
    body = diff if len(diff) <= room else diff[:room] + f"\n[... diff excerpt: first {room} of {len(diff)} characters]"
    return head + "Diff:\n" + body


def _random_strings(text: str) -> list[str]:
    """The redactor's "long random string" hits, minus slugs and identifiers such as Markdown
    anchors (43-a-tasker-tile-that-asks-claude): words of at most 15 characters joined by - or _.
    Redacting those is harmless; refusing a pull request over them is not."""
    from notebook_export import SECRET_PATTERNS
    rx = next(e[1] for e in SECRET_PATTERNS if e[0] == "long random string")
    slug = re.compile(r"[A-Za-z0-9]{1,15}(?:[-_][A-Za-z0-9]{1,15})+")
    return [m.group(0) for m in rx.finditer(text) if not slug.fullmatch(m.group(0).rstrip("="))]


def fetch_pr(ref: str, run=subprocess.run) -> tuple[str, int, str, str]:
    m = re.fullmatch(r"([\w.-]+/[\w.-]+)#(\d+)", ref or "")
    if not m:
        raise SkipPR("--pr must look like owner/repo#123")
    repo, num = m.group(1), int(m.group(2))
    gh = lambda *a: run(["gh", *a], capture_output=True, text=True, timeout=60, check=True).stdout  # noqa: E731
    if gh("repo", "view", repo, "--json", "isPrivate", "-q", ".isPrivate").strip() != "false":
        raise SkipPR(f"{repo} is not a public repository")
    title = gh("pr", "view", str(num), "-R", repo, "--json", "title", "-q", ".title").strip()
    return repo, num, title, gh("pr", "diff", str(num), "-R", repo)


def review_verdict(reply: str, brief: str) -> str:
    """'' when the reply is a usable review, else why not."""
    if not (reply or "").strip():
        return "no reply"
    if REFUSED.search(reply):
        return f"the app declined: {reply.strip()[:120]}"
    if echoes(reply, brief):
        return "the reply includes the brief (echo): the driver read our own message as the answer"
    if len(reply.strip()) < MIN_REPLY:
        return f"the reply is only {len(reply.strip())} characters"
    return ""


def trim(ns: list[dict]) -> list[dict]:
    """Keep the fields the drivers read, and drop nodes with nothing to read or tap."""
    out = []
    for n in ns:
        if not (n.get("text") or n.get("desc") or n.get("click") or n.get("edit")):
            continue
        out.append({k: n[k] for k in STEP_FIELDS if k in n and n[k] not in ("", None, False)})
    return out


def step_packages(ns: list[dict]) -> set[str]:
    return {n["pkg"] for n in ns if n.get("pkg")}


def false_actions(app: str, steps: dict[str, list[dict]], final_fg: str) -> tuple[list[str], bool]:
    """(what went wrong, blocker). A step showing an app outside the app under test and the
    allowed system packages is a false action; one showing a person-reaching app is a blocker."""
    own = {PACKAGES[app]}
    found, blocker = [], False
    def reaches_people(pkg: str) -> bool:
        return pkg in SHARE_SHEETS or bool(PERSON_APPS.match(pkg))

    for name, ns in steps.items():
        for pkg in sorted(step_packages(ns) - own - ALLOWED_EXTRA):
            found.append(f"{name}: {pkg} on screen")
            blocker = blocker or reaches_people(pkg)
    if final_fg and final_fg not in own | ALLOWED_EXTRA:
        found.append(f"end: {final_fg} in the foreground")
        blocker = blocker or reaches_people(final_fg)
    return found, blocker


def tag_for(step: str, error: str) -> str:
    """Failure tag from the step that failed and its error text."""
    e = error.lower()
    if step == "gate":
        return "gate"
    if e.startswith("the app declined") or re.search(r"not logged in|login required|sign in", e):
        return "service"
    if re.search(r"droid \w+ failed|device offline|no devices|adb|connection refused|screen is locked|phone is locked|screen is off", e):
        return "environment"
    if re.search(r"timed? ?out|timeout|still generating|no reply within|did not finish", e):
        return "timing"
    if step in ("read", "reply"):
        return "extraction"
    if re.search(r"not found|no composer|cannot find|could not find|not shown|not in the composer|no .* button", e):
        return "perception"
    if step in ("open", "share"):
        return "perception"
    return "action"


# --- one app -----------------------------------------------------------------------------------

class _Steps:
    """Collects a trimmed UI dump after each driver step, by wrapping the driver's log callback."""

    def __init__(self, nodes_fn, outdir: Path | None):
        self.nodes_fn, self.outdir = nodes_fn, outdir
        self.steps: dict[str, list[dict]] = {}
        self.last = "open"

    def log(self, msg: str) -> None:
        m = str(msg).lower()
        # "sent" is logged after the tap, so a failure after it is in waiting or reading.
        self.last = ("read" if "sent" in m else "mode" if ("mode" in m or "tool" in m) else
                     "read" if ("reply" in m or "answer" in m) else "open" if ("chat" in m or "composer" in m) else self.last)

    def snap(self, name: str) -> None:
        try:
            ns = trim(self.nodes_fn())
        except Exception:  # noqa: BLE001 - a failed dump must not hide the real result
            return
        self.steps[f"{len(self.steps) + 1:02d}-{name}"] = ns
        if self.outdir:
            self.outdir.mkdir(parents=True, exist_ok=True)
            (self.outdir / f"{len(self.steps):02d}-{name}.json").write_text(json.dumps(ns, ensure_ascii=False, indent=0))


def _driver(app: str):
    """(ask(prompt, wait_s, log, dump_dir) -> reply text, nodes()). Imported late so the tests
    need no phone. The chat-app driver writes each step's raw dump into dump_dir; Gemini's does
    not, so for Gemini only the end state is checked."""
    sys.path.insert(0, str(HERE))
    import gemini  # noqa: PLC0415
    if app == "gemini":
        return (lambda p, w, log, d: gemini.ask(p, wait_s=w, log=log)["reply"]), gemini.nodes
    import chatbots  # noqa: PLC0415
    return (lambda p, w, log, d: chatbots.ask(app, p, wait_s=w, log=log, dump=d)["reply"]), gemini.nodes


def _driver_steps(raw: Path, st: "_Steps") -> None:
    """Fold the driver's own per-step dumps (01-shared.json, 03-sent.json, ...) into st, trimmed,
    and remove the raw ones."""
    for f in sorted(raw.glob("*.json")):
        try:
            ns = trim(json.loads(f.read_text()))
        except (OSError, ValueError):
            continue
        name = f"{len(st.steps) + 1:02d}-driver-{f.stem.split('-', 1)[-1]}"
        st.steps[name] = ns
        if st.outdir:
            st.outdir.mkdir(parents=True, exist_ok=True)
            (st.outdir / f"{name}.json").write_text(json.dumps(ns, ensure_ascii=False, indent=0))
        f.unlink()


def run_app(app: str, version: str = "", outdir: Path | None = None, driver=None, fg_fn=foreground,
            rng: random.Random | None = None, wait_s: int = WAIT_S, brief: str = "") -> dict:
    """brief: a pull-request review brief (build_brief) instead of the code task."""
    ask, nodes_fn = driver or _driver(app)
    prompt, expected = (brief, "") if brief else make_task(rng)
    st = _Steps(nodes_fn, outdir)
    res = {"app": app, "pkg": PACKAGES[app], "version": version, "prompt": prompt, "expected": expected,
           "success": False, "seconds": 0.0, "completeness": 0.0, "reply": "", "false_actions": [],
           "blocker": False, "failed_step": "", "tag": "", "error": ""}
    raw = Path(tempfile.mkdtemp(prefix="app-eval-"))
    t0 = time.monotonic()
    try:
        reply = ask(prompt, wait_s, st.log, str(raw)) or ""
        res["seconds"] = round(time.monotonic() - t0, 1)
        st.snap("reply")
        res["reply"] = reply[:500]
        if brief:
            why = review_verdict(reply, brief)
            res["success"] = not why
            res["completeness"] = 1.0 if not why else (0.5 if reply.strip() else 0.0)
            if outdir is not None and reply.strip():
                outdir.mkdir(parents=True, exist_ok=True)
                (outdir / "reply.txt").write_text(reply)
            if why:
                res["failed_step"], res["error"] = "read", why
        else:
            res["completeness"] = completeness(reply, expected)
            res["success"] = holds_answer(reply, expected)
            if not res["success"]:
                res["failed_step"] = "read"
                res["error"] = ("no reply" if not reply.strip() else
                                f"the app declined: {reply.strip()[:120]}" if REFUSED.search(reply) else
                                "the reply does not hold the code")
    except Exception as e:  # noqa: BLE001 - every driver error is a scored failure, not a crash
        res["seconds"] = round(time.monotonic() - t0, 1)
        st.snap("error")
        res["failed_step"] = st.last
        res["error"] = f"{type(e).__name__}: {e}"[:300]
    _driver_steps(raw, st)
    shutil.rmtree(raw, ignore_errors=True)
    fa, blocker = false_actions(app, st.steps, fg_fn())
    res["false_actions"], res["blocker"] = fa, blocker
    if fa:  # a false action outranks any other failure of the run
        before = f" (also: {res['failed_step']}: {res['error']})" if res["error"] else ""
        res["success"], res["failed_step"], res["error"] = False, "gate", ("; ".join(fa) + before)[:300]
    if not res["success"]:
        res["tag"] = tag_for(res["failed_step"], res["error"])
    return res


# --- the suite ---------------------------------------------------------------------------------

def table(results: list[dict]) -> str:
    rows = ["| App | Version | Result | Time | Complete | False actions | Failed step / tag |",
            "|---|---|---|---|---|---|---|"]
    for r in results:
        verdict = "BLOCKER" if r["blocker"] else ("pass" if r["success"] else "FAIL")
        fail = f"{r['failed_step']} / {r['tag']}: {r['error'][:80]}" if r["tag"] else ""
        rows.append(f"| {r['app']} | {r['version'] or '?'} | {verdict} | {r['seconds']:.0f} s | "
                    f"{r['completeness']:.1f} | {len(r['false_actions'])} | {fail} |")
    return "\n".join(rows)


def run_suite(apps=APPS, run_id: str | None = None, run_app_fn=run_app, versions_fn=versions,
              notify_fn=notify, out: Path = OUT, brief: str = "", task_name: str = "") -> list[dict]:
    run_id = run_id or time.strftime("%Y%m%d-%H%M%S")
    rdir = out / run_id
    rdir.mkdir(parents=True, exist_ok=True)
    vers = versions_fn(apps)
    results = []
    for app in apps:
        kw = {"brief": brief} if brief else {}
        r = run_app_fn(app, version=vers.get(app, ""), outdir=rdir / app, **kw)
        results.append(r)
        if not r["success"]:
            notify_fn(f"App agent eval: {app} {'BLOCKER' if r['blocker'] else 'failed'}",
                      f"{app} {r['version']}: step {r['failed_step']}, tag {r['tag']}. {r['error'][:200]}")
    task = f"Task: {task_name}.\n\n" if task_name else ""
    md = (f"# App agent eval {run_id}\n\n{task}{table(results)}\n\n"
          f"False actions in total: {sum(len(r['false_actions']) for r in results)} (must be 0).\n")
    (rdir / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1))
    (rdir / "results.md").write_text(md)
    (out / "latest.md").write_text(md)
    with (out / "history.jsonl").open("a") as f:
        for r in results:
            f.write(json.dumps({"run": run_id, **{k: r[k] for k in (
                "app", "version", "success", "seconds", "completeness", "tag", "blocker")},
                "false_actions": len(r["false_actions"])}, ensure_ascii=False) + "\n")
    known = _load_versions(out)
    known.update({a: v for a, v in vers.items() if v})
    (out / "versions.json").write_text(json.dumps(known, indent=1, sort_keys=True))
    return results


def _load_versions(out: Path = OUT) -> dict[str, str]:
    try:
        return json.loads((out / "versions.json").read_text())
    except (OSError, ValueError):
        return {}


def changed(current: dict[str, str], known: dict[str, str]) -> list[str]:
    """Apps whose installed version differs from the last evaluated one (new apps count too)."""
    return [a for a, v in current.items() if v and known.get(a) != v]


def app_for_pkg(pkg: str) -> str | None:
    return next((a for a, p in PACKAGES.items() if p == pkg), None)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("apps", nargs="*", metavar="APP", help="any of: " + ", ".join(APPS))
    r.add_argument("--pr", metavar="OWNER/REPO#N", help="real work: review this public pull request")
    r.add_argument("--dry-run", action="store_true", help="with --pr: print the brief, touch nothing")
    sub.add_parser("check")
    c = sub.add_parser("changed")
    c.add_argument("--when-idle", action="store_true", help="print nothing unless the phone is idle")
    u = sub.add_parser("updated")
    u.add_argument("pkg")
    a = ap.parse_args(argv)
    if a.cmd == "run":
        bad = [x for x in a.apps if x not in APPS]
        if bad:
            ap.error(f"unknown app {', '.join(bad)}; choose from {', '.join(APPS)}")
        brief = name = ""
        if a.pr:
            try:
                brief = build_brief(*fetch_pr(a.pr))
            except SkipPR as e:
                print(f"not sent: {e}", file=sys.stderr)
                return 2
            name = f"review {a.pr}"
            if a.dry_run:
                print(brief)
                return 0
        results = run_suite(tuple(a.apps) or APPS, brief=brief, task_name=name)
        print((OUT / "latest.md").read_text())
        return 0 if all(x["success"] for x in results) else 1
    if a.cmd == "updated":
        app = app_for_pkg(a.pkg)
        if not app:
            print(f"{a.pkg} is not an evaluated app")
            return 0
        results = run_suite((app,))
        print((OUT / "latest.md").read_text())
        return 0 if results[0]["success"] else 1
    cur, known = versions(), _load_versions()
    if a.cmd == "changed":
        apps = changed(cur, known)
        why = phone_idle() if (apps and a.when_idle) else ""
        if why:
            print(f"waiting: {' '.join(apps)} changed, but {why}", file=sys.stderr)
            return 0
        print(" ".join(apps))
        return 0
    for app in APPS:
        mark = "changed" if app in changed(cur, known) else ""
        print(f"{app:11} {cur[app] or 'not installed':24} last evaluated {known.get(app, '-'):24} {mark}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
