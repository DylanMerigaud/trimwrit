import json
import os
import shutil
import subprocess
import sys
import time

import pytest

# relies on tests/gates being a regular package while the root gates/ has no __init__.py
from gates._hook import clean_env, rows, write_config

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(REPO, "gates", "gatekit")
sys.path.insert(0, os.path.join(REPO, "gates"))
from gatekit import trace  # noqa: E402

# every real Stop refusal names the preflight command of the gatekit copy that refused (in a
# whole run `gatekit` may resolve to a plugin's vendored copy, identical but elsewhere)
HINT = ("Before you resend, read the draft with every end-of-turn gate at once: "
        "`python3 {} --file DRAFT`.".format(
            os.path.join(os.path.dirname(os.path.abspath(trace.__file__)), "preflight.py")))

GATE = '''import json, os, sys
PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PLUGIN_ROOT)
from gatekit import trace, transcript  # noqa: E402
HOOK = "fixture_gate.py"


def body():
    payload = trace.read_payload()
    trace.plugin_settings(payload, root=PLUGIN_ROOT)
    text = transcript.final_text(payload)
    if "CRASHME" in text:
        raise RuntimeError("boom")
    if "BLOCKME" not in text:
        trace.chain_clear(HOOK, payload)
        return 0
    if not trace.chain_should_block(HOOK, payload, "fixture"):
        print(trace.cap_message(HOOK, "fixture"))
        return 0
    trace.witness("fixture", "Stop", "fixture_block", payload)
    print(json.dumps({"decision": "block", "reason": "fixture"}))
    return 0


if __name__ == "__main__":
    trace.configure(sys.argv)
    sys.exit(trace.run(HOOK, "Stop", body, 8))
'''


@pytest.fixture
def fx(tmp_path):
    plugin = tmp_path / "plugin"
    (plugin / "scripts").mkdir(parents=True)
    shutil.copytree(SRC, str(plugin / "gatekit"), ignore=shutil.ignore_patterns("__pycache__"))
    (plugin / "defaults.json").write_text(json.dumps(
        {"section": "fixture", "defaults": {"cap": 3}}), encoding="utf-8")
    (plugin / "scripts" / "fixture_gate.py").write_text(GATE, encoding="utf-8")
    home = tmp_path / "home"
    home.mkdir()
    return plugin, home


def call(fx, message, session="s1", active=False, raw=None):
    plugin, home = fx
    payload = raw if raw is not None else json.dumps({
        "session_id": session, "stop_hook_active": active, "last_assistant_message": message,
        "cwd": str(home)})
    return subprocess.run(
        [sys.executable, str(plugin / "scripts" / "fixture_gate.py"), "--home", str(home)],
        input=payload, capture_output=True, text=True, env=clean_env(), cwd=str(home),
        timeout=60)


def health(fx):
    return rows(os.path.join(str(fx[1]), "hook-health.jsonl"))


def refusals(fx):
    return rows(os.path.join(str(fx[1]), "door-refusals.jsonl"))


def wait_for(path, needle, seconds=5.0):
    end = time.time() + seconds
    while time.time() < end:
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            if needle in text:
                return text
        except FileNotFoundError:
            pass
        time.sleep(0.05)
    return ""


def test_three_blocks_in_a_row_then_the_cap(fx):
    for i in range(3):
        out = call(fx, "BLOCKME", active=i > 0)
        assert json.loads(out.stdout)["decision"] == "block"
    out = call(fx, "BLOCKME", active=True)
    assert out.returncode == 0
    assert "3 blocks in a row" in json.loads(out.stdout)["systemMessage"]
    caps = [r for r in health(fx) if r["outcome"] == "cap"]
    assert len(caps) == 1 and caps[0]["blocks"] == 3


def test_a_new_chain_after_a_cap_blocks_again(fx):
    for i in range(3):
        call(fx, "BLOCKME", active=i > 0)
    call(fx, "BLOCKME", active=True)
    out = call(fx, "BLOCKME", active=False)
    assert json.loads(out.stdout)["decision"] == "block"


def test_a_clean_answer_resets_the_count(fx):
    call(fx, "BLOCKME")
    call(fx, "BLOCKME", active=True)
    assert call(fx, "all good", active=True).stdout == ""
    # chain_clear removed the count: three more blocks inside the same chain do not cap
    # (without chain_clear the third would hit the cap)
    for _ in range(3):
        out = call(fx, "BLOCKME", active=True)
        assert json.loads(out.stdout)["decision"] == "block"
    assert not [r for r in health(fx) if r["outcome"] == "cap"]


def test_a_crash_is_loud_and_the_next_clean_run_recovers(fx):
    out = call(fx, "CRASHME")
    assert out.returncode == 0
    assert "UNGUARDED" in json.loads(out.stdout)["systemMessage"]
    assert [r["outcome"] for r in health(fx)] == ["crash"]
    out = call(fx, "fine")
    assert (out.returncode, out.stdout) == (0, "")
    assert [r["outcome"] for r in health(fx)] == ["crash", "recovered"]


def test_the_crash_command_hears_the_crash_and_the_recovery(fx):
    _, home = fx
    (home / "autofix.py").write_text(
        "import sys\nopen(sys.argv[0].replace('autofix.py', 'autofix.log'), 'a').write("
        "' '.join(sys.argv[1:]) + '\\n')\n", encoding="utf-8")
    call(fx, "CRASHME")
    log = wait_for(str(home / "autofix.log"), "--detail")  # the child is detached: poll
    assert "record hook:fixture_gate.py --detail" in log
    call(fx, "fine")
    log = wait_for(str(home / "autofix.log"), "--ok")
    assert "record hook:fixture_gate.py --ok" in log


def test_each_block_is_witnessed_and_a_door_ledger_takes_over(fx):
    _, home = fx
    call(fx, "BLOCKME")
    got = refusals(fx)
    assert len(got) == 1 and got[0]["door"] == "fixture"
    (home / "door_ledger.py").write_text(
        "import os\n\ndef log(door, event, reason_class, session_id):\n"
        "    with open(os.path.join(os.path.dirname(__file__), 'dl.log'), 'a') as fh:\n"
        "        fh.write('%s %s %s %s\\n' % (door, event, reason_class, session_id))\n"
        "    return True\n", encoding="utf-8")
    os.remove(str(home / "door-refusals.jsonl"))
    call(fx, "BLOCKME", session="s2")
    assert (home / "dl.log").read_text().strip() == "fixture Stop fixture_block s2"
    assert not (home / "door-refusals.jsonl").exists()


@pytest.mark.parametrize("bad", [json.dumps({"fixture": {"nokey": 1}}),
                                 json.dumps({"trace": {"nokey": 1}}), "{not json"])
def test_a_broken_config_is_a_loud_crash_never_a_silent_allow(fx, bad):
    _, home = fx
    (home / "trimwrit-gates.json").write_text(bad, encoding="utf-8")
    out = call(fx, "BLOCKME")
    assert out.returncode == 0
    assert "UNGUARDED" in json.loads(out.stdout)["systemMessage"]
    crash = [r for r in health(fx) if r["outcome"] == "crash"]
    assert len(crash) == 1
    if "nokey" in bad:
        assert "nokey" in crash[0]["detail"]


def test_a_typed_config_file_is_read(fx):
    _, home = fx
    write_config(str(home), {"fixture": {"cap": 5}})
    assert json.loads(call(fx, "BLOCKME").stdout)["decision"] == "block"


def test_a_non_object_payload_is_a_crash(fx):
    out = call(fx, None, raw="[1, 2]")
    assert out.returncode == 0
    assert [r["outcome"] for r in health(fx)] == ["crash"]


def test_the_witness_cli_does_not_care_where_the_options_sit(tmp_path):
    out = subprocess.run(
        [sys.executable, os.path.join(SRC, "trace.py"), "--home", str(tmp_path), "--session", "s9",
         "witness", "d", "Stop", "c"], capture_output=True, text=True, env=clean_env(),
        cwd=str(tmp_path), timeout=60)
    assert out.returncode == 0
    got = rows(os.path.join(str(tmp_path), "door-refusals.jsonl"))
    assert [(r["door"], r["session"]) for r in got] == [("d", "s9")]


def test_the_witness_cli_writes_one_row(tmp_path):
    out = subprocess.run(
        [sys.executable, os.path.join(SRC, "trace.py"), "witness", "d", "PreToolUse", "c",
         "--session", "s1", "--home", str(tmp_path)], capture_output=True, text=True,
        env=clean_env(), cwd=str(tmp_path), timeout=60)
    assert out.returncode == 0
    got = rows(os.path.join(str(tmp_path), "door-refusals.jsonl"))
    assert len(got) == 1
    assert {k: got[0][k] for k in ("door", "event", "reason_class", "session")} == {
        "door": "d", "event": "PreToolUse", "reason_class": "c", "session": "s1"}
    assert "at" in got[0]


def test_an_explicit_root_wins_over_gatekits_own_location(tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    (other / "defaults.json").write_text(json.dumps(
        {"section": "elsewhere", "defaults": {"k": 9}}), encoding="utf-8")
    trace.configure(["x", "--home", str(tmp_path / "h")])
    try:
        assert trace.plugin_settings({"cwd": str(tmp_path)}, root=str(other)) == {"k": 9}
    finally:
        trace._HOME = None
        trace._SETTINGS = None


def test_transcript_prefers_the_payload_then_the_last_main_thread_row(tmp_path):
    from gatekit import transcript
    path = tmp_path / "t.jsonl"
    rows_ = [
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "first"}]}},
        {"type": "assistant", "isSidechain": True,
         "message": {"content": [{"type": "text", "text": "side"}]}},
        {"type": "assistant", "message": {"content": "plain string"}},
        {"type": "assistant", "message": {"content": [{"type": "tool_use"}]}},
    ]
    path.write_text("\n".join(json.dumps(r) for r in rows_) + "\nnot json\n", encoding="utf-8")
    assert transcript.last_assistant_text(str(path)) == "plain string"
    assert transcript.last_assistant_text(str(tmp_path / "missing")) == ""
    assert transcript.final_text({"last_assistant_message": "live",
                                  "transcript_path": str(path)}) == "live"
    assert transcript.final_text({"transcript_path": str(path)}) == "plain string"


# ---- a long session runs the installed version ------------------------------------------------
# 2026-11-03 to 11-06: a session opened on handback-gate 0.5.0 ran it for three days, through 0.6.0,
# 0.7.0 and 0.7.1, because Claude Code fixes ${CLAUDE_PLUGIN_ROOT} when a session starts.

STAMPED = '''#!/usr/bin/env python3
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gatekit import trace  # noqa: E402

trace.configure(sys.argv)
print("{version} " + " ".join(sys.argv[1:]) + " " + sys.stdin.read())
'''


def install(tmp_path, *versions):
    """A plugin cache holding `versions`, every script printing its version, its argv and stdin."""
    roots = {}
    for version in versions:
        root = tmp_path / "plugins" / "cache" / "market" / "fixture" / version
        (root / "scripts").mkdir(parents=True)
        shutil.copytree(SRC, str(root / "gatekit"), ignore=shutil.ignore_patterns("__pycache__"))
        (root / "scripts" / "gate.py").write_text(STAMPED.replace("{version}", version),
                                                  encoding="utf-8")
        roots[version] = root
    return roots


def registry(tmp_path, *entries):
    path = tmp_path / "plugins" / "installed_plugins.json"
    path.write_text(json.dumps({"version": 2, "plugins": {"fixture@market": [
        {"scope": "user", "installPath": str(p), "lastUpdated": at} for p, at in entries]}}),
        encoding="utf-8")


def run_version(root, *args):
    return subprocess.run([sys.executable, str(root / "scripts" / "gate.py")] + list(args),
                          input="the payload", capture_output=True, text=True, env=clean_env(),
                          timeout=60)


def test_an_older_copy_hands_over_to_the_installed_version(tmp_path):
    roots = install(tmp_path, "0.7.1", "0.8.0")
    registry(tmp_path, (roots["0.8.0"], "2026-11-07T10:00:00.000Z"))
    r = run_version(roots["0.7.1"], "--prime")
    assert (r.returncode, r.stdout.strip()) == (0, "0.8.0 --prime the payload"), r.stderr


def test_the_argv_reaches_the_new_copy_before_home_is_taken_out(tmp_path):
    roots = install(tmp_path, "0.7.1", "0.8.0")
    registry(tmp_path, (roots["0.8.0"], "2026-11-07T10:00:00.000Z"))
    r = run_version(roots["0.7.1"], "--home", str(tmp_path), "--prime")
    assert r.stdout.strip() == "0.8.0 --prime the payload", r.stderr


def test_the_newest_entry_of_the_registry_wins(tmp_path):
    roots = install(tmp_path, "0.7.1", "0.8.0")
    registry(tmp_path, (roots["0.7.1"], "2026-11-01T10:00:00.000Z"),
             (roots["0.8.0"], "2026-11-07T10:00:00.000Z"))
    assert run_version(roots["0.7.1"]).stdout.strip() == "0.8.0  the payload"


@pytest.mark.parametrize("broken", [
    None,                                       # no registry at all
    "{not json",                                # unreadable
    json.dumps({"version": 2}),                 # no plugins map
    json.dumps({"plugins": {"other@market": []}}),   # not installed
    json.dumps({"plugins": {"fixture@market": 3}}),  # a shape it does not know
])
def test_a_registry_it_cannot_read_leaves_the_running_copy_in_charge(tmp_path, broken):
    roots = install(tmp_path, "0.7.1")
    if broken is not None:
        (tmp_path / "plugins" / "installed_plugins.json").write_text(broken, encoding="utf-8")
    r = run_version(roots["0.7.1"])
    assert (r.returncode, r.stdout.strip()) == (0, "0.7.1  the payload"), r.stderr


def test_the_installed_copy_does_not_loop_on_itself(tmp_path):
    roots = install(tmp_path, "0.8.0")
    registry(tmp_path, (roots["0.8.0"], "2026-11-07T10:00:00.000Z"))
    assert run_version(roots["0.8.0"]).stdout.strip() == "0.8.0  the payload"


def test_a_registry_naming_a_directory_without_the_script_changes_nothing(tmp_path):
    roots = install(tmp_path, "0.7.1", "0.8.0")
    (roots["0.8.0"] / "scripts" / "gate.py").unlink()
    registry(tmp_path, (roots["0.8.0"], "2026-11-07T10:00:00.000Z"))
    assert run_version(roots["0.7.1"]).stdout.strip() == "0.7.1  the payload"
    registry(tmp_path, (tmp_path / "gone", "2026-11-07T10:00:00.000Z"))
    assert run_version(roots["0.7.1"]).stdout.strip() == "0.7.1  the payload"


def test_a_copy_outside_a_plugin_cache_never_looks_at_a_registry(tmp_path):
    root = tmp_path / "plugins" / "fixture"
    (root / "scripts").mkdir(parents=True)
    shutil.copytree(SRC, str(root / "gatekit"), ignore=shutil.ignore_patterns("__pycache__"))
    (root / "scripts" / "gate.py").write_text(STAMPED.replace("{version}", "repo"),
                                              encoding="utf-8")
    assert run_version(root).stdout.strip() == "repo  the payload"


# ---- the resend sentence and the refused length (stop_block) ----------------------------------
@pytest.fixture
def at_home(tmp_path, monkeypatch):
    monkeypatch.setattr(trace, "_HOME", str(tmp_path))
    monkeypatch.setattr(trace, "_PAYLOAD", {})
    monkeypatch.delenv("CLAUDE_SESSION_ID", raising=False)
    return tmp_path


def test_stop_block_appends_the_resend_sentence_once(at_home):
    body = json.loads(trace.stop_block("Fix it. (x-gate)", {"session_id": "r1"}))
    assert body == {"decision": "block",
                    "reason": "Fix it. (x-gate) " + HINT + " " + trace.FOCUS_RESEND}
    again = json.loads(trace.stop_block(body["reason"], {"session_id": "r1"}))
    assert again["reason"] == body["reason"]
    assert again["reason"].count(trace.FOCUS_RESEND) == 1


def test_stop_block_records_reads_and_clears_the_refused_length(at_home):
    p = {"session_id": "r2"}
    assert trace.refused_len(p) is None
    trace.stop_block("no", p, "x" * 900)
    with open(trace.session_file("r2", ".refused"), encoding="utf-8") as fh:
        row = json.load(fh)
    assert row["len"] == 900 and row["at"]
    assert trace.refused_len(p) == 900
    # a shorter re-answer refused in the same stop chain keeps the longest
    trace.stop_block("no", p, "x" * 300)
    assert trace.refused_len(p) == 900
    trace.clear_refused(p)
    assert trace.refused_len(p) is None
    trace.clear_refused(p)  # clearing twice is no error


def test_an_old_record_is_neither_read_nor_kept(at_home):
    p = {"session_id": "r3"}
    with open(trace.session_file("r3", ".refused"), "w", encoding="utf-8") as fh:
        json.dump({"len": 5000, "at": "2026-01-01T00:00:00+00:00"}, fh)
    assert trace.refused_len(p) is None
    trace.stop_block("no", p, "y" * 40)
    assert trace.refused_len(p) == 40


def test_stop_block_works_with_no_session_and_no_text(at_home):
    body = json.loads(trace.stop_block("Plain.", None, "some refused text"))
    assert body["reason"] == "Plain. " + HINT + " " + trace.FOCUS_RESEND
    assert trace.refused_len(None) is None
    assert not [f for f in os.listdir(trace.state_dir()) if f.endswith(".refused")]
    json.loads(trace.stop_block("Plain.", {"session_id": "r4"}, ""))
    assert trace.refused_len({"session_id": "r4"}) is None


def test_an_unwritable_state_dir_records_nothing_and_never_raises(at_home, monkeypatch):
    def boom(*_a, **_k):
        raise OSError("read-only")
    monkeypatch.setattr(trace, "state_dir", boom)
    body = json.loads(trace.stop_block("Still refused.", {"session_id": "r5"}, "zzz"))
    assert body["reason"].endswith(trace.FOCUS_RESEND)
    assert trace.refused_len({"session_id": "r5"}) is None
    trace.clear_refused({"session_id": "r5"})


def test_stop_reason_is_the_same_reason_for_an_exit_2_gate(at_home):
    assert trace.stop_reason("Rewrite.", {"session_id": "r6"}, "abc") == \
        "Rewrite. " + HINT + " " + trace.FOCUS_RESEND
    assert trace.refused_len({"session_id": "r6"}) == 3


# A disk-full append (ENOSPC, 2026-12-16 00:04) wrote 200 of 398 bytes, the next one glued its
# record onto the fragment, and every later read of that session ledger crashed the hook.
def _torn(path, whole):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(whole) + "\n" + '{"at": "x", "text": "cut he')


def test_append_jsonl_never_glues_onto_a_torn_line(tmp_path):
    path = str(tmp_path / "state" / "l.jsonl")
    trace.append_jsonl(path, [{"n": 1}])
    _torn(path, {"n": 1})
    trace.append_jsonl(path, [{"n": 2}])
    with open(path, encoding="utf-8") as fh:
        assert json.loads(fh.read().splitlines()[-1]) == {"n": 2}


def test_read_jsonl_skips_a_torn_line_and_says_so(tmp_path, capsys):
    path = str(tmp_path / "l.jsonl")
    _torn(path, {"n": 1})
    trace.append_jsonl(path, [{"n": 3}])
    assert trace.read_jsonl(path) == [{"n": 1}, {"n": 3}]
    assert "torn" in capsys.readouterr().err


def test_read_jsonl_salvages_the_record_already_glued_to_a_fragment(tmp_path):
    path = str(tmp_path / "l.jsonl")
    _torn(path, {"n": 1})
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"at": "y", "nested": {"k": 1}}) + "\n")
    assert trace.read_jsonl(path) == [{"n": 1}, {"at": "y", "nested": {"k": 1}}]


def test_read_jsonl_of_a_missing_file_is_empty(tmp_path):
    assert trace.read_jsonl(str(tmp_path / "none.jsonl")) == []


# ---- three refused passes per answer, whatever gates refused them ------------------------------
# Every Stop gate runs in parallel on the same final text; each counted only its own blocks, so
# gates taking turns refused one answer ten times. The fourth text of a chain is shown.
def turn(text, active, session="a1"):
    return {"session_id": session, "stop_hook_active": active, "last_assistant_message": text}


def answer_caps(home):
    return [r for r in rows(os.path.join(str(home), "hook-health.jsonl"))
            if r["outcome"] == "answer_cap"]


def test_the_fourth_refused_text_of_a_chain_is_shown(at_home):
    gates = ["gate_a.py", "gate_b.py", "gate_c.py"]
    for i, hook in enumerate(gates):
        assert trace.chain_should_block(hook, turn("draft %d" % i, i > 0), "d") is True
    assert len(trace.answer_passes(turn("draft 3", True))) == 3
    assert trace.chain_should_block("gate_d.py", turn("draft 3", True), "open point") is False
    assert trace.released_by() == "answer"
    caps = answer_caps(at_home)
    assert len(caps) == 1 and caps[0]["passes"] == 3 and caps[0]["detail"] == "open point"
    msg = json.loads(trace.cap_message("gate_d.py", "open point"))["systemMessage"]
    assert msg.startswith("gate_d.py: this answer was refused 3 times, it is shown")
    assert "outcome answer_cap" in msg and msg.endswith(": open point")


def test_two_gates_of_one_pass_count_one(at_home):
    for i in range(3):
        for hook in ("gate_a.py", "gate_b.py"):
            assert trace.chain_should_block(hook, turn("pass %d" % i, i > 0), "d") is True
    assert len(trace.answer_passes(turn("pass 2", True))) == 3
    assert trace.chain_should_block("gate_a.py", turn("pass 3", True), "d") is False
    assert trace.released_by() == "answer"


PARALLEL = '''import json, os, sys, time
sys.path.insert(0, {gates!r})
from gatekit import trace
trace.configure(["x", "--home", sys.argv[2]])
payload = json.loads(sys.stdin.read())
while not os.path.exists(sys.argv[3]):
    time.sleep(0.001)
print(trace.chain_should_block(sys.argv[1], payload, "d"))
'''


def test_parallel_gates_count_one_pass(at_home):
    assert trace.chain_should_block("gate_a.py", turn("first", False), "d") is True
    script = at_home / "parallel.py"
    script.write_text(PARALLEL.format(gates=os.path.join(REPO, "gates")), encoding="utf-8")
    go = at_home / "go"
    procs = [subprocess.Popen([sys.executable, str(script), hook, str(at_home), str(go)],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                              env=clean_env())
             for hook in ("gate_a.py", "gate_b.py")]
    for p in procs:
        p.stdin.write(json.dumps(turn("second", True)))
        p.stdin.close()
    time.sleep(0.5)
    go.write_text("go", encoding="utf-8")
    outs = [p.stdout.read().strip() for p in procs]
    assert [p.wait(timeout=60) for p in procs] == [0, 0]
    assert outs == ["True", "True"]
    passes = trace.answer_passes(turn("second", True))
    assert passes == [trace.pass_key(turn("first", False)), trace.pass_key(turn("second", True))]


def test_a_new_turn_restarts_the_answer_count(at_home):
    for i in range(3):
        trace.chain_should_block("gate_a.py", turn("old %d" % i, i > 0), "d")
    assert len(trace.answer_passes(turn("x", True))) == 3
    assert trace.chain_should_block("gate_b.py", turn("new turn", False), "d") is True
    assert trace.answer_passes(turn("new turn", False)) == [trace.pass_key(turn("new turn", 0))]
    for i in range(2):
        assert trace.chain_should_block("gate_b.py", turn("next %d" % i, True), "d") is True
    assert not answer_caps(at_home)


def test_an_identical_text_resent_ends_on_the_gate_cap(at_home):
    for i in range(3):
        assert trace.chain_should_block("gate_a.py", turn("same", i > 0), "d") is True
    assert len(trace.answer_passes(turn("same", True))) == 1
    assert trace.chain_should_block("gate_a.py", turn("same", True), "d") is False
    assert trace.released_by() == "gate"
    assert not answer_caps(at_home)
    assert "3 blocks in a row" in json.loads(trace.cap_message("gate_a.py", "d"))["systemMessage"]


def test_the_third_refusal_says_it_is_the_last(at_home):
    reasons = []
    for i in range(3):
        p = turn("text %d" % i, i > 0)
        assert trace.chain_should_block("gate_a.py", p, "d") is True
        reasons.append(trace.stop_reason("Fix it.", p, p["last_assistant_message"]))
    assert all(r.endswith(trace.FOCUS_RESEND) for r in reasons)
    assert trace.LAST_REFUSAL not in reasons[0] and trace.LAST_REFUSAL not in reasons[1]
    assert reasons[2] == "Fix it. " + HINT + " " + trace.LAST_REFUSAL + " " + trace.FOCUS_RESEND
    again = trace.stop_reason(reasons[2], turn("text 2", True), "text 2")
    assert again == reasons[2]


def test_a_first_pass_without_text_resets_the_answer_count(at_home):
    for i, text in enumerate(["A", "B", "C"]):
        assert trace.chain_should_block("gate_a.py", turn(text, i > 0), "d") is True
    assert trace.chain_should_block("gate_b.py", turn("D", True), "d") is False
    assert trace.released_by() == "answer"
    # next turn: a first pass ending on tool calls, no final text, still refused
    assert trace.chain_should_block("gate_a.py", turn("", False), "d") is True
    assert trace.answer_passes(turn("", False)) == []
    assert trace.chain_should_block("gate_a.py", turn("new answer", True), "d") is True


def test_a_failed_reset_leaves_no_stale_count(at_home, monkeypatch):
    for i, text in enumerate(["A", "B", "C"]):
        assert trace.chain_should_block("gate_a.py", turn(text, i > 0), "d") is True

    def boom(*_a, **_k):
        raise OSError("disk full")
    with monkeypatch.context() as m:
        m.setattr(trace.os, "replace", boom)
        assert trace.chain_should_block("gate_a.py", turn("fresh", False), "d") is True
    assert trace.answer_passes(turn("fresh", False)) == []
    errors = [r for r in rows(os.path.join(str(at_home), "hook-health.jsonl"))
              if r["outcome"] == "answer_error"]
    assert len(errors) == 1 and "disk full" in errors[0]["detail"]
    assert trace.chain_should_block("gate_a.py", turn("next", True), "d") is True
    assert not answer_caps(at_home)


def test_a_text_resent_later_in_the_chain_counts_again(at_home):
    reasons = []
    for i, text in enumerate(["A", "B", "A"]):
        p = turn(text, i > 0)
        assert trace.chain_should_block("gate_%d.py" % i, p, "d") is True
        reasons.append(trace.stop_reason("Fix it.", p, text))
    assert trace.LAST_REFUSAL not in reasons[1]
    assert trace.LAST_REFUSAL in reasons[2]
    assert trace.chain_should_block("gate_9.py", turn("C", True), "d") is False
    assert trace.released_by() == "answer"
    caps = answer_caps(at_home)
    assert len(caps) == 1 and caps[0]["key"] == trace.pass_key(turn("C", True))


def test_both_gates_of_the_third_pass_say_it_is_the_last(at_home):
    for i in range(3):
        p = turn("pass %d" % i, i > 0)
        got = []
        for hook in ("gate_b.py", "gate_a.py"):
            assert trace.chain_should_block(hook, p, "d") is True
            got.append(trace.stop_reason("Fix it.", p, p["last_assistant_message"]))
        last = [trace.LAST_REFUSAL in r for r in got]
        assert last == ([True, True] if i == 2 else [False, False])


# ---- preflight: every gate reads a draft at once, with no bookkeeping --------------------------


def test_a_real_refusal_names_the_preflight_command(at_home):
    assert HINT.startswith(trace.PREFLIGHT_HINT.split("{path}")[0])
    assert os.path.isfile(os.path.join(SRC, "preflight.py"))
    assert os.path.isfile(HINT.split("`python3 ")[1].split(" --file")[0])
    reasons = []
    for i in range(3):
        p = turn("text %d" % i, i > 0, session="h1")
        assert trace.chain_should_block("gate_a.py", p, "d") is True
        reasons.append(trace.stop_reason("Fix it.", p, p["last_assistant_message"]))
    assert reasons[0] == "Fix it. " + HINT + " " + trace.FOCUS_RESEND
    assert reasons[2] == ("Fix it. " + HINT + " " + trace.LAST_REFUSAL + " "
                          + trace.FOCUS_RESEND)
    again = trace.stop_reason(reasons[2], turn("text 2", True, session="h1"), "text 2")
    assert again == reasons[2] and again.count(HINT) == 1
    # a reason that already carries the last-refusal sentence gets the hint before it
    assert trace.stop_reason("Fix it. " + trace.LAST_REFUSAL, {"session_id": "h2"}) == \
        "Fix it. " + HINT + " " + trace.LAST_REFUSAL + " " + trace.FOCUS_RESEND
    assert json.loads(trace.stop_block("Plain.", None))["reason"] == \
        "Plain. " + HINT + " " + trace.FOCUS_RESEND


def test_preflight_counts_nothing(at_home, capsys):
    for i in range(3):  # a real chain already at the answer cap
        trace.chain_should_block("gate_a.py", turn("real %d" % i, i > 0, session="p1"), "d")
    before = sorted(os.path.join(d, f) for d, _, fs in os.walk(str(at_home)) for f in fs)
    sizes = {f: os.path.getsize(f) for f in before}
    draft = dict(turn("a draft", True, session="p1"), preflight=True)
    assert trace.is_preflight(draft) is True
    assert trace.is_preflight(dict(draft, preflight="true")) is False
    assert trace.is_preflight(dict(draft, preflight=1)) is False
    assert trace.is_preflight(turn("a draft", True)) is False
    for _ in range(5):
        assert trace.chain_should_block("gate_b.py", draft, "d") is True
    trace.chain_clear("gate_a.py", draft)
    assert trace.witness("door", "Stop", "cls", draft) is False
    assert trace.record_refused(draft, "x" * 50) is False
    trace.clear_refused(draft)
    reason = trace.stop_reason("Fix it.", draft, "a draft")
    assert reason == "Fix it. " + trace.FOCUS_RESEND
    trace.remember(draft)
    assert trace.is_preflight() is True
    trace.trace("gate_b.py", "Stop", "judge_error", None, detail="no key")
    err = capsys.readouterr().err
    row = json.loads(err.split("preflight-trace: ", 1)[1].splitlines()[0])
    assert row["outcome"] == "judge_error" and row["detail"] == "no key"
    assert trace.autofix("gate_b.py", ok=False, detail="x") != "spawned"
    trace.recovered("gate_b.py")
    assert trace.crashed("gate_b.py", "Stop", "crash", "boom") == 3
    said = json.loads(capsys.readouterr().out)["systemMessage"]
    assert "boom" in said and "not recorded (a draft read)" in said and "Recorded in" not in said
    after = sorted(os.path.join(d, f) for d, _, fs in os.walk(str(at_home)) for f in fs)
    assert after == before and {f: os.path.getsize(f) for f in after} == sizes
    assert trace.refused_len(draft) is None
    assert len(trace.answer_passes(draft)) == 3


# ---- a new stop chain starts on its first pass, refused or let through -------------------------
# The answer file was reset only by a gate that REFUSED a first pass: a first pass every gatekit
# gate let through (another hook refused it) carried the earlier turn's keys into the new chain.
def test_a_first_pass_let_through_starts_a_new_chain(at_home):
    for i in range(2):
        assert trace.chain_should_block("gate_a.py", turn("old %d" % i, i > 0), "d") is True
    trace.chain_clear("gate_a.py", turn("old ok", True))
    trace.chain_clear("gate_a.py", turn("new 1", False))  # refused by a hook outside gatekit
    p = turn("new 2", True)
    assert trace.chain_should_block("gate_a.py", p, "d") is True
    assert trace.answer_passes(p) == [trace.pass_key(p)]
    assert trace.LAST_REFUSAL not in trace.stop_reason("Fix it.", p, "new 2")


def test_a_turn_the_cap_ended_does_not_release_the_next_turn(at_home):
    for i in range(3):
        assert trace.chain_should_block("gate_a.py", turn("old %d" % i, i > 0), "d") is True
    assert trace.chain_should_block("gate_b.py", turn("old 3", True), "d") is False
    trace.chain_clear("gate_a.py", turn("new 1", False))  # seen passing, refused elsewhere
    assert trace.chain_should_block("gate_a.py", turn("new 2", True), "d") is True
    assert not [r for r in answer_caps(at_home) if r["key"] == trace.pass_key(turn("new 2", 1))]


def test_a_slow_first_pass_gate_keeps_the_later_keys(at_home):
    first = turn("one", False)
    assert trace.chain_should_block("gate_a.py", first, "d") is True
    assert trace.chain_should_block("gate_b.py", turn("two", True), "d") is True
    # two gates of the first pass finish only now, one refusing and one passing
    assert trace.chain_should_block("gate_c.py", first, "d") is True
    trace.chain_clear("gate_d.py", first)
    assert len(trace.answer_passes(turn("two", True))) == 2
    assert trace.chain_should_block("gate_b.py", turn("three", True), "d") is True
    assert trace.chain_should_block("gate_b.py", turn("four", True), "d") is False
    assert trace.released_by() == "answer"


def test_an_answer_file_older_than_the_bound_is_not_counted(at_home):
    for i in range(3):
        assert trace.chain_should_block("gate_a.py", turn("t %d" % i, i > 0), "d") is True
    path = trace.answer_path(turn("x", True))
    old = time.time() - trace.ANSWER_TTL_S - 10
    os.utime(path, (old, old))
    assert trace.answer_passes(turn("x", True)) == []
    assert trace.chain_should_block("gate_b.py", turn("t 3", True), "d") is True
    assert trace.answer_passes(turn("t 3", True)) == [trace.pass_key(turn("t 3", True))]


def test_two_gates_of_the_first_pass_leave_the_same_file_in_either_order(at_home):
    files = []
    for session, order in (("o1", ("refuse", "pass")), ("o2", ("pass", "refuse"))):
        p = turn("first", False, session=session)
        for what in order:
            if what == "refuse":
                assert trace.chain_should_block("gate_a.py", p, "d") is True
            else:
                trace.chain_clear("gate_b.py", p)
        with open(trace.answer_path(p), encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        files.append([" ".join(line.split(" ")[:2]) for line in lines])  # the time left out
    key = trace.pass_key(turn("first", False))
    assert files[0] == files[1] == [trace.ANSWER_HEAD + " " + key, key]


def test_a_file_of_keys_only_is_an_old_chain_never_a_crash(at_home):
    p = turn("next", True)
    with open(trace.answer_path(p), "w", encoding="utf-8") as fh:
        fh.write("aaaaaaaaaaaaaaaa\nbbbbbbbbbbbbbbbb\ncccccccccccccccc\n")
    assert trace.answer_passes(p) == []
    assert trace.chain_should_block("gate_a.py", p, "d") is True
    assert trace.answer_passes(p) == [trace.pass_key(p)]
    assert not [r for r in rows(os.path.join(str(at_home), "hook-health.jsonl"))
                if r["outcome"] in ("answer_cap", "answer_error")]


# ---- the chain's head names its turn: the same first text in a new turn is a new chain ---------
def typed(path, uuid, text="go on"):
    """Append a row the person typed, then a tool result and a stop hook feedback row (both of
    type user, neither typed)."""
    rows_ = [{"type": "user", "uuid": uuid, "message": {"content": text}},
             {"type": "user", "uuid": uuid + "-tr", "message": {"content": [
                 {"type": "tool_result", "tool_use_id": "t", "content": "ok"}]}},
             {"type": "user", "uuid": uuid + "-meta", "isMeta": True,
              "message": {"content": "Stop hook feedback: no"}}]
    with open(str(path), "a", encoding="utf-8") as fh:
        fh.write("".join(json.dumps(r) + "\n" for r in rows_))


def in_turn(text, active, transcript):
    return dict(turn(text, active), transcript_path=str(transcript))


def test_the_same_first_text_in_a_new_turn_starts_a_new_chain(at_home):
    t = at_home / "t.jsonl"
    typed(t, "u1")
    for i, text in enumerate(["Done.", "B", "C"]):
        assert trace.chain_should_block("gate_a.py", in_turn(text, i > 0, t), "d") is True
    assert trace.chain_should_block("gate_b.py", in_turn("D", True, t), "d") is False
    typed(t, "u2")  # the next turn, within the 120 s of the first pass
    reasons = []
    for i, text in enumerate(["Done.", "B2", "C2"]):
        p = in_turn(text, i > 0, t)
        assert trace.chain_should_block("gate_c.py", p, "d") is True, text
        reasons.append(trace.stop_reason("Fix it.", p, text))
    assert trace.LAST_REFUSAL not in reasons[0] and trace.LAST_REFUSAL not in reasons[1]
    assert trace.LAST_REFUSAL in reasons[2]


def test_a_slow_first_pass_gate_of_the_same_turn_keeps_the_later_keys(at_home):
    t = at_home / "t.jsonl"
    typed(t, "u1")
    first = in_turn("one", False, t)
    assert trace.chain_should_block("gate_a.py", first, "d") is True
    second = in_turn("two", True, t)
    assert trace.chain_should_block("gate_b.py", second, "d") is True
    with open(str(t), "a", encoding="utf-8") as fh:  # pass 2's own tool rows
        fh.write(json.dumps({"type": "user", "uuid": "x", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "t2", "content": "ok"}]}}) + "\n")
    assert trace.chain_should_block("gate_c.py", first, "d") is True
    trace.chain_clear("gate_d.py", first)
    assert len(trace.answer_passes(second)) == 2


def test_an_unreadable_transcript_keeps_the_key_only_rule(at_home):
    gone = at_home / "missing.jsonl"
    first = in_turn("one", False, gone)
    assert trace.chain_should_block("gate_a.py", first, "d") is True
    assert trace.chain_should_block("gate_b.py", in_turn("two", True, gone), "d") is True
    trace.chain_clear("gate_d.py", first)
    assert len(trace.answer_passes(in_turn("two", True, gone))) == 2
    assert trace.transcript.last_typed_row_id(str(gone)) == ""


def test_two_gates_of_the_first_pass_of_a_turn_leave_the_same_file(at_home):
    t = at_home / "t.jsonl"
    typed(t, "u1")
    files = []
    for session, order in (("q1", ("refuse", "pass")), ("q2", ("pass", "refuse"))):
        p = dict(in_turn("first", False, t), session_id=session)
        for what in order:
            if what == "refuse":
                assert trace.chain_should_block("gate_a.py", p, "d") is True
            else:
                trace.chain_clear("gate_b.py", p)
        with open(trace.answer_path(p), encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        head = lines[0].split(" ")
        files.append([head[0], head[1], head[3]] + lines[1:])  # the time left out
    key = trace.pass_key(in_turn("first", False, t))
    assert files[0] == files[1]
    assert files[0][:2] == [trace.ANSWER_HEAD, key] and files[0][3:] == [key]
    assert files[0][2] == trace.transcript.last_typed_row_id(str(t)) != ""


def _append_rows(path, *rows_):
    with open(str(path), "a", encoding="utf-8") as fh:
        fh.write("".join(json.dumps(r) + "\n" for r in rows_))


def test_a_turn_started_by_a_peer_message_starts_a_new_chain(at_home):
    t = at_home / "t.jsonl"
    typed(t, "u1")
    for i, text in enumerate(["Done.", "B", "C"]):
        assert trace.chain_should_block("gate_a.py", in_turn(text, i > 0, t), "d") is True
    assert trace.chain_should_block("gate_b.py", in_turn("D", True, t), "d") is False
    # the next turn starts on another session's message, a harness row with an origin
    _append_rows(t, {"type": "user", "uuid": "peer-1", "isMeta": True,
                     "origin": {"kind": "peer"}, "message": {"content": "from a peer"}})
    reasons = []
    for i, text in enumerate(["Done.", "B2", "C2"]):
        p = in_turn(text, i > 0, t)
        assert trace.chain_should_block("gate_c.py", p, "d") is True, text
        reasons.append(trace.stop_reason("Fix it.", p, text))
    assert trace.LAST_REFUSAL not in reasons[0] and trace.LAST_REFUSAL not in reasons[1]
    assert trace.LAST_REFUSAL in reasons[2]
    _append_rows(t, {"type": "user", "uuid": "notice-1", "isMeta": True,
                     "turnOrigin": "notice", "message": {"content": "a notice"}})
    assert trace.transcript.last_typed_row_id(str(t)) != ""


def test_a_stop_feedback_row_does_not_change_the_turn(at_home):
    t = at_home / "t.jsonl"
    typed(t, "u1")
    before = trace.transcript.last_typed_row_id(str(t))
    _append_rows(t, {"type": "user", "uuid": "fb-1", "isMeta": True,
                     "hookFeedback": {"event": "Stop"},
                     "message": {"content": "Stop hook feedback: no"}},
                 {"type": "user", "uuid": "fb-2", "isMeta": True, "origin": {"kind": "hook"},
                  "hookFeedback": {"event": "Stop"},
                  "message": {"content": "Stop hook feedback: again"}})
    assert trace.transcript.last_typed_row_id(str(t)) == before != ""
