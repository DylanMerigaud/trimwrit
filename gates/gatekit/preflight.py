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
does and ${CLAUDE_PLUGIN_ROOT}, $CLAUDE_PROJECT_DIR, $HOME and ~ are expanded in each word, so a
path holding a space stays whole. Only the script a python interpreter is handed (directly,
after a prefix wrapper such as exec, env, timeout, nice, nohup, command, time, stdbuf or uv run,
through a variable the command assigned, or inside `bash -c` / `bash -lc`) counts; a `#` that
begins an unquoted word starts a comment. A command is a gate when that file exists and its
source holds `chain_should_block`; a file that does not exist is a gate that did not read (file
missing), unless the command tests for it itself (`[ -f`, `test -e` ...: skipped). A command
whose form the scanner does not know but that passes an existing gate file as an argument did
not read (command form not understood), never clean; the others are listed skipped. A plugin gate whose vendored gatekit/trace.py predates the draft read is
not started (did not read), and a gate that ends without gatekit's `preflight-ack` line on
stderr did not read either. A gate is started as [python, file] (never through a shell), the
payload as JSON on stdin, the project as its working directory, CLAUDE_PLUGIN_ROOT and
CLAUDE_PLUGIN_DATA set as Claude Code sets them for a plugin gate and removed for a settings
gate, its output in temporary files (a child it leaves behind never holds the reader). Every gate runs at once, as Claude Code runs them, under one deadline (DEADLINE_S): a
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
ENV_DATA = "CLAUDE_PLUGIN_DATA"
# Finding a gatekit that predates the draft read: its trace.py lacks the payload key's name.
GATEKIT_MARK = "PREFLIGHT_KEY"
OLDER_PLUGIN = "its gatekit is older than the draft read: update the plugin"
NO_ACK = "it did not acknowledge the draft read"
NO_ACK_OLDER = NO_ACK + ": its gatekit is older"
UNKNOWN_FORM = "command form not understood"
GUARDED = "the hook's own guard: file absent"
PYTHON = re.compile(r"^python(\d+(\.\d+)*)?$")
SHELLS = ("sh", "bash", "zsh", "dash")
SEPARATORS = (";", "&&", "||", "|", "&", "(", ")", ";;", "|&")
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


def plugin_data_dir(key, claude_dir=None):
    """The CLAUDE_PLUGIN_DATA Claude Code gives a plugin's hooks: <claude>/plugins/data/ and the
    registry key with every character that is not a letter or a digit turned into `-`."""
    return os.path.join(claude_home(claude_dir), "plugins", "data",
                        re.sub(r"[^A-Za-z0-9]", "-", key))


def plugin_roots(project, claude_dir=None):
    """(registry key, install directory) of every installed plugin the settings enable: of
    several entries, the newest lastUpdated whose installPath exists (the rule of
    trace.installed_root)."""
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
            newest = max(rows, key=lambda e: str(e.get("lastUpdated") or ""))
            roots.append((key, newest["installPath"]))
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
    """(command, timeout_s, plugin_root or None, registry key or None) of every Stop command
    entry, settings first."""
    out = []
    for path in settings_files(project, claude_dir):
        out += [(e, None, None) for e in _stop_entries(_load(path).get("hooks"))]
    for key, root in plugin_roots(project, claude_dir):
        out += [(e, root, key) for e in _stop_entries(
            _load(os.path.join(root, "hooks", "hooks.json")).get("hooks"))]
    rows = []
    for e, root, key in out:
        timeout = e.get("timeout")
        if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or timeout <= 0:
            timeout = DEFAULT_TIMEOUT_S
        rows.append((e["command"], timeout, root, key))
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


ASSIGN = re.compile(r"^([A-Za-z_]\w*)=(.*)$", re.S)
VAR_WORD = re.compile(r"^\$\{?([A-Za-z_]\w*)\}?$")
REDIRECTS = (">", ">>", "<", "<<", ">&", "&>", "<&", ">|")


def _strip_comment(command):
    """The command without its comment: a `#` that begins an UNQUOTED word starts one (a `#`
    inside a word, a path, or inside quotes does not)."""
    quote, escaped = "", False
    for i, ch in enumerate(command):
        if escaped:
            escaped = False
        elif ch == "\\" and quote != "'":
            escaped = True
        elif quote:
            if ch == quote:
                quote = ""
        elif ch in "'\"":
            quote = ch
        elif ch == "#" and (i == 0 or command[i - 1].isspace() or command[i - 1] in ";&|()"):
            return command[:i]
    return command


def _words(command):
    """The command split as a shell does, quotes removed (one quoted argument is one word, a
    space inside it kept), its comment dropped first (_strip_comment). Raises ValueError."""
    lexer = shlex.shlex(_strip_comment(command), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    return list(lexer)


def _skip_options(cmd, i, with_value=()):
    """The index after the options at cmd[i:] (words starting with `-`; one of `with_value`
    written alone takes the next word too)."""
    while i < len(cmd) and cmd[i].startswith("-") and cmd[i] != "-":
        i += 2 if cmd[i] in with_value else 1
    return i


def _past_wrappers(cmd, i):
    """The index of the command a chain of prefix wrappers runs: exec, command, nohup, time,
    env [options] [NAME=value], nice [-n N], timeout [options] DURATION, stdbuf [options],
    uv run [options]."""
    while i < len(cmd):
        base = os.path.basename(cmd[i])
        if base in ("exec", "command", "nohup", "time"):
            i = _skip_options(cmd, i + 1)
        elif base == "env":
            i += 1
            while i < len(cmd) and (cmd[i].startswith("-") or ASSIGN.match(cmd[i])):
                # -S splits its value into words: what follows is the command, not a value
                i += 2 if cmd[i] in ("-u", "-C") else 1
        elif base == "nice":
            i = _skip_options(cmd, i + 1, ("-n",))
        elif base == "timeout":
            i = _skip_options(cmd, i + 1, ("-s", "-k"))
            i += 1  # the duration
        elif base == "stdbuf":
            i = _skip_options(cmd, i + 1, ("-i", "-o", "-e"))
        elif base == "uv" and i + 1 < len(cmd) and cmd[i + 1] == "run":
            i = _skip_options(cmd, i + 2, ("--with", "--python", "-p", "--project",
                                           "--directory", "--env-file", "--extra", "--group",
                                           "--package", "--index", "--from"))
        else:
            break
    return i


def _simple_commands(words):
    """The words cut at ; && || | & ( ), redirections and their target left out."""
    out, cur, skip = [], [], False
    for word in words:
        if skip:
            skip = False
        elif word in SEPARATORS:
            out.append(cur)
            cur = []
        elif word in REDIRECTS:
            skip = True
        else:
            cur.append(word)
    out.append(cur)
    return [c for c in out if c]


def _scan(command, plugin_root, project, claude_dir=None, depth=0):
    """(the .py paths the command hands to a python interpreter, the paths it tests with
    `[ -f`, `[ -e`, `test -f` or `test -e`, the .py words it passes as arguments otherwise),
    all expanded. A word is a gate path only as the script argument of `python`, `python3`,
    `python3.x` or a path ending in one (after any prefix wrapper, _past_wrappers), directly or
    through a variable the command assigned; `sh|bash|zsh` with a flag holding `c` is read
    inside. The third list is the backstop's: command words and argument words ending in .py
    that hold no whitespace (so no echo message). A command the split cannot read falls back to a regex on
    its text."""
    try:
        words = _words(command)
    except ValueError:
        return PY_PATH.findall(expand(command, plugin_root, project, claude_dir)), [], []
    vars_, names, guarded, others = {}, [], [], []

    def value(word):
        m = VAR_WORD.match(word)
        if m and m.group(1) in vars_:
            return vars_[m.group(1)]
        return expand(word, plugin_root, project, claude_dir)

    for cmd in _simple_commands(words):
        i = 0
        while i < len(cmd) and ASSIGN.match(cmd[i]):
            m = ASSIGN.match(cmd[i])
            vars_[m.group(1)] = expand(m.group(2), plugin_root, project, claude_dir)
            i += 1
        i = _past_wrappers(cmd, i)
        if i >= len(cmd):
            continue
        base, args = os.path.basename(value(cmd[i])), cmd[i + 1:]
        # the backstop's words: the command word itself (a gate run directly) and its arguments
        others += [value(a) for a in cmd[i:]
                   if not any(c.isspace() for c in a) and value(a).endswith(".py")]
        shell_flag = [k for k, a in enumerate(args)
                      if a.startswith("-") and not a.startswith("--") and "c" in a[1:]]
        if PYTHON.match(base):
            j = 0
            while j < len(args) and args[j].startswith("-"):
                if args[j] in ("-m", "-c"):
                    j = len(args)
                    break
                j += 2 if args[j] in ("-X", "-W", "-Q") else 1
            if j < len(args) and value(args[j]).endswith(".py"):
                names.append(value(args[j]))
        elif base in SHELLS and shell_flag and depth < 3:
            k = shell_flag[0]
            if k + 1 < len(args):
                inner = _scan(args[k + 1], plugin_root, project, claude_dir, depth + 1)
                names += inner[0]
                guarded += inner[1]
                others += inner[2]
        elif base in ("[", "[[", "test"):
            for k, arg in enumerate(args[:-1]):
                if arg in ("-f", "-e"):
                    guarded.append(value(args[k + 1]))
    return names, guarded, others


def py_names(command, plugin_root, project, claude_dir=None):
    """The .py paths a command hands to a python interpreter, in order (_scan)."""
    return _scan(command, plugin_root, project, claude_dir)[0]


def _holds_mark(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return GATE_MARK in fh.read()
    except OSError:
        return False


def _abs(name, project):
    return os.path.abspath(name if os.path.isabs(name) else os.path.join(project, name))


def gate_file(command, plugin_root, project, claude_dir=None):
    """("gate", file) for a gatekit Stop gate, ("missing", file) for a .py it runs that does
    not exist, ("skipped", why) for any other hook, a missing file the command itself tests
    for (its own guard) included; ("unknown", file) when no interpreter call names a gate but
    the command word or an argument is an existing gate file (a form the scanner does not know,
    a gate run directly: never read as clean)."""
    names, guarded, others = _scan(command, plugin_root, project, claude_dir)
    if not names:
        for other in others:
            path = _abs(other, project)
            if os.path.isfile(path) and _holds_mark(path):
                return "unknown", path
        return "skipped", "names no .py file"
    paths = [_abs(n, project) for n in names]
    existing = [p for p in paths if os.path.isfile(p)]
    if not existing:
        if paths[0] in {_abs(g, project) for g in guarded}:
            return "skipped", GUARDED
        return "missing", paths[0]
    for path in existing:
        if _holds_mark(path):
            return "gate", path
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


def _start(path, plugin_root, data_dir, stdin_bytes, project, home):
    """Start one gate, its stdin, stdout and stderr temporary files (unlinked at once, so
    nothing is left behind and a child it leaves holding them never holds the reader). A
    plugin gate gets its plugin's root and data folder, as Claude Code gives them; a gate of a
    settings file gets neither. Returns (proc, out, err) or raises OSError."""
    argv = [sys.executable, path] + (["--home", home] if home else [])
    env = dict(os.environ)  # the gates get this process's environment, these variables set
    env[ENV_PROJECT] = project
    for name, value in ((ENV_PLUGIN_ROOT, plugin_root), (ENV_DATA, data_dir)):
        if value:
            env[name] = value
        else:
            env.pop(name, None)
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
    """Every gate at once (`gates`: (file, plugin root, timeout, plugin data folder)) under one
    deadline. Returns the rows in the order given. Whatever ends the wait (the last gate, an
    interrupt), every process group still running is killed."""
    stdin_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    t0 = time.monotonic()
    rows = [None] * len(gates)
    running = {}
    try:
        for i, (path, root, timeout, data_dir) in enumerate(gates):
            try:
                proc, out, err = _start(path, root, data_dir, stdin_bytes, project, home)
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
    if trace.PREFLIGHT_ACK not in lines:  # its gatekit ignored the key: whatever it printed
        last = [x.strip() for x in lines if x.strip()]
        row["reason"] = NO_ACK_OLDER if code == 0 else "{}: exit {}{}".format(
            NO_ACK, code, ", " + _short(last[-1], 200) if last else "")
        return row
    lines = [x for x in lines if x != trace.PREFLIGHT_ACK]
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


def _knows_preflight(plugin_root):
    """True when the plugin's vendored gatekit reads the preflight key: a gate on an older one
    would do all its bookkeeping on the draft (it is never started)."""
    try:
        with open(os.path.join(plugin_root, "gatekit", "trace.py"), encoding="utf-8",
                  errors="replace") as fh:
            return GATEKIT_MARK in fh.read()
    except OSError:
        return False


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
    for command, timeout, root, plugin_key in stop_commands(project, claude_dir):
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
        elif kind == "unknown":
            order.append({"gate": what, "verdict": "did not read", "reason": UNKNOWN_FORM})
        elif root and not _knows_preflight(root):
            order.append({"gate": what, "verdict": "did not read", "reason": OLDER_PLUGIN})
        else:
            order.append(len(gates))
            gates.append((what, root, timeout,
                          plugin_data_dir(plugin_key, claude_dir) if plugin_key else None))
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
