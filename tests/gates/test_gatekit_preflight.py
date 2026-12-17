"""gatekit.preflight: every end-of-turn gate reads a draft at once, with no bookkeeping.

Every gate here is a fixture written in the test's temp dir; the settings, the plugin registry
and the projects folder are a fixture `claude` directory passed to main(), so no test reads the
machine's own hooks (several of them call a paid judge)."""
import io
import json
import os
import shutil
import subprocess
import sys
import time

import pytest

from gates._hook import clean_env

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(REPO, "gates", "gatekit")
sys.path.insert(0, os.path.join(REPO, "gates"))
from gatekit import preflight, trace  # noqa: E402

PREFLIGHT_PY = os.path.join(SRC, "preflight.py")

# A Stop gate built on gatekit the way the plugins are: WORD None never blocks.
GATE = '''import json, os, sys, time
sys.path.insert(0, {gates!r})
from gatekit import trace, transcript  # noqa: E402
HOOK = {hook!r}
WORD = {word!r}


def body():
    payload = trace.read_payload()
    text = transcript.final_text(payload)
{extra}
    if WORD is None or WORD not in text:
        trace.chain_clear(HOOK, payload)
        trace.clear_refused(payload)
        trace.trace(HOOK, "Stop", "pass", payload)
        return 0
    if not trace.chain_should_block(HOOK, payload, "word"):
        print(trace.cap_message(HOOK, "word"))
        return 0
    trace.witness(HOOK, "Stop", "word", payload)
    trace.trace(HOOK, "Stop", "block", payload)
    {refuse}
    return 0


if __name__ == "__main__":
    trace.configure(sys.argv)
    sys.exit(trace.run(HOOK, "Stop", body, 20))
'''
PRINT = ('print(trace.stop_block(HOOK + " refuses the draft: " + text, payload, text))')
EXIT_2 = ('sys.stderr.write(trace.stop_reason(HOOK + " refuses by exit 2", payload, text))\n'
          '    return 2')


def gate(path, word=None, extra="", exit_2=False, gates=None):
    """A gatekit Stop gate importing gatekit from `gates` (the repository's source when None,
    a plugin's own root for a plugin gate)."""
    path = str(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(GATE.format(gates=gates or os.path.join(REPO, "gates"),
                             hook=os.path.basename(path),
                             word=word, extra=extra, refuse=EXIT_2 if exit_2 else PRINT))
    return path


def entry(command, timeout=None, kind="command"):
    e = {"type": kind, "command": command}
    if timeout is not None:
        e["timeout"] = timeout
    return e


def write_settings(path, entries, enabled=None):
    os.makedirs(os.path.dirname(str(path)), exist_ok=True)
    data = {"hooks": {"Stop": [{"hooks": entries}]}}
    if enabled is not None:
        data["enabledPlugins"] = enabled
    with open(str(path), "w", encoding="utf-8") as fh:
        json.dump(data, fh)


def snapshot(root):
    out = {}
    for d, dirs, files in os.walk(str(root)):
        dirs[:] = [x for x in dirs if x != "__pycache__"]
        out[os.path.relpath(d, str(root))] = None
        for f in files:
            with open(os.path.join(d, f), "rb") as fh:
                out[os.path.relpath(os.path.join(d, f), str(root))] = fh.read()
    return out


@pytest.fixture
def fx(tmp_path, monkeypatch):
    for k in list(os.environ):
        if k.startswith(("CLAUDE_", "ANTHROPIC_")):
            monkeypatch.delenv(k)
    claude = tmp_path / "claude"
    project = tmp_path / "project"
    home = tmp_path / "home"
    for d in (claude, project, home):
        d.mkdir()
    (home / "keep.txt").write_text("earlier state\n", encoding="utf-8")
    return {"tmp": tmp_path, "claude": claude, "project": project, "home": home,
            "gates": tmp_path / "gates"}


def run(fx, draft, *extra, entries=None):
    if entries is not None:
        write_settings(fx["claude"] / "settings.json", entries)
    draft_file = fx["tmp"] / "draft.txt"
    draft_file.write_text(draft, encoding="utf-8")
    argv = ["--file", str(draft_file), "--project", str(fx["project"]), "--session", "s1",
            "--home", str(fx["home"])] + list(extra)
    return preflight.main(argv, claude_dir=str(fx["claude"]))


def two_gates(fx):
    blocker = gate(fx["gates"] / "word_gate.py", word="blocked")
    passer = gate(fx["gates"] / "pass_gate.py")
    return blocker, passer, [entry('python3 "{}"'.format(blocker)),
                             entry('python3 "{}"'.format(passer))]


# ---- the named tests -----------------------------------------------------------------------------
def test_every_objection_comes_back_at_once(fx, capsys):
    blocker, passer, entries = two_gates(fx)
    second = gate(fx["gates"] / "exit_gate.py", word="blocked", exit_2=True)
    entries.append(entry('python3 "{}"'.format(second)))
    code = run(fx, "This answer is blocked twice.", entries=entries)
    out = capsys.readouterr().out
    lines = out.strip().splitlines()
    assert code == 1
    assert lines[0] == "3 gates read the draft, 2 object."
    assert lines[1] == "- {}: word_gate.py refuses the draft: This answer is blocked twice.".format(
        blocker)
    assert lines[2] == "- {}: exit_gate.py refuses by exit 2".format(second)
    assert len(lines) == 3
    assert trace.FOCUS_RESEND not in out and "Before you resend" not in out
    assert trace.LAST_REFUSAL not in out

    capsys.readouterr()
    assert run(fx, "A clean answer.", "--json", entries=entries) == 0
    got = json.loads(capsys.readouterr().out)
    assert [(g["gate"], g["verdict"]) for g in got] == [
        (blocker, "passes"), (passer, "passes"), (second, "passes")]


def test_preflight_keeps_no_state(fx, capsys):
    _blocker, _passer, entries = two_gates(fx)
    before = snapshot(fx["home"])
    for _ in range(5):  # past every cap: a count would release the draft by now
        assert run(fx, "still blocked", entries=entries) == 1
        assert capsys.readouterr().out.startswith("2 gates read the draft, 1 object.")
    assert run(fx, "now clean", entries=entries) == 0
    assert snapshot(fx["home"]) == before


def test_the_draft_travels_on_stdin(fx, capsys):
    blocker = gate(fx["gates"] / "word_gate.py", word="blocked")
    draft = 'blocked "; touch X; $(touch Y) `touch Z` \' && touch W\n second line'
    code = run(fx, draft, "--json", entries=[entry('python3 "{}"'.format(blocker))])
    got = json.loads(capsys.readouterr().out)
    assert code == 1
    assert got[0]["reason"] == "word_gate.py refuses the draft: " + draft
    for name in "XYZW":
        for where in (fx["project"], fx["tmp"], fx["gates"], os.getcwd()):
            assert not os.path.exists(os.path.join(str(where), name))


def test_a_crashed_gate_is_said_and_the_exit_is_3(fx, capsys):
    _blocker, _passer, entries = two_gates(fx)
    broken = gate(fx["gates"] / "broken_gate.py", extra='    raise RuntimeError("boom")')
    entries.append(entry('python3 "{}"'.format(broken)))
    before = snapshot(fx["home"])
    code = run(fx, "A clean answer.", entries=entries)
    out = capsys.readouterr().out.strip().splitlines()
    assert code == 3
    assert out[0] == "2 gates read the draft, 0 object."
    assert out[1].startswith("- {}: did not read (".format(broken)) and "boom" in out[1]
    assert snapshot(fx["home"]) == before  # no crash row, no marker, no crash command


def test_a_non_gate_hook_is_skipped(fx, capsys):
    blocker = gate(fx["gates"] / "word_gate.py", word="blocked")
    plain = fx["gates"] / "plain.py"
    plain.write_text("import pathlib\npathlib.Path({!r}).write_text('ran')\n".format(
        str(fx["tmp"] / "plain-ran")), encoding="utf-8")
    echo = entry("echo done > {}".format(fx["tmp"] / "echo-ran"))
    entries = [entry('python3 "{}"'.format(blocker)), entry('python3 "{}"'.format(plain)),
               echo, dict(echo)]  # the same command twice: one line
    code = run(fx, "A clean answer.", entries=entries)
    out = capsys.readouterr().out.strip().splitlines()
    assert code == 0
    assert out[0] == "1 gates read the draft, 0 object."
    skipped = [line for line in out if "skipped" in line]
    assert len(skipped) == 2 and any(str(plain) in line for line in skipped)
    assert len(out) == 3
    assert not (fx["tmp"] / "plain-ran").exists() and not (fx["tmp"] / "echo-ran").exists()


# ---- the decisions the brief leaves open -------------------------------------------------------
def install_plugin(fx, name, enabled, script="gate.py", word="blocked", folder=None, extra=""):
    """A plugin as Claude Code installs one: its own vendored gatekit, its gate importing it."""
    root = fx["tmp"] / "cache" / (folder or name)
    shutil.copytree(SRC, str(root / "gatekit"), ignore=shutil.ignore_patterns("__pycache__"))
    gate(root / "scripts" / script, word=word, extra=extra, gates=str(root))
    (root / "hooks").mkdir(parents=True)
    with open(str(root / "hooks" / "hooks.json"), "w", encoding="utf-8") as fh:
        json.dump({"hooks": {"Stop": [{"hooks": [
            entry('python3 "${CLAUDE_PLUGIN_ROOT}/scripts/' + script + '"', timeout=10)]}]}}, fh)
    reg = fx["claude"] / "plugins" / "installed_plugins.json"
    reg.parent.mkdir(exist_ok=True)
    data = json.loads(reg.read_text(encoding="utf-8")) if reg.exists() else {"plugins": {}}
    data["plugins"][name + "@market"] = [
        {"scope": "user", "installPath": str(fx["tmp"] / "gone"), "lastUpdated": "2026-12-01"},
        {"scope": "user", "installPath": str(root), "lastUpdated": "2026-11-01"}]
    reg.write_text(json.dumps(data), encoding="utf-8")
    return str(root / "scripts" / script), {name + "@market": enabled}


def test_the_three_command_shapes_and_a_file_named_twice_runs_once(fx, capsys):
    in_plugin, enabled = install_plugin(fx, "fx-plugin", True)
    in_project = gate(fx["project"] / ".claude" / "project_gate.py", word="blocked")
    absolute = gate(fx["gates"] / "abs_gate.py", word="blocked")
    write_settings(fx["claude"] / "settings.json", [
        entry('f={}; [ -f "$f" ] && exec python3 "$f"; '
              'echo \'{{"systemMessage": "abs_gate.py is missing"}}\''.format(absolute)),
        entry("python3 {}".format(absolute)),
        entry("any prompt", kind="prompt")], enabled=enabled)
    write_settings(fx["project"] / ".claude" / "settings.json", [
        entry('python3 "$CLAUDE_PROJECT_DIR/.claude/project_gate.py"')])
    write_settings(fx["project"] / ".claude" / "settings.local.json", [
        entry('python3 "${CLAUDE_PROJECT_DIR}/.claude/project_gate.py"')])
    code = run(fx, "blocked here", "--json")
    got = json.loads(capsys.readouterr().out)
    assert code == 1
    assert sorted(g["gate"] for g in got) == sorted([in_plugin, in_project, absolute])
    assert all(g["verdict"] == "objects" for g in got)


def test_a_disabled_plugin_is_not_run(fx, capsys):
    _off, enabled = install_plugin(fx, "off-plugin", False)
    on_plugin, more = install_plugin(fx, "on-plugin", True, script="other.py")
    write_settings(fx["claude"] / "settings.json", [], enabled=dict(enabled, **more))
    run(fx, "blocked here", "--json")
    got = json.loads(capsys.readouterr().out)
    assert [g["gate"] for g in got] == [on_plugin]


def test_a_project_setting_turns_a_plugin_off(fx, capsys):
    _gate, enabled = install_plugin(fx, "fx-plugin", True)
    write_settings(fx["claude"] / "settings.json", [], enabled=enabled)
    write_settings(fx["project"] / ".claude" / "settings.local.json", [],
                   enabled={"fx-plugin@market": False})
    assert run(fx, "blocked here") == 0
    assert capsys.readouterr().out.strip() == "0 gates read the draft, 0 object."


def test_an_error_row_and_a_bad_output_are_said_not_read(fx, capsys):
    judge = gate(fx["gates"] / "judge_gate.py", extra=(
        '    trace.trace(HOOK, "Stop", "judge_error", payload, detail="no key")\n'
        '    return 0'))
    noisy = gate(fx["gates"] / "noisy_gate.py", extra='    print("not json")\n    return 0')
    odd = gate(fx["gates"] / "odd_gate.py", extra='    return 5')
    code = run(fx, "A clean answer.", entries=[entry('python3 "{}"'.format(p))
                                               for p in (judge, noisy, odd)])
    out = capsys.readouterr().out.strip().splitlines()
    assert code == 3
    assert out[0] == "0 gates read the draft, 0 object."
    assert out[1] == "- {}: did not read (judge_error: no key)".format(judge)
    assert out[2].startswith("- {}: did not read (".format(noisy)) and "not json" in out[2]
    assert out[3].startswith("- {}: did not read (exit 5".format(odd))


def test_a_timeout_kills_the_gate_and_is_said(fx, capsys):
    pid_file = fx["tmp"] / "child.pid"
    slow = gate(fx["gates"] / "slow_gate.py", extra=(
        '    import subprocess\n'
        '    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])\n'
        '    open({!r}, "w").write(str(child.pid))\n'
        '    time.sleep(60)').format(str(pid_file)))
    blocker = gate(fx["gates"] / "word_gate.py", word="blocked")
    start = time.time()
    code = run(fx, "blocked", entries=[entry('python3 "{}"'.format(slow), timeout=2),
                                       entry('python3 "{}"'.format(blocker))])
    out = capsys.readouterr().out.strip().splitlines()
    assert time.time() - start < 30
    assert code == 1
    assert out[0] == "1 gates read the draft, 1 object."
    assert out[2] == "- {}: did not read (timeout after 2s)".format(slow)
    pid = int(pid_file.read_text())
    for _ in range(50):
        try:
            os.kill(pid, 0)
        except OSError:
            break
        time.sleep(0.1)
    else:
        pytest.fail("the gate's child outlived the timeout")


def test_the_gate_gets_the_payload_the_env_and_the_cwd(fx, capsys):
    seen = fx["tmp"] / "seen.json"
    spy = gate(fx["gates"] / "spy_gate.py", extra=(
        '    json.dump({{"payload": payload, "cwd": os.getcwd(), "argv": sys.argv[1:],\n'
        '               "project": os.environ.get("CLAUDE_PROJECT_DIR")}},\n'
        '              open({!r}, "w"))').format(str(seen)))
    transcript = fx["tmp"] / "t.jsonl"
    transcript.write_text("", encoding="utf-8")
    run(fx, "the draft", "--transcript", str(transcript),
        entries=[entry('python3 "{}"'.format(spy))])
    got = json.loads(seen.read_text(encoding="utf-8"))
    assert got["payload"] == {
        "hook_event_name": "Stop", "session_id": "s1", "transcript_path": str(transcript),
        "cwd": str(fx["project"]), "stop_hook_active": True,
        "last_assistant_message": "the draft", "preflight": True}
    assert os.path.realpath(got["cwd"]) == os.path.realpath(str(fx["project"]))
    assert got["project"] == str(fx["project"])
    assert got["argv"] == []  # --home was taken out by trace.configure


def folder(fx):
    return fx["claude"] / "projects" / preflight.project_folder_name(str(fx["project"]))


def test_the_transcript_is_found_from_the_session(fx, monkeypatch):
    own = folder(fx)
    own.mkdir(parents=True)
    other = fx["claude"] / "projects" / "-elsewhere"
    other.mkdir()
    for path, age in ((own / "old.jsonl", 100), (own / "new.jsonl", 10),
                      (other / "far.jsonl", 1)):
        path.write_text("", encoding="utf-8")
        os.utime(str(path), (time.time() - age, time.time() - age))
    claude, project = str(fx["claude"]), str(fx["project"])
    assert preflight.project_folder_name("/a/b.c_d") == "-a-b-c-d"
    assert preflight.resolve(project, "old", None, claude) == ("old", str(own / "old.jsonl"))
    assert preflight.resolve(project, "far", None, claude) == ("far", str(other / "far.jsonl"))
    assert preflight.resolve(project, "", None, claude) == ("new", str(own / "new.jsonl"))
    monkeypatch.setenv("CLAUDE_SESSION_ID", "old")
    assert preflight.resolve(project, "", None, claude)[0] == "old"
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "far")
    assert preflight.resolve(project, "", None, claude) == ("far", str(other / "far.jsonl"))
    assert preflight.resolve(project, "", "/x.jsonl", claude) == ("far", "/x.jsonl")


def test_the_draft_can_come_on_stdin_and_an_empty_one_is_a_usage_error(fx, capsys,
                                                                         monkeypatch):
    blocker = gate(fx["gates"] / "word_gate.py", word="blocked")
    write_settings(fx["claude"] / "settings.json", [entry('python3 "{}"'.format(blocker))])
    monkeypatch.setattr(sys, "stdin", io.StringIO("blocked from stdin"))
    assert preflight.main(["--file", "-", "--project", str(fx["project"]), "--session", "s1",
                           "--home", str(fx["home"])], claude_dir=str(fx["claude"])) == 1
    capsys.readouterr()
    out = subprocess.run([sys.executable, PREFLIGHT_PY, "--file", "-"], input="  \n",
                         capture_output=True, text=True, env=clean_env(), timeout=60)
    assert out.returncode == 64
    assert len(out.stderr.strip().splitlines()) == 1 and out.stdout == ""


# ---- fix round 1: spaces, missing files, detached children, the deadline, a killed reader -----
def test_a_gate_in_a_folder_with_a_space_is_run(fx, capsys):
    project = fx["tmp"] / "My Proj"
    in_project = gate(project / ".claude" / "g.py", word="blocked")
    in_plugin, enabled = install_plugin(fx, "fx-plugin", True, folder="fx plugin")
    write_settings(fx["claude"] / "settings.json", [], enabled=enabled)
    write_settings(project / ".claude" / "settings.json", [
        entry('python3 "$CLAUDE_PROJECT_DIR/.claude/g.py"')])
    draft = fx["tmp"] / "draft.txt"
    draft.write_text("blocked here", encoding="utf-8")
    code = preflight.main(["--file", str(draft), "--project", str(project), "--session", "s1",
                           "--home", str(fx["home"]), "--json"], claude_dir=str(fx["claude"]))
    got = json.loads(capsys.readouterr().out)
    assert code == 1
    assert sorted((g["gate"], g["verdict"]) for g in got) == sorted(
        [(in_project, "objects"), (in_plugin, "objects")])


def test_a_missing_file_did_not_read_and_the_exit_is_3(fx, capsys):
    blocker = gate(fx["gates"] / "word_gate.py", word="blocked")
    gone = str(fx["gates"] / "gone_gate.py")
    code = run(fx, "A clean answer.", entries=[
        entry('python3 "{}"'.format(blocker)), entry("python3 {}".format(gone))])
    out = capsys.readouterr().out.strip().splitlines()
    assert code == 3
    assert out == ["1 gates read the draft, 0 object.",
                   "- {}: did not read (file missing)".format(gone)]


def test_the_third_shape_with_its_file_missing(fx, capsys):
    """The hook guards its own file: absent, it runs harmlessly on a real pass, so it is no
    gate that failed to read (final review, finding 4)."""
    gone = str(fx["gates"] / "abs_gate.py")
    blocker = gate(fx["gates"] / "word_gate.py", word="blocked")
    command = ('f={}; [ -f "$f" ] && exec python3 "$f"; '
               'echo \'{{"systemMessage": "abs_gate.py is missing"}}\''.format(gone))
    code = run(fx, "A clean answer.", entries=[entry(command),
                                               entry('python3 "{}"'.format(blocker))])
    out = capsys.readouterr().out.strip().splitlines()
    assert code == 0
    assert out == ["1 gates read the draft, 0 object.",
                   "- {}: skipped (the hook's own guard: file absent)".format(command)]


def test_home_is_expanded_like_a_tilde(fx, capsys):
    user_home = os.path.dirname(str(fx["claude"]))
    gate(os.path.join(user_home, "hooks", "home_gate.py"), word="blocked")
    for command in ('python3 "$HOME/hooks/home_gate.py"', "python3 ${HOME}/hooks/home_gate.py",
                    "python3 ~/hooks/home_gate.py"):
        assert run(fx, "blocked", entries=[entry(command)]) == 1, command
        assert capsys.readouterr().out.startswith("1 gates read the draft, 1 object.")


DETACH = ('    import subprocess\n'
          '    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"],\n'
          '                             start_new_session=True)\n'
          '    open({pid!r}, "w").write(str(child.pid))\n')


def _reap(pid_file):
    try:
        os.kill(int(pid_file.read_text()), 9)
    except (OSError, ValueError):
        pass


def test_a_detached_child_holding_the_output_does_not_hold_the_reader(fx, capsys):
    pid_file = fx["tmp"] / "detached.pid"
    left = gate(fx["gates"] / "left_gate.py", word="blocked",
                extra=DETACH.format(pid=str(pid_file)))
    try:
        start = time.time()
        code = run(fx, "blocked", entries=[entry('python3 "{}"'.format(left), timeout=20)])
        took = time.time() - start
        out = capsys.readouterr().out.strip().splitlines()
    finally:
        _reap(pid_file)
    assert took < 6, took
    assert code == 1
    assert out[1] == "- {}: left_gate.py refuses the draft: blocked".format(left)


def test_a_detached_child_after_a_timeout_does_not_hold_the_reader(fx, capsys):
    pid_file = fx["tmp"] / "detached.pid"
    slow = gate(fx["gates"] / "slow_gate.py", extra=DETACH.format(pid=str(pid_file))
                + '    time.sleep(60)')
    try:
        start = time.time()
        code = run(fx, "blocked", entries=[entry('python3 "{}"'.format(slow), timeout=1)])
        took = time.time() - start
        out = capsys.readouterr().out.strip().splitlines()
    finally:
        _reap(pid_file)
    assert took < 6, took
    assert code == 3
    assert out[1] == "- {}: did not read (timeout after 1s)".format(slow)


def test_the_deadline_reports_the_slow_gate_and_keeps_the_fast_objection(fx, capsys):
    slow = gate(fx["gates"] / "slow_gate.py", extra='    time.sleep(60)')
    blocker = gate(fx["gates"] / "word_gate.py", word="blocked")
    write_settings(fx["claude"] / "settings.json", [
        entry('python3 "{}"'.format(slow), timeout=60), entry('python3 "{}"'.format(blocker))])
    draft = fx["tmp"] / "draft.txt"
    draft.write_text("blocked", encoding="utf-8")
    start = time.time()
    code = preflight.main(["--file", str(draft), "--project", str(fx["project"]),
                           "--session", "s1", "--home", str(fx["home"])],
                          claude_dir=str(fx["claude"]), deadline_s=2)
    assert time.time() - start < 10
    out = capsys.readouterr().out.strip().splitlines()
    assert code == 1
    assert out == ["1 gates read the draft, 1 object.",
                   "- {}: word_gate.py refuses the draft: blocked".format(blocker),
                   "- {}: did not read (deadline)".format(slow)]


DRIVER = '''import sys
sys.path.insert(0, {gates!r})
from gatekit import preflight
sys.exit(preflight.main(sys.argv[2:], claude_dir=sys.argv[1]))
'''


def test_a_terminated_reader_leaves_no_gate_running(fx):
    pid_file = fx["tmp"] / "gate.pid"
    slow = gate(fx["gates"] / "slow_gate.py",
                extra='    open({!r}, "w").write(str(os.getpid()))\n    time.sleep(60)'.format(
                    str(pid_file)))
    write_settings(fx["claude"] / "settings.json", [entry('python3 "{}"'.format(slow))])
    driver = fx["tmp"] / "driver.py"
    driver.write_text(DRIVER.format(gates=os.path.join(REPO, "gates")), encoding="utf-8")
    draft = fx["tmp"] / "draft.txt"
    draft.write_text("blocked", encoding="utf-8")
    reader = subprocess.Popen([sys.executable, str(driver), str(fx["claude"]), "--file",
                               str(draft), "--project", str(fx["project"]), "--session", "s1",
                               "--home", str(fx["home"])], env=clean_env(),
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(300):
        if pid_file.exists() and pid_file.read_text():
            break
        time.sleep(0.1)
    gate_pid = int(pid_file.read_text())
    reader.terminate()
    assert reader.wait(timeout=20) == 143
    for _ in range(50):
        try:
            os.kill(gate_pid, 0)
        except OSError:
            break
        time.sleep(0.1)
    else:
        os.kill(gate_pid, 9)
        pytest.fail("the gate outlived its reader")


def test_an_unguarded_message_is_a_gate_that_did_not_read(fx, capsys):
    early = gate(fx["gates"] / "early_gate.py", extra=(
        '    print(json.dumps({"systemMessage": "early_gate.py crashed (x): this turn goes on '
        'UNGUARDED."}))\n    return 0'))
    code = run(fx, "A clean answer.", entries=[entry('python3 "{}"'.format(early))])
    out = capsys.readouterr().out.strip().splitlines()
    assert code == 3
    assert out[1].startswith("- {}: did not read (".format(early)) and "UNGUARDED" in out[1]


def test_a_hash_in_a_path_and_a_shell_wrapper_are_read(tmp_path):
    project = str(tmp_path)
    assert preflight.py_names("python3 /a/b#c/x.py", "", project) == ["/a/b#c/x.py"]
    wrapped = preflight.py_names("bash -c 'python3 \"$CLAUDE_PROJECT_DIR/x.py\"; true'", "",
                                 project)
    assert wrapped == [project + "/x.py"]


# ---- final review: the plugin's data folder, an older gatekit, a hook's own guard ---------------
def test_a_plugin_gate_reads_its_own_data_folder(fx, capsys, monkeypatch):
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(fx["tmp"] / "leaked"))
    data_gate = (
        '    if not os.path.isfile(os.path.join(trace.data_dir(), "marker")):\n'
        '        return 0')
    in_plugin, enabled = install_plugin(fx, "fx-plugin", True, extra=data_gate)
    leak = gate(fx["gates"] / "leak_gate.py", word="blocked",
                extra='    if "CLAUDE_PLUGIN_DATA" not in os.environ:\n        return 0')
    write_settings(fx["claude"] / "settings.json", [entry('python3 "{}"'.format(leak))],
                   enabled=enabled)
    data = fx["claude"] / "plugins" / "data" / "fx-plugin-market"
    data.mkdir(parents=True)
    (data / "marker").write_text("x", encoding="utf-8")
    draft = fx["tmp"] / "draft.txt"
    draft.write_text("blocked", encoding="utf-8")
    code = preflight.main(["--file", str(draft), "--project", str(fx["project"]),
                           "--session", "s1", "--json"], claude_dir=str(fx["claude"]))
    got = {g["gate"]: g["verdict"] for g in json.loads(capsys.readouterr().out)}
    assert code == 1
    assert got == {leak: "passes", in_plugin: "objects"}
    assert preflight.plugin_data_dir("choice-gate@trimwrit", "/c") == \
        "/c/plugins/data/choice-gate-trimwrit"


def test_a_plugin_on_an_older_gatekit_is_not_started(fx, capsys):
    ran = fx["tmp"] / "older-ran"
    in_plugin, enabled = install_plugin(
        fx, "old-plugin", True, extra='    open({!r}, "w").write("ran")'.format(str(ran)))
    (fx["tmp"] / "cache" / "old-plugin" / "gatekit" / "trace.py").write_text(
        "# a gatekit that predates the draft read\n", encoding="utf-8")
    write_settings(fx["claude"] / "settings.json", [], enabled=enabled)
    code = run(fx, "blocked")
    out = capsys.readouterr().out.strip().splitlines()
    assert code == 3
    assert out == ["0 gates read the draft, 0 object.",
                   "- {}: did not read (its gatekit is older than the draft read: update the "
                   "plugin)".format(in_plugin)]
    assert not ran.exists()


def test_a_gate_that_never_acknowledges_did_not_read(fx, capsys):
    mute = fx["gates"] / "mute_gate.py"
    mute.parent.mkdir(parents=True, exist_ok=True)
    mute.write_text(
        "import json, sys  # holds the mark chain_should_block, imports no gatekit\n"
        "sys.stdin.read()\n"
        "print(json.dumps({'decision': 'block', 'reason': 'mute refuses'}))\n",
        encoding="utf-8")
    code = run(fx, "blocked", entries=[entry('python3 "{}"'.format(mute))])
    out = capsys.readouterr().out.strip().splitlines()
    assert code == 3
    assert out == ["0 gates read the draft, 0 object.",
                   "- {}: did not read (it did not acknowledge the draft read: its gatekit is "
                   "older)".format(mute)]


@pytest.mark.parametrize("command", [
    'echo \'{"systemMessage": "notify.py is missing"}\'',
    "node hook.js # see run.py",
    'bash -c "echo run x.py"',
    "cat notes.py",
])
def test_a_word_outside_a_python_call_is_no_gate(fx, command):
    (fx["project"] / "notify.py").write_text("chain_should_block\n", encoding="utf-8")
    assert preflight.py_names(command, "", str(fx["project"])) == []
    assert preflight.gate_file(command, "", str(fx["project"]))[0] == "skipped"


def test_the_interpreter_forms_are_read(fx):
    project = str(fx["project"])
    for command in ("python3 /x/a.py", "/usr/bin/python3.12 -u /x/a.py", "exec python /x/a.py",
                    "env FOO=1 python3 /x/a.py", "/usr/bin/env python3 /x/a.py",
                    'g=/x/a.py; exec python3 "$g"', "python3 /x/a.py # a comment b.py"):
        assert preflight.py_names(command, "", project) == ["/x/a.py"], command
    assert preflight.py_names("python3 -m pkg.mod x.py", "", project) == []


@pytest.mark.parametrize("command", [
    "timeout 30 python3 /x/a.py", "timeout -s KILL 30 python3 /x/a.py", "nice python3 /x/a.py",
    "nice -n 5 python3 /x/a.py", "command python3 /x/a.py", "nohup python3 /x/a.py",
    "time python3 /x/a.py", "stdbuf -oL python3 /x/a.py", "uv run python /x/a.py",
    "uv run --with requests python3 /x/a.py", 'bash -lc "python3 /x/a.py"',
    "echo '# x'; python3 /x/a.py", 'echo "a #b"; python3 /x/a.py'])
def test_a_wrapped_interpreter_is_read(fx, command):
    assert preflight.py_names(command, "", str(fx["project"])) == ["/x/a.py"]


def test_a_command_form_not_understood_did_not_read(fx, capsys):
    blocker = gate(fx["gates"] / "word_gate.py", word="blocked")
    code = run(fx, "A clean answer.", entries=[entry('mytool --run "{}"'.format(blocker))])
    out = capsys.readouterr().out.strip().splitlines()
    assert code == 3
    assert out == ["0 gates read the draft, 0 object.",
                   "- {}: did not read (command form not understood)".format(blocker)]


def test_a_gate_that_fails_before_acknowledging_says_how(fx, capsys):
    early = fx["gates"] / "early_gate.py"
    early.parent.mkdir(parents=True, exist_ok=True)
    early.write_text("import sys  # chain_should_block\n"
                     "sys.stderr.write('first line\\nImportError: no gatekit here\\n')\n"
                     "sys.exit(1)\n", encoding="utf-8")
    code = run(fx, "A clean answer.", entries=[entry('python3 "{}"'.format(early))])
    out = capsys.readouterr().out.strip().splitlines()
    assert code == 3
    assert out[1] == ("- {}: did not read (it did not acknowledge the draft read: exit 1, "
                      "ImportError: no gatekit here)".format(early))


@pytest.mark.parametrize("form", ['{p}', 'exec {p}', 'uv run {p}', 'uv run --script {p}',
                                  '"$CLAUDE_PROJECT_DIR/.claude/x.py"'])
def test_a_gate_run_as_the_command_word_did_not_read(fx, capsys, form):
    blocker = gate(fx["gates"] / "word_gate.py", word="blocked")
    in_project = gate(fx["project"] / ".claude" / "x.py", word="blocked")
    command = form.format(p=blocker)
    want = in_project if "CLAUDE_PROJECT_DIR" in form else blocker
    assert preflight.gate_file(command, "", str(fx["project"])) == ("unknown", want)
    assert run(fx, "blocked", entries=[entry(command)]) == 3
    assert capsys.readouterr().out.strip().splitlines()[1] == \
        "- {}: did not read (command form not understood)".format(want)


def test_env_dash_s_still_reads_the_interpreter(fx):
    assert preflight.py_names("/usr/bin/env -S python3 -u /x/a.py", "",
                              str(fx["project"])) == ["/x/a.py"]
