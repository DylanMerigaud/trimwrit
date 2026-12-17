#!/usr/bin/env python3
"""gatekit.preflight: every end-of-turn gate reads a draft at once, and every objection comes back.

Claude Code runs every Stop gate in parallel at each end of turn, and a model hears only the
refusal of that pass: an answer refused by six gates taking turns was refused ten times
(2026-12-17). This command runs every Stop gate of the session on a DRAFT, with the real
payload's data and `"preflight": true` in it, so gatekit keeps no count, no witness row, no
ledger row and no state file (trace.is_preflight). The verdict printed is the gate's real one.

    python3 gatekit/preflight.py --file DRAFT [--transcript PATH] [--session ID]
        [--project DIR] [--home DIR] [--json]

`--file -` reads the draft from stdin. The hooks read: the Stop `command` entries of
~/.claude/settings.json, <project>/.claude/settings.json, <project>/.claude/settings.local.json
and the hooks/hooks.json of each installed and enabled plugin. The command is split as a shell
does (a `name=` assignment stripped) and ${CLAUDE_PLUGIN_ROOT}, $CLAUDE_PROJECT_DIR, $HOME and ~
are expanded in each word, so a path holding a space stays whole. A command is a gate when a
`.py` file it names exists and its source holds `chain_should_block`; a `.py` it names that does
not exist is a gate that did not read (file missing); the others are listed skipped. A gate is
started as [python, file] (never through a shell), the payload as JSON on stdin, the project as
its working directory, its output in temporary files (a child it leaves behind never holds the
reader). Every gate runs at once, as Claude Code runs them, under one deadline (DEADLINE_S): a
gate's own timeout is the smaller of its entry's (60 s default) and what remains of it, and a
timeout kills its process group. SIGTERM or SIGINT kills every gate started, then exits 143 or
130. `--home DIR` is passed to every gate (the test knob).

Output: `N gates read the draft, K object.`, one `- <gate file>: <reason>` per objection (the
reason cut before FOCUS_RESEND), one `- <gate file>: did not read (<why>)` per crash, timeout,
deadline, missing file, `*_error` health row, UNGUARDED message or output that is not JSON, one
`- <command>: skipped (<why>)` per hook that is no gate. Exit 1 when a gate objects, else 3 when
a gate did not read, else 0; 64 on a usage error. `--json` prints the list instead.
"""
import argparse
import glob
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import time

if __package__:
    from . import trace
else:  # run as a script: python3 gatekit/preflight.py ...
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from gatekit import trace  # noqa: E402

GATE_MARK = "chain_should_block"
DEFAULT_TIMEOUT_S = 60
# A command run by Claude Code is cut at 120 s by default: every gate is read before that.
DEADLINE_S = 100
POLL_S = 0.05
USAGE_EXIT = 64
MISSING = "file missing"
SETTINGS_NAMES = ("settings.json", "settings.local.json")
ENV_CODE_SESSION = "CLAUDE_CODE_SESSION_ID"  # what a command run by Claude Code gets
ENV_SESSION = "CLAUDE_SESSION_ID"
ENV_PROJECT = "CLAUDE_PROJECT_DIR"
ENV_PLUGIN_ROOT = "CLAUDE_PLUGIN_ROOT"
PY_PATH = re.compile(r"""[^\s"'`;&|()<>=]*\.py(?![\w.])""")


class UsageError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def claude_home(claude_dir=None):
    return claude_dir or os.path.join(os.path.expanduser("~"), ".claude")


def project_folder_name(project):
    """The folder of a project under ~/.claude/projects: its absolute path with every character
    that is not a letter or a digit replaced by `-`."""
    return re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(project))


def _load(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def settings_files(project, claude_dir=None):
    return [os.path.join(claude_home(claude_dir), "settings.json")] + [
        os.path.join(project, ".claude", n) for n in SETTINGS_NAMES]


def enabled_plugins(project, claude_dir=None):
    """The merged enabledPlugins of the three settings files, the later file winning."""
    merged = {}
    for path in settings_files(project, claude_dir):
        found = _load(path).get("enabledPlugins")
        if isinstance(found, dict):
            merged.update(found)
    return merged


def plugin_roots(project, claude_dir=None):
    """The install directory of every installed plugin the settings enable: of several entries,
    the newest lastUpdated whose installPath exists (the rule of trace.installed_root)."""
    enabled = enabled_plugins(project, claude_dir)
    registry = _load(os.path.join(claude_home(claude_dir), "plugins",
                                  trace.REGISTRY_NAME)).get("plugins")
    roots = []
    for key, entries in sorted((registry or {}).items()):
        if enabled.get(key) is not True or not isinstance(entries, list):
            continue
        rows = [e for e in entries if isinstance(e, dict) and isinstance(e.get("installPath"), str)
                and os.path.isdir(e["installPath"])]
        if rows:
            roots.append(max(rows, key=lambda e: str(e.get("lastUpdated") or ""))["installPath"])
    return roots


def _stop_entries(hooks):
    out = []
    groups = (hooks or {}).get("Stop") if isinstance(hooks, dict) else None
    for group in groups if isinstance(groups, list) else []:
        inner = group.get("hooks") if isinstance(group, dict) else None
        for e in inner if isinstance(inner, list) else []:
            if isinstance(e, dict) and e.get("type") == "command" and \
                    isinstance(e.get("command"), str):
                out.append(e)
    return out


def stop_commands(project, claude_dir=None):
    """(command, timeout_s, plugin_root or None) of every Stop command entry, settings first."""
    out = []
    for path in settings_files(project, claude_dir):
        out += [(e, None) for e in _stop_entries(_load(path).get("hooks"))]
    for root in plugin_roots(project, claude_dir):
        out += [(e, root) for e in _stop_entries(
            _load(os.path.join(root, "hooks", "hooks.json")).get("hooks"))]
    rows = []
    for e, root in out:
        timeout = e.get("timeout")
        if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or timeout <= 0:
            timeout = DEFAULT_TIMEOUT_S
        rows.append((e["command"], timeout, root))
    return rows


def expand(text, plugin_root, project, claude_dir=None):
    """${CLAUDE_PLUGIN_ROOT}, $CLAUDE_PROJECT_DIR, $HOME (braced or not) and a leading or
    word-start ~/ replaced; the user's home is the parent of the claude directory."""
    user_home = os.path.dirname(os.path.abspath(claude_home(claude_dir)))
    values = {"CLAUDE_PROJECT_DIR": project, "HOME": user_home}
    if plugin_root:
        values["CLAUDE_PLUGIN_ROOT"] = plugin_root
    for name, value in values.items():
        text = text.replace("${" + name + "}", value)
        text = re.sub(r"\$" + name + r"(?!\w)", lambda _m, v=value: v, text)
    return re.sub(r"(^|[\s\"'=:])~(?=/)", lambda m: m.group(1) + user_home, text)


def py_names(command, plugin_root, project, claude_dir=None):
    """The .py paths a command names, in order. The command is split as a shell does, a
    leading `name=` assignment stripped, then each word expanded, so a quoted path holding a
    space stays whole; a command the split cannot read falls back to a regex on the text."""
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        lexer.commenters = ""  # a `#` inside a path is not a comment
        words = list(lexer)
    except ValueError:
        return PY_PATH.findall(expand(command, plugin_root, project, claude_dir))
    names = []
    for word in words:
        word = re.sub(r"^[A-Za-z_]\w*=", "", word)
        word = expand(word, plugin_root, project, claude_dir)
        if word.endswith(".py"):
            names.append(word)
    if not names:  # a wrapper such as bash -c '...' holds the path inside one word
        names = PY_PATH.findall(expand(command, plugin_root, project, claude_dir))
    return names


def gate_file(command, plugin_root, project, claude_dir=None):
    """("gate", file) for a gatekit Stop gate, ("missing", file) for a .py it names that does
    not exist, ("skipped", why) for any other hook."""
    names = py_names(command, plugin_root, project, claude_dir)
    if not names:
        return "skipped", "names no .py file"
    paths = [os.path.abspath(n if os.path.isabs(n) else os.path.join(project, n))
             for n in names]
    existing = [p for p in paths if os.path.isfile(p)]
    if not existing:
        return "missing", paths[0]
    for path in existing:
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                if GATE_MARK in fh.read():
                    return "gate", path
        except OSError:
            continue
    return "skipped", "{} is not a gatekit Stop gate".format(existing[0])


def newest_jsonl(folder):
    found = glob.glob(os.path.join(glob.escape(folder), "*.jsonl"))
    return max(found, key=os.path.getmtime) if found else ""


def resolve(project, session, transcript, claude_dir=None):
    """(session id, transcript path). Session: the given one, else CLAUDE_CODE_SESSION_ID, else
    CLAUDE_SESSION_ID, else the newest .jsonl of the project's folder. Transcript: the given
    one, else <session>.jsonl in the project's folder, else in any folder of the projects
    directory, else the newest .jsonl of the project's folder ("" when there is none)."""
    projects = os.path.join(claude_home(claude_dir), "projects")
    folder = os.path.join(projects, project_folder_name(project))
    session = session or os.environ.get(ENV_CODE_SESSION) or os.environ.get(ENV_SESSION) or ""
    if transcript:
        return session, transcript
    if session:
        own = os.path.join(folder, session + ".jsonl")
        if os.path.isfile(own):
            return session, own
        anywhere = sorted(glob.glob(os.path.join(glob.escape(projects), "*",
                                                 glob.escape(session) + ".jsonl")))
        if anywhere:
            return session, anywhere[0]
    newest = newest_jsonl(folder)
    if not session and newest:
        session = os.path.basename(newest)[:-len(".jsonl")]
    return session, newest


def _kill_group(proc):
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except OSError:
        pass


def _short(text, n=300):
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[:n - 3] + "..."


def _cut(reason):
    return reason.split(trace.FOCUS_RESEND)[0].strip()


class _Interrupted(Exception):
    """SIGTERM or SIGINT reached the reader: exit 128 + the signal."""

    def __init__(self, code):
        Exception.__init__(self, code)
        self.code = code


def _on_signal(signum, _frame):
    raise _Interrupted(128 + signum)


def _start(path, plugin_root, stdin_bytes, project, home):
    """Start one gate, its stdin, stdout and stderr temporary files (unlinked at once, so
    nothing is left behind and a child it leaves holding them never holds the reader).
    Returns (proc, out, err) or raises OSError."""
    argv = [sys.executable, path] + (["--home", home] if home else [])
    env = dict(os.environ)  # the gates get this process's environment, two variables set
    env[ENV_PROJECT] = project
    if plugin_root:
        env[ENV_PLUGIN_ROOT] = plugin_root
    else:
        env.pop(ENV_PLUGIN_ROOT, None)
    files = [tempfile.TemporaryFile() for _ in range(3)]
    try:
        files[0].write(stdin_bytes)
        files[0].seek(0)
        proc = subprocess.Popen(argv, stdin=files[0], stdout=files[1], stderr=files[2],
                                cwd=project, env=env, start_new_session=True)
    except OSError:
        for f in files:
            f.close()
        raise
    files[0].close()
    return proc, files[1], files[2]


def _take(f):
    try:
        f.seek(0)
        return f.read().decode("utf-8", "replace")
    finally:
        f.close()


def run_all(gates, payload, project, home=None, deadline_s=DEADLINE_S):
    """Every gate at once (`gates`: (file, plugin root, timeout)) under one deadline. Returns
    the rows in the order given. Whatever ends the wait (the last gate, an interrupt), every
    process group still running is killed."""
    stdin_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    t0 = time.monotonic()
    rows = [None] * len(gates)
    running = {}
    try:
        for i, (path, root, timeout) in enumerate(gates):
            try:
                proc, out, err = _start(path, root, stdin_bytes, project, home)
            except OSError as e:
                rows[i] = {"gate": path, "verdict": "did not read",
                           "reason": "not started: {}".format(e)}
                continue
            own = time.monotonic() + timeout
            end = min(own, t0 + deadline_s)
            why = "timeout after {:g}s".format(timeout) if own <= t0 + deadline_s \
                else "deadline"
            running[i] = (proc, out, err, end, why)
        while running:
            now = time.monotonic()
            for i in list(running):
                proc, out, err, end, why = running[i]
                if proc.poll() is not None:
                    _kill_group(proc)  # whatever it left in its group
                    rows[i] = verdict(gates[i][0], proc.returncode, _take(out), _take(err))
                    del running[i]
                elif now >= end:
                    _kill_group(proc)
                    proc.wait()
                    out.close()
                    err.close()
                    rows[i] = {"gate": gates[i][0], "verdict": "did not read", "reason": why}
                    del running[i]
            if running:
                time.sleep(POLL_S)
    finally:
        for proc, out, err, _end, _why in running.values():
            _kill_group(proc)
            out.close()
            err.close()
    return rows


def verdict(path, code, out, err):
    """The row of a gate that ended: {"gate", "verdict": objects|passes|did not read,
    "reason"}."""
    row = {"gate": path, "verdict": "did not read", "reason": ""}
    out = out.strip()
    lines = err.splitlines()
    errors = []
    for line in lines:
        if line.startswith(trace.PREFLIGHT_TRACE):
            try:
                traced = json.loads(line[len(trace.PREFLIGHT_TRACE):])
            except ValueError:
                continue
            outcome = str(traced.get("outcome") or "")
            if outcome.endswith("_error"):
                errors.append("{}: {}".format(outcome, _short(str(traced.get("detail") or ""))))
    stderr = "\n".join(x for x in lines if not x.startswith(trace.PREFLIGHT_TRACE)).strip()
    if code == 2:
        row.update(verdict="objects", reason=_cut(stderr))
        return row
    if code != 0:
        said = out
        try:
            said = json.loads(out).get("systemMessage") or out
        except (ValueError, AttributeError):
            pass
        why = "crashed" if code == trace.PREFLIGHT_CRASH_EXIT else "exit {}".format(code)
        row["reason"] = "{}: {}".format(why, _short(said or stderr)) if (said or stderr) else why
        return row
    body = None
    if out:
        try:
            body = json.loads(out)
        except ValueError:
            row["reason"] = "output is not JSON: {}".format(_short(out, 120))
            return row
    if isinstance(body, dict) and body.get("decision") == "block":
        row.update(verdict="objects", reason=_cut(str(body.get("reason") or "")))
        return row
    said = str(body.get("systemMessage") or "") if isinstance(body, dict) else ""
    if "UNGUARDED" in said:  # a crash before its payload was read: it never read the draft
        row["reason"] = _short(said)
        return row
    if errors:
        row["reason"] = "; ".join(errors)
        return row
    row["verdict"] = "passes"
    return row


def preflight(draft, project, session="", transcript="", home=None, claude_dir=None,
              deadline_s=DEADLINE_S):
    """Every Stop gate on the draft. Returns the rows: the gates in hook order (a missing
    file as a gate that did not read), then the skipped hooks, each command once ({"gate":
    command, "verdict": "skipped", "reason": why})."""
    project = os.path.abspath(project)
    session, transcript = resolve(project, session, transcript, claude_dir)
    payload = {"hook_event_name": "Stop", "session_id": session, "transcript_path": transcript,
               "cwd": project, "stop_hook_active": True, "last_assistant_message": draft,
               trace.PREFLIGHT_KEY: True}
    order, gates, skipped, seen_files, seen_commands = [], [], [], set(), set()
    for command, timeout, root in stop_commands(project, claude_dir):
        kind, what = gate_file(command, root, project, claude_dir)
        if kind == "skipped":
            if command not in seen_commands:
                seen_commands.add(command)
                skipped.append({"gate": command, "verdict": "skipped", "reason": what})
            continue
        key = os.path.realpath(what)
        if key in seen_files:
            continue
        seen_files.add(key)
        if kind == "missing":
            order.append({"gate": what, "verdict": "did not read", "reason": MISSING})
        else:
            order.append(len(gates))
            gates.append((what, root, timeout))
    ran = run_all(gates, payload, project, home, deadline_s)
    return [ran[x] if isinstance(x, int) else x for x in order] + skipped


def report(rows):
    gates = [r for r in rows if r["verdict"] != "skipped"]
    read = [r for r in gates if r["verdict"] != "did not read"]
    objections = [r for r in gates if r["verdict"] == "objects"]
    lines = ["{} gates read the draft, {} object.".format(len(read), len(objections))]
    lines += ["- {}: {}".format(r["gate"], r["reason"]) for r in objections]
    lines += ["- {}: did not read ({})".format(r["gate"], r["reason"])
              for r in gates if r["verdict"] == "did not read"]
    lines += ["- {}: skipped ({})".format(r["gate"], r["reason"])
              for r in rows if r["verdict"] == "skipped"]
    return "\n".join(lines)


def exit_code(rows):
    if any(r["verdict"] == "objects" for r in rows):
        return 1
    if any(r["verdict"] == "did not read" for r in rows):
        return 3
    return 0


def main(argv=None, claude_dir=None, deadline_s=DEADLINE_S):
    """The command. `claude_dir` replaces ~/.claude (settings, plugins, projects) and
    `deadline_s` the overall deadline: the tests' parameters, no flag sets them."""
    parser = _Parser(prog="preflight.py", add_help=True)
    parser.add_argument("--file", required=True)
    parser.add_argument("--transcript", default="")
    parser.add_argument("--session", default="")
    parser.add_argument("--project", default="")
    parser.add_argument("--home", default=None)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(sys.argv[1:] if argv is None else argv)
        if args.file == "-":
            draft = sys.stdin.read()
        else:
            try:
                with open(args.file, encoding="utf-8", errors="replace") as fh:
                    draft = fh.read()
            except OSError as e:
                raise UsageError("cannot read the draft: {}".format(e))
        if not draft.strip():
            raise UsageError("the draft is empty")
    except UsageError as e:
        sys.stderr.write("preflight.py: {} (usage: preflight.py --file DRAFT|- [--transcript "
                         "PATH] [--session ID] [--project DIR] [--home DIR] [--json])\n"
                         .format(" ".join(str(e).split())))
        return USAGE_EXIT
    project = args.project or os.environ.get(ENV_PROJECT) or os.getcwd()
    home = os.path.abspath(args.home) if args.home else None
    previous = {}
    try:
        for signum in (signal.SIGTERM, signal.SIGINT):
            try:
                previous[signum] = signal.signal(signum, _on_signal)
            except ValueError:  # not the main thread: no handler, the caller's own stays
                pass
        rows = preflight(draft, project, args.session, args.transcript, home, claude_dir,
                         deadline_s)
    except _Interrupted as e:
        return e.code
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)
    print(json.dumps(rows, ensure_ascii=False, indent=1) if args.json else report(rows))
    return exit_code(rows)


if __name__ == "__main__":
    sys.exit(main())
