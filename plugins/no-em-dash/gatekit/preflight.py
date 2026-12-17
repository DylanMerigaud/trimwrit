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
and the hooks/hooks.json of each installed and enabled plugin. A command is a gate when a `.py`
path it names (after ${CLAUDE_PLUGIN_ROOT}, $CLAUDE_PROJECT_DIR and ~ are expanded) exists and
its source holds `chain_should_block`; the others are listed skipped. A gate is started as
[python, file] (never through a shell), the payload as JSON on stdin, the project as its working
directory, its entry's timeout (60 s default), 8 at a time; a timeout kills its process group.
`--home DIR` is passed to every gate (the test knob).

Output: `N gates read the draft, K object.`, one `- <gate file>: <reason>` per objection (the
reason cut before FOCUS_RESEND), one `- <gate file>: did not read (<why>)` per crash, timeout,
`*_error` health row or output that is not JSON, one `- <command>: skipped (<why>)` per hook
that is no gate. Exit 1 when a gate objects, else 3 when a gate did not read, else 0; 64 on a
usage error. `--json` prints the list instead.
"""
import argparse
import glob
import json
import os
import re
import signal
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

if __package__:
    from . import trace
else:  # run as a script: python3 gatekit/preflight.py ...
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from gatekit import trace  # noqa: E402

GATE_MARK = "chain_should_block"
DEFAULT_TIMEOUT_S = 60
WORKERS = 8
USAGE_EXIT = 64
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


def expand(command, plugin_root, project, claude_dir=None):
    user_home = os.path.dirname(os.path.abspath(claude_home(claude_dir)))
    text = command
    if plugin_root:
        text = text.replace("${CLAUDE_PLUGIN_ROOT}", plugin_root)
        text = re.sub(r"\$CLAUDE_PLUGIN_ROOT(?!\w)", lambda _m: plugin_root, text)
    text = text.replace("${CLAUDE_PROJECT_DIR}", project)
    text = re.sub(r"\$CLAUDE_PROJECT_DIR(?!\w)", lambda _m: project, text)
    return re.sub(r"(^|[\s\"'=:])~(?=/)", lambda m: m.group(1) + user_home, text)


def gate_file(command, plugin_root, project, claude_dir=None):
    """(the gate's .py file, None) or (None, why it is skipped)."""
    names = PY_PATH.findall(expand(command, plugin_root, project, claude_dir))
    if not names:
        return None, "names no .py file"
    existing = []
    for name in names:
        path = name if os.path.isabs(name) else os.path.join(project, name)
        if os.path.isfile(path):
            existing.append(os.path.abspath(path))
    if not existing:
        return None, "{} not found".format(names[0])
    for path in existing:
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                if GATE_MARK in fh.read():
                    return path, None
        except OSError:
            continue
    return None, "{} is not a gatekit Stop gate".format(existing[0])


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


def run_gate(path, plugin_root, timeout, payload, project, home=None):
    """One gate on the draft: {"gate", "verdict": objects|passes|did not read, "reason"}."""
    argv = [sys.executable, path] + (["--home", home] if home else [])
    env = dict(os.environ)  # the gates get this process's environment, two variables set
    env[ENV_PROJECT] = project
    if plugin_root:
        env[ENV_PLUGIN_ROOT] = plugin_root
    else:
        env.pop(ENV_PLUGIN_ROOT, None)
    row = {"gate": path, "verdict": "did not read", "reason": ""}
    try:
        proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, cwd=project, env=env,
                                start_new_session=True)
    except OSError as e:
        row["reason"] = "not started: {}".format(e)
        return row
    try:
        out, err = proc.communicate(json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                                    timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_group(proc)
        proc.communicate()
        row["reason"] = "timeout after {:g}s".format(timeout)
        return row
    _kill_group(proc)  # whatever it left behind
    out = out.decode("utf-8", "replace").strip()
    lines = err.decode("utf-8", "replace").splitlines()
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
    code = proc.returncode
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
    if errors:
        row["reason"] = "; ".join(errors)
        return row
    row["verdict"] = "passes"
    return row


def preflight(draft, project, session="", transcript="", home=None, claude_dir=None):
    """Every Stop gate on the draft. Returns the rows: the gates in hook order, then the
    skipped hooks ({"gate": command, "verdict": "skipped", "reason": why})."""
    project = os.path.abspath(project)
    session, transcript = resolve(project, session, transcript, claude_dir)
    payload = {"hook_event_name": "Stop", "session_id": session, "transcript_path": transcript,
               "cwd": project, "stop_hook_active": True, "last_assistant_message": draft,
               trace.PREFLIGHT_KEY: True}
    gates, skipped, seen = [], [], set()
    for command, timeout, root in stop_commands(project, claude_dir):
        path, why = gate_file(command, root, project, claude_dir)
        if path is None:
            skipped.append({"gate": command, "verdict": "skipped", "reason": why})
            continue
        if os.path.realpath(path) in seen:
            continue
        seen.add(os.path.realpath(path))
        gates.append((path, root, timeout))
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        rows = list(pool.map(lambda g: run_gate(g[0], g[1], g[2], payload, project, home),
                             gates))
    return rows + skipped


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


def main(argv=None, claude_dir=None):
    """The command. `claude_dir` replaces ~/.claude (settings, plugins, projects): the tests'
    parameter, no flag sets it."""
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
    rows = preflight(draft, project, args.session, args.transcript, home, claude_dir)
    print(json.dumps(rows, ensure_ascii=False, indent=1) if args.json else report(rows))
    return exit_code(rows)


if __name__ == "__main__":
    sys.exit(main())
