"""The run of a standard bank (trimwrit/bank_run.py, bank.main) on what test_bank_standard.py does
not pin: the cache, partial runs, stamp(), the engine seam, the probes, a raising answer, the
schema 2 release and its reading, the usage sink. No test calls a real model or the network."""
import contextlib
import io
import json
import os
import subprocess
import sys
import textwrap
import threading

import pytest

from trimwrit import bank

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOTE = ('bank.note_usage({"model": model, "input_tokens": 10, "output_tokens": 5, '
        '"cache_read_tokens": 0, "cache_write_tokens": 0, "cost_usd": 0.001})')
PARITY = 'return "yes" if case["input"]["x"] % 2 else "no"'


def make_bank(tmp_path, *, model=None, effort=None, body=PARITY, extra="", n=40,
              name="run-bank"):
    """A standard bank of `n` parity cases; `body` is answer()'s body, `extra` top level code."""
    d = tmp_path / name
    d.mkdir()
    rows = [{"id": "c%02d" % i, "input": {"x": i}, "expected": "yes" if i % 2 else "no",
             "why": "parity of x"} for i in range(n)]
    (d / "CORPUS.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (d / "CODEBOOK.md").write_text("# run\n\n## 2. The bar\naccuracy >= 0.9\n\n## 3. Changes\n"
                                   "- 2026-11-01: laid out.\n")
    (d / "run.py").write_text(
        "import os, sys\nsys.path.insert(0, %r)\nfrom trimwrit import bank\n"
        "MODEL = %r\nEFFORT = %r\nBAR = {'accuracy': 0.9}\n"
        "LABEL_SOURCE = \"the door's own record\"\n"
        "def answer(case, model=MODEL, effort=EFFORT):\n%s\n"
        "def grade(case, got):\n    return got == case[\"expected\"]\n%s\n"
        "if __name__ == \"__main__\":\n    sys.exit(bank.main(__file__))\n"
        % (ROOT, model, effort, textwrap.indent(textwrap.dedent(body), "    "),
           textwrap.dedent(extra)))
    return d


def counting(log):
    """An answer body appending one line per call to `log` (outside the bank), then parity."""
    return "with open(%r, 'a') as fh:\n    fh.write(case['id'] + '\\n')\n%s" % (str(log), PARITY)


def calls(log):
    return len(log.read_text().splitlines()) if log.exists() else 0


def run(d, *argv, engine_impls=None):
    """(code, stdout, stderr, refusals) of bank.main on `d`."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = bank.main(str(d / "run.py"), argv=list(argv), engine_impls=engine_impls)
    refusals = []
    for line in err.getvalue().splitlines():
        try:
            doc = json.loads(line)
        except ValueError:
            continue
        if isinstance(doc, dict) and "refused" in doc:
            refusals.append(doc)
    return code, out.getvalue(), err.getvalue(), refusals


def release(d):
    return json.loads((d / "RELEASE.json").read_text())


def run_rows(d, run_name, ext=".jsonl"):
    with open(str(d / "RUNS" / (run_name + ext))) as fh:
        return [json.loads(line) for line in fh if line.strip()]


# ------------------------------------------------------------------ the cache

def test_the_cache_answers_the_main_phase_and_never_the_repeats(tmp_path):
    log = tmp_path / "calls.log"
    d = make_bank(tmp_path, body=counting(log),
                  extra="def cache_key(case):\n    return [case['id'], case['input']]\n")
    code, _, _, refusals = run(d)
    assert code == 0 and refusals == []
    assert calls(log) == 40 + 8
    cache = d / "RUNS" / bank.CACHE_FILE
    assert len(cache.read_text().splitlines()) == 40 + 8, "the repeats are kept for a resume"
    with open(str(cache), "a") as fh:
        fh.write('{"key": ["torn"\n')
    log.unlink()
    code, _, err, _ = run(d)
    assert code == 0
    assert calls(log) == 8, "the main phase reads the cache, the repeats call afresh"
    assert "1 torn lines skipped" in err
    doc = release(d)
    assert doc["usage"]["cached"] == 40 and doc["usage"]["phases"]["main"]["cached"] == 40
    rows = run_rows(d, doc["run"])
    assert all(r["cached"] is True for r in rows)
    assert bank.latest_run(str(d)).endswith(doc["run"] + ".jsonl")


def test_no_cache_key_means_no_cache(tmp_path):
    log = tmp_path / "calls.log"
    d = make_bank(tmp_path, body=counting(log))
    run(d)
    run(d)
    assert calls(log) == 2 * (40 + 8)
    assert not (d / "RUNS" / bank.CACHE_FILE).exists()


# ------------------------------------------------------------------ partial runs, stamp

@pytest.mark.parametrize("argv", [("--ids", "c01,c02"), ("--split", "dev")])
def test_a_partial_run_grades_but_writes_no_release(tmp_path, argv):
    d = make_bank(tmp_path)
    code, out, _, refusals = run(d, *argv)
    assert code == 0 and refusals == []
    summary = json.loads(out.strip().splitlines()[-1])
    assert summary["partial"] is True and summary["passed"] is True
    assert summary["n"] == (2 if argv[0] == "--ids" else 30)
    assert not (d / "RELEASE.json").exists()


def test_a_stamp_key_reaches_the_release_and_a_colliding_one_raises(tmp_path):
    d = make_bank(tmp_path, extra="def stamp():\n    return {'prompt_sha': 'abc123'}\n")
    assert run(d)[0] == 0
    assert release(d)["prompt_sha"] == "abc123"
    two = tmp_path / "two"
    two.mkdir()
    d2 = make_bank(two, extra="def stamp():\n    return {'n': 3}\n")
    with pytest.raises(bank.BankError, match="stamp"):
        run(d2)
    assert not (d2 / "RELEASE.json").exists()


# ------------------------------------------------------------------ the engine seam

def test_an_engine_given_in_engine_impls_runs_the_cases_and_names_the_release(tmp_path):
    seen = []

    def fake(cases, call, jobs):
        # every call on its own thread: the attribution of usage must still hold per case
        out = {}

        def one(case):
            try:
                out[case["id"]] = (case, call(case), None)
            except Exception as exc:  # noqa: BLE001
                out[case["id"]] = (case, None, str(exc))
        threads = [threading.Thread(target=one, args=(c,)) for c in cases]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        seen.append(len(cases))
        return [out[c["id"]] for c in cases]

    d = make_bank(tmp_path, model="claude-sonnet-5-5", effort="medium",
                  body=NOTE + "\n" + PARITY)
    code, _, _, refusals = run(d, "--engine", "fake", engine_impls={"fake": fake})
    assert code == 0 and refusals == []
    assert seen == [1, 39, 8], "the canary, the main phase and the repeat went through it"
    doc = release(d)
    assert doc["engine"] == "fake"
    assert all(r["usage"]["calls"] == 1 for r in run_rows(d, doc["run"]))
    assert doc["usage"]["phases"]["main"]["calls"] == 40


def test_an_unknown_engine_exits_2(tmp_path):
    d = make_bank(tmp_path)
    code, _, err, _ = run(d, "--engine", "nope")
    assert code == 2 and "nope" in err
    assert not (d / "RELEASE.json").exists()


def test_the_inspect_engine_without_inspect_ai_names_the_install(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "inspect_ai", None)  # what a default install sees
    d = make_bank(tmp_path)
    code, _, err, _ = run(d, "--engine", "inspect")
    assert code == 2
    assert err.strip().splitlines() == [
        "the inspect engine needs inspect-ai in a separate venv: python3 -m venv v && "
        "v/bin/pip install inspect-ai, then v/bin/python {}/run.py --engine inspect".format(d)]
    assert not (d / "RELEASE.json").exists()
    assert not (d / "RUNS").exists()


def test_nothing_in_trimwrit_imports_inspect_ai_at_load():
    code = ("import sys; import trimwrit.bank, trimwrit.bank_run, trimwrit.cli; "
            "bad = sorted(m for m in sys.modules if m.split('.')[0] == 'inspect_ai' "
            "or m == 'trimwrit.bank_inspect'); print(bad)")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True,
                         text=True, check=True).stdout
    assert out.strip() == "[]"


def test_run_local_keeps_the_order_and_catches_an_error():
    def call(case):
        if case["id"] == "b":
            raise RuntimeError("boom")
        return case["id"].upper()
    out = bank.run_local([{"id": "a"}, {"id": "b"}, {"id": "c"}], call, 3)
    assert [(c["id"], got, err) for c, got, err in out] == [
        ("a", "A", None), ("b", None, "RuntimeError: boom"), ("c", "C", None)]


# ------------------------------------------------------------------ the probes

def test_an_opus_bank_probes_sonnet_and_a_cheaper_effort_counted_in_the_probe_phase(tmp_path):
    d = make_bank(tmp_path, model="claude-opus-5-5", effort="high", body=NOTE + "\n" + PARITY)
    code, _, err, refusals = run(d)
    assert code == 0 and refusals == []
    doc = release(d)
    assert doc["downshift"]["model"] == "claude-sonnet-5-5" and doc["downshift"]["n"] == 20
    assert doc["downshift"]["effort"]["effort"] == "medium"
    phases = doc["usage"]["phases"]
    assert phases["main"]["calls"] == 40 and phases["repeats"]["calls"] == 8
    assert phases["probe"]["calls"] == 20 + 20
    assert doc["usage"]["calls"] == 40 + 8 + 40
    assert doc["usage"]["models"] == ["claude-opus-5-5", "claude-sonnet-5-5"]
    assert len(run_rows(d, doc["run"], bank.PROBE_EXT)) == 20
    assert len(run_rows(d, doc["run"], bank.PROBE_EFFORT_EXT)) == 20
    assert "probe claude-sonnet-5-5 on 20 cases" in err
    code, _, _, _ = run(d, "--no-probe")
    assert code == 0 and "downshift" not in release(d)
    assert release(d)["usage"]["phases"]["probe"]["calls"] == 0


def test_a_model_bank_whose_answer_calls_another_model_is_refused(tmp_path):
    d = make_bank(tmp_path, model="claude-sonnet-5-5", effort="medium",
                  body=NOTE.replace('"model": model', '"model": "claude-haiku-4-5"') + "\n"
                  + PARITY)
    code, _, _, refusals = run(d)
    assert code == 65
    assert [r["rule"] for r in refusals] == ["model-not-pinned"]
    assert not (d / "RELEASE.json").exists()


# ------------------------------------------------------------------ rows, release, reading

def test_an_answer_that_raises_is_a_wrong_row_not_an_abort(tmp_path):
    d = make_bank(tmp_path, body='if case["id"] == "c03":\n    raise ValueError("no answer")\n'
                  + PARITY)
    code, _, _, refusals = run(d)
    assert code == 0 and refusals == []
    doc = release(d)
    assert doc["n"] == 40 and doc["right"] == 39 and doc["accuracy"] == 0.975
    bad = [r for r in run_rows(d, doc["run"]) if r["id"] == "c03"][0]
    assert bad["right"] is False and bad["got"] is None
    assert "ValueError: no answer" in bad["error"]


def test_a_pin_answered_by_its_carried_minor_is_reached_and_no_other_model_is(tmp_path, monkeypatch):
    """second-read-evals, 2026-12-22: the launch door carried claude-opus-5-5 to claude-opus-5-6,
    and every bank with a fresh case was refused model-not-pinned on its first run."""
    body = NOTE.replace('"model": model', '"model": "claude-sonnet-5-6"') + "\n" + PARITY
    d = make_bank(tmp_path, model="claude-sonnet-5-5", effort="medium", body=body)
    code, _, _, refusals = run(d, "--no-probe")
    assert code == 65 and [r["rule"] for r in refusals] == ["model-not-pinned"]
    monkeypatch.setitem(bank.CARRIED, "claude-sonnet-5-5", "claude-sonnet-5-6")
    assert run(d, "--no-probe")[0] == 0
    monkeypatch.setitem(bank.CARRIED, "claude-sonnet-5-5", "claude-sonnet-5-7")
    code, _, _, refusals = run(d, "--no-probe")
    assert code == 65 and [r["rule"] for r in refusals] == ["model-not-pinned"]


def test_a_run_whose_credential_was_spent_is_refused_and_keeps_the_release(tmp_path):
    """reply-classify-evals, 2026-12-19: 140 of 264 cases errored in a quota window and the run
    wrote passed false over a passing release, unreleasing the producer. Such a run is not a
    reading: refused, RELEASE.json untouched, the answers read kept for the rerun."""
    d = make_bank(tmp_path, model="claude-sonnet-5-5", effort="medium", body=NOTE + "\n" + PARITY,
                  extra="def cache_key(case):\n    return [case['id'], case['input']]\n")
    assert run(d, "--no-probe")[0] == 0
    before = (d / "RELEASE.json").read_text()
    (d / "RUNS" / "cache.jsonl").unlink()
    (d / "run.py").write_text((d / "run.py").read_text().replace(
        NOTE, 'if case["id"] in ("c03", "c07"):\n'
        '        raise RuntimeError("no read after 3 calls: no claude credential can answer: '
        'the headless token is in its quota window")\n    ' + NOTE))
    code, _, _, refusals = run(d, "--no-probe")
    assert code == 65 and [r["rule"] for r in refusals] == ["no-model-answer"]
    assert (d / "RELEASE.json").read_text() == before
    cached = (d / "RUNS" / "cache.jsonl").read_text().splitlines()
    assert len(cached) == 38


def test_a_schema_2_release_is_voided_by_changed_inputs_and_restored_by_a_rerun(tmp_path):
    d = make_bank(tmp_path)
    assert run(d)[0] == 0
    assert bank.released(str(d)) is True
    edited = (d / "CORPUS.jsonl").read_text().replace('"why": "parity of x"}',
                                                     '"why": "x is odd or even"}', 1)
    (d / "CORPUS.jsonl").write_text(edited)
    assert bank.released(str(d)) is False
    code, _, _, refusals = run(d)
    assert code == 0 and refusals == []
    assert bank.released(str(d)) is True
    assert release(d)["inputs_sha"] == bank.inputs_sha(str(d))


def test_a_schema_1_release_is_read_as_before(tmp_path):
    d = tmp_path / "old-bank"
    d.mkdir()
    (d / "CORPUS.jsonl").write_text('{"id": "c1", "expected": "PASS"}\n')
    doc = bank.write_release(str(d), passed=True, n=1, bar={"accuracy": 0.9}, model="opus")
    assert doc["schema"] == 1 and bank.SCHEMA == 1
    assert bank.envelope_problems(doc) == []
    assert bank.released(str(d)) is True
    with open(str(d / "CORPUS.jsonl"), "a") as fh:
        fh.write('{"id": "c2", "expected": "FAIL"}\n')
    assert bank.released(str(d)) is True, "a schema 1 release carries no inputs_sha to recheck"


def test_a_schema_1_release_with_the_same_bar_dates_the_bar_from_it(tmp_path):
    d = make_bank(tmp_path)
    bank.write_release(str(d), passed=True, n=40, bar={"accuracy": 0.9}, model=None,
                       at="2026-10-02T08:00:00+00:00")
    assert run(d)[0] == 0
    assert release(d)["bar_since"] == "2026-10-02"
    two = tmp_path / "two"
    two.mkdir()
    d2 = make_bank(two)
    bank.write_release(str(d2), passed=True, n=40, bar={"accuracy": 0.8}, model=None,
                       at="2026-10-02T08:00:00+00:00")
    code, _, _, refusals = run(d2)
    assert code == 65 and [r["rule"] for r in refusals] == ["bar-moved"]
    three = tmp_path / "three"
    three.mkdir()
    d3 = make_bank(three)
    bank.write_release(str(d3), passed=True, n=40, bar="most cases right", model=None,
                       at="2026-10-02T08:00:00+00:00")
    assert run(d3)[0] == 0, "a schema 1 bar written as a sentence locks nothing"


@pytest.mark.parametrize("key", ["usage", "repeats", "inputs_sha", "effort"])
def test_a_schema_2_release_missing_a_key_breaks_the_envelope(tmp_path, key):
    d = make_bank(tmp_path)
    assert run(d)[0] == 0
    doc = release(d)
    assert bank.envelope_problems(doc) == []
    del doc[key]
    assert "no `{}`".format(key) in bank.envelope_problems(doc)


def test_a_schema_2_release_is_typed(tmp_path):
    d = make_bank(tmp_path)
    assert run(d)[0] == 0
    doc = release(d)
    for key, value, word in (("model", "opus", "full model id"),
                             ("effort", "high", "effort"),
                             ("inputs_sha", "xyz", "inputs_sha"),
                             ("repeats", {"k": 0, "sample": 8, "flips": 0, "ids": [],
                                          "rates": []}, "repeats.k")):
        bad = dict(doc, **{key: value})
        assert any(word in p for p in bank.envelope_problems(bad)), key
    bad = dict(doc, usage=dict(doc["usage"], calls="many"))
    assert any("usage.calls" in p for p in bank.envelope_problems(bad))


def test_a_gate_false_fails_the_release_and_is_written(tmp_path):
    d = make_bank(tmp_path, extra=(
        "def score(rows):\n"
        "    right = sum(1 for r in rows if r['right'])\n"
        "    return {'accuracy': round(right / len(rows), 4), 'right': right,\n"
        "            'gates': {'x': False}}\n"))
    code, out, _, refusals = run(d)
    assert code == 1 and refusals == []
    doc = release(d)
    assert doc["passed"] is False and doc["gates"] == {"x": False}
    assert doc["accuracy"] == 1.0
    assert json.loads(out.strip().splitlines()[-1]) == {"passed": False, "n": 40,
                                                        "accuracy": 1.0}
    assert bank.envelope_problems(doc) == []


def test_two_metrics_without_score_are_refused_before_any_call(tmp_path):
    log = tmp_path / "calls.log"
    d = make_bank(tmp_path, body=counting(log))
    text = (d / "run.py").read_text().replace("BAR = {'accuracy': 0.9}",
                                             "BAR = {'accuracy': 0.9, 'recall': 0.8}")
    (d / "run.py").write_text(text)
    (d / "CODEBOOK.md").write_text((d / "CODEBOOK.md").read_text()
                                   .replace("accuracy >= 0.9\n",
                                            "accuracy >= 0.9\nrecall >= 0.8\n"))
    code, _, _, refusals = run(d)
    assert code == 65 and [r["rule"] for r in refusals] == ["bar-moved"]
    assert "define score(rows)" in refusals[0]["what"]
    assert calls(log) == 0


def test_the_json_flag_prints_the_release_and_the_splits_are_scored(tmp_path):
    d = make_bank(tmp_path)
    code, out, _, _ = run(d, "--json")
    assert code == 0
    printed = json.loads(out.strip().splitlines()[-1])
    assert printed == release(d)
    assert printed["splits"]["holdout"]["n"] == 10 and printed["splits"]["dev"]["n"] == 30
    assert printed["schema"] == bank.SCHEMA_STANDARD and printed["standard"] == bank.STANDARD
    assert isinstance(printed["wall_s"], float)


def test_self_check_prints_ok_and_calls_nothing(tmp_path):
    log = tmp_path / "calls.log"
    d = make_bank(tmp_path, body=counting(log))
    for flag in ("--self-check", "--offline"):
        code, out, _, _ = run(d, flag)
        assert code == 0 and json.loads(out) == {"self_check": "ok"}
    assert calls(log) == 0
    assert not (d / "RELEASE.json").exists() and not (d / "RUNS").exists()


# ------------------------------------------------------------------ the usage sink

def test_note_usage_reads_the_claude_envelope_and_never_raises():
    bank.note_usage({"model": "x"})  # outside any scope: a no-op
    with bank.usage_scope() as acc:
        bank.note_usage({"total_cost_usd": 0.02, "modelUsage": {
            "claude-sonnet-5-5": {"inputTokens": 100, "outputTokens": 20,
                                  "cacheReadInputTokens": 7, "cacheCreationInputTokens": 3,
                                  "costUSD": 0.02}}})
        bank.note_usage("not an envelope")
        bank.note_usage({"model": "claude-sonnet-5-5", "input_tokens": "lots"})
    assert acc["calls"] == 3
    assert (acc["input_tokens"], acc["output_tokens"]) == (100, 20)
    assert (acc["cache_read_tokens"], acc["cache_write_tokens"]) == (7, 3)
    assert acc["cost_usd"] == pytest.approx(0.02)
    assert acc["models"] == {"claude-sonnet-5-5"}


# ------------------------------------------------------------------ review fixes (tasks 2 and 3)

ENVELOPE = ('bank.note_usage({"total_cost_usd": 0.002, "modelUsage": {'
            'model: {"inputTokens": 10, "outputTokens": 5, "costUSD": 0.0015}, '
            '"claude-haiku-4-5": {"inputTokens": 3, "outputTokens": 1, "costUSD": 0.0005}}})')
KEYED = "def cache_key(case):\n    return [case['id'], case['input']]\n"


def test_a_side_model_beside_model_is_allowed_and_counted(tmp_path):
    d = make_bank(tmp_path, model="claude-sonnet-5-5", effort="medium",
                  body=ENVELOPE + "\n" + PARITY)
    code, _, _, refusals = run(d)
    assert code == 0 and refusals == []
    usage = release(d)["usage"]
    assert usage["models"] == ["claude-haiku-4-5", "claude-sonnet-5-5"]
    assert usage["cost_usd"] == pytest.approx(48 * 0.002)


def test_a_model_id_that_only_shares_a_prefix_is_not_model(tmp_path):
    d = make_bank(tmp_path, model="claude-sonnet-5-5", effort="medium",
                  body=NOTE.replace('"model": model', '"model": "claude-sonnet-5-50"') + "\n"
                  + PARITY)
    code, _, _, refusals = run(d)
    assert code == 65 and [r["rule"] for r in refusals] == ["model-not-pinned"]
    assert "never called MODEL claude-sonnet-5-5" in refusals[0]["what"]
    two = tmp_path / "two"
    two.mkdir()
    d2 = make_bank(two, model="claude-sonnet-5-5", effort="medium",
                   body=NOTE.replace('"model": model', '"model": "claude-sonnet-5-5[1m]"') + "\n"
                   + PARITY)
    assert run(d2)[0] == 0


def test_nested_usage_scopes_both_count_and_exit_cleanly():
    with bank.usage_scope() as outer:
        with bank.usage_scope() as inner:
            pass
        bank.note_usage({"model": "m", "input_tokens": 1})
    assert inner["calls"] == 0 and outer["calls"] == 1
    with bank.usage_scope() as outer:
        with bank.usage_scope() as inner:
            bank.note_usage({"model": "m"})
        bank.note_usage({"model": "m"})
    assert (outer["calls"], inner["calls"]) == (2, 1)


def test_a_call_on_a_thread_the_producer_carries_the_context_to_counts_in_its_scope():
    """The scopes ride contextvars: a job submitted as copy_context().run counts against the
    open scope, a bare job counts nowhere (2026-11-14, a gate asking two votes on a pool)."""
    import contextvars
    from concurrent.futures import ThreadPoolExecutor

    def call():
        bank.note_usage({"model": "m", "input_tokens": 3})
    with bank.usage_scope() as acc:
        with ThreadPoolExecutor(max_workers=2) as pool:
            for f in [pool.submit(contextvars.copy_context().run, call) for _ in range(2)]:
                f.result()
    assert (acc["calls"], acc["input_tokens"]) == (2, 6)
    with bank.usage_scope() as acc:
        with ThreadPoolExecutor(max_workers=2) as pool:
            pool.submit(call).result()
    assert acc["calls"] == 0


FANOUT = (
    "import contextvars\n"
    "from concurrent.futures import ThreadPoolExecutor\n"
    "def vote():\n"
    "    " + NOTE + "\n"
    "with ThreadPoolExecutor(max_workers=2) as pool:\n"
    "    for f in [pool.submit(SUBMIT, vote) for _ in range(2)]:\n"
    "        f.result()\n" + PARITY)


def test_a_producer_fanning_out_with_the_context_records_its_cost(tmp_path):
    carried = make_bank(tmp_path, model="claude-sonnet-5-5", effort="medium",
                        body=FANOUT.replace("SUBMIT", "contextvars.copy_context().run"),
                        name="carried")
    code, _, _, refusals = run(carried, "--no-probe")
    assert (code, refusals) == (0, [])
    doc = json.loads((carried / "RELEASE.json").read_text())
    assert doc["usage"]["phases"]["main"]["calls"] == 2 * doc["n"]
    bare = make_bank(tmp_path, model="claude-sonnet-5-5", effort="medium",
                     body=FANOUT.replace("SUBMIT", "(lambda f: f())"), name="bare")
    code, _, _, refusals = run(bare, "--no-probe")
    assert code == bank.EXIT_REFUSED
    assert [r["rule"] for r in refusals] == ["cost-not-recorded"]


def test_a_score_key_the_release_owns_is_refused_before_repeats_and_probes(tmp_path):
    log = tmp_path / "calls.log"
    d = make_bank(tmp_path, body=counting(log), extra=(
        "def score(rows):\n"
        "    right = sum(1 for r in rows if r['right'])\n"
        "    return {'accuracy': right / len(rows), 'n': len(rows)}\n"))
    code, _, _, refusals = run(d)
    assert code == 65 and [r["rule"] for r in refusals] == ["bespoke-runner"]
    assert "'n'" in refusals[0]["what"] and "rename 'n' in score()" in refusals[0]["fix"]
    assert calls(log) == 40, "the main phase only: no repeat was spent"
    assert not (d / "RELEASE.json").exists()


def test_a_colliding_stamp_raises_before_any_call(tmp_path):
    log = tmp_path / "calls.log"
    d = make_bank(tmp_path, body=counting(log), extra="def stamp():\n    return {'model': 'x'}\n")
    with pytest.raises(bank.BankError, match="stamp"):
        run(d)
    assert calls(log) == 0


def test_a_model_change_misses_the_cache(tmp_path):
    log = tmp_path / "calls.log"
    body = counting(log).replace(PARITY, NOTE + "\n" + PARITY)
    d = make_bank(tmp_path, model="claude-sonnet-5-5", effort="medium", body=body, extra=KEYED)
    assert run(d, "--no-probe")[0] == 0
    log.unlink()
    assert run(d, "--no-probe")[0] == 0
    assert calls(log) == 8, "same model and effort: the cache answers the main phase"
    log.unlink()
    text = (d / "run.py").read_text().replace("MODEL = 'claude-sonnet-5-5'",
                                              "MODEL = 'claude-haiku-4-5'")
    (d / "run.py").write_text(text)
    assert run(d, "--no-probe")[0] == 0
    assert calls(log) == 40 + 8, "another model: every case answered afresh"
    rows = [json.loads(x) for x in (d / "RUNS" / bank.CACHE_FILE).read_text().splitlines()]
    assert {(r["model"], r["effort"]) for r in rows} == {("claude-sonnet-5-5", "medium"),
                                                         ("claude-haiku-4-5", "medium")}


def _legacy_cache(d):
    (d / "RUNS").mkdir()
    rows = [{"key": ["c%02d" % i, {"x": i}], "got": "yes" if i % 2 else "no"} for i in range(40)]
    (d / "RUNS" / bank.CACHE_FILE).write_text("".join(json.dumps(r) + "\n" for r in rows))


def test_a_legacy_cache_row_hits_only_under_the_same_released_model(tmp_path):
    log = tmp_path / "calls.log"
    d = make_bank(tmp_path, body=counting(log), extra=KEYED)
    _legacy_cache(d)
    bank.write_release(str(d), passed=True, n=40, bar={"accuracy": 0.9}, model=None)
    assert run(d)[0] == 0
    assert calls(log) == 8, "the previous release names the same model: legacy rows hit"
    two = tmp_path / "two"
    two.mkdir()
    log2 = tmp_path / "calls2.log"
    d2 = make_bank(two, body=counting(log2), extra=KEYED)
    _legacy_cache(d2)
    assert run(d2)[0] == 0
    assert calls(log2) == 40 + 8, "no release vouches for the legacy rows: they never hit"
    three = tmp_path / "three"
    three.mkdir()
    log3 = tmp_path / "calls3.log"
    d3 = make_bank(three, body=counting(log3), extra=KEYED)
    _legacy_cache(d3)
    bank.write_release(str(d3), passed=True, n=40, bar={"accuracy": 0.9},
                       model="claude-opus-5-5")
    assert run(d3)[0] == 0
    assert calls(log3) == 40 + 8, "the release names another model: legacy rows never hit"


def test_an_upper_bound_metric_passes_at_or_under_its_threshold(tmp_path):
    def bank_with(score_value, name):
        sub = tmp_path / name
        sub.mkdir()
        d = make_bank(sub, extra=(
            "def score(rows):\n"
            "    return {'missed_max': %r}\n" % score_value))
        (d / "run.py").write_text((d / "run.py").read_text().replace(
            "BAR = {'accuracy': 0.9}", "BAR = {'missed_max': 0.1}"))
        (d / "CODEBOOK.md").write_text((d / "CODEBOOK.md").read_text().replace(
            "accuracy >= 0.9", "missed_max <= 0.1"))
        return d
    ok = bank_with(0.05, "ok")
    assert bank.lint(ok) == []
    assert run(ok)[0] == 0 and release(ok)["passed"] is True
    edge = bank_with(0.1, "edge")
    assert run(edge)[0] == 0
    over = bank_with(0.2, "over")
    code, _, _, refusals = run(over)
    assert code == 1 and refusals == [] and release(over)["passed"] is False


def test_a_release_run_with_repeat_sample_0_is_refused(tmp_path):
    d = make_bank(tmp_path)
    code, _, _, refusals = run(d, "--repeat-sample", "0")
    assert code == 65 and [r["rule"] for r in refusals] == ["no-repeat"]
    assert not (d / "RELEASE.json").exists()


def test_a_raising_grader_does_not_hide_a_missing_cost_record(tmp_path):
    d = make_bank(tmp_path, model="claude-sonnet-5-5", effort="medium", extra=(
        "_grade = grade\n"
        "def grade(case, got):\n"
        "    if got is None:\n        return False\n"
        "    if case['id'] == 'c05':\n        raise ValueError('grader broke')\n"
        "    return _grade(case, got)\n"))
    # the canary case records its call, so the run reaches the full cost check
    canary = bank.probe_sample(bank.corpus(str(d)), 1)[0]["id"]
    text = (d / "run.py").read_text().replace(
        "def answer(case, model=MODEL, effort=EFFORT):\n",
        "def answer(case, model=MODEL, effort=EFFORT):\n    if case['id'] == %r:\n        %s\n"
        % (canary, NOTE))
    (d / "run.py").write_text(text)
    code, _, _, refusals = run(d)
    assert code == 65 and "cost-not-recorded" in [r["rule"] for r in refusals]
    assert "39 answered cases" in [r for r in refusals if r["rule"] == "cost-not-recorded"][0][
        "what"]


def test_an_import_failure_is_refused_from_the_caught_exception(tmp_path):
    # raises on the first import only: a second import (inside self_check) would succeed and
    # leave nothing to report
    marker = tmp_path / "imported-once"
    d = make_bank(tmp_path, extra=(
        "if not os.path.exists(%r):\n"
        "    open(%r, 'w').close()\n"
        "    raise RuntimeError('import time work')\n" % (str(marker), str(marker))))
    code, _, _, refusals = run(d)
    assert code == 65
    hits = [r for r in refusals if r["rule"] == "bespoke-runner"]
    assert hits and "RuntimeError: import time work" in hits[0]["what"]


# ------------------------------------------------------------------ the project's waiver list

def _waived_tree(tmp_path, waivers):
    """A project root (it holds .git) with career/judge-evals, a model bank whose rows are
    labeled by the judged model's family, and `waivers` as .trimwrit/bank-waivers.json."""
    root = tmp_path / "proj"
    (root / ".git").mkdir(parents=True)
    (root / "career").mkdir()
    d = make_bank(root / "career", model="claude-sonnet-5-5", effort="medium",
                  body=NOTE + "\n" + PARITY, name="judge-evals")
    text = (d / "run.py").read_text().replace("\"the door's own record\"",
                                              "\"a sonnet pass, unread\"")
    (d / "run.py").write_text(text)
    if waivers is not None:
        (root / ".trimwrit").mkdir()
        (root / ".trimwrit" / "bank-waivers.json").write_text(json.dumps(waivers))
    return d


def test_a_rule_the_project_waives_runs_to_a_release_that_names_it(tmp_path):
    d = _waived_tree(tmp_path, {"since": "2026-11-14", "why": "migration",
                                "banks": {"career/judge-evals": ["label-by-judged-model"]}})
    code, _, err, refusals = run(d, "--no-probe")
    assert code == 0 and refusals == [], err
    lines = [json.loads(x) for x in err.splitlines() if x.startswith("{")]
    waived = [x for x in lines if "waived" in x]
    assert waived and waived[0]["waived"] == "label-by-judged-model"
    assert waived[0]["bank"] == str(d) and "sonnet" in waived[0]["what"]
    doc = release(d)
    assert doc["waived"] == ["label-by-judged-model"] and bank.envelope_problems(doc) == []
    code, out, _, _ = run(d, "--self-check")
    assert code == 65, "the self check keeps reporting every refusal"


def test_a_rule_the_project_does_not_waive_is_refused(tmp_path):
    for waivers in (None, {"since": "2026-11-14", "why": "migration",
                           "banks": {"career/judge-evals": ["no-holdout"]}},
                    {"since": "2026-11-14", "why": "migration",
                     "banks": {"career/other-evals": ["label-by-judged-model"]}}):
        d = _waived_tree(tmp_path, waivers)
        code, _, _, refusals = run(d, "--no-probe")
        assert code == 65 and [r["rule"] for r in refusals] == ["label-by-judged-model"]
        assert not (d / "RELEASE.json").exists()
        import shutil
        shutil.rmtree(str(tmp_path / "proj"))


def test_a_custom_runner_has_bespoke_runner_waived(tmp_path):
    d = _waived_tree(tmp_path, {"since": "2026-11-14", "why": "migration",
                                "banks": {"career/judge-evals": ["label-by-judged-model"]},
                                "custom_runners": {"career/judge-evals": "its own loop"}})
    (d / "run.py").write_text((d / "run.py").read_text().replace(
        "if __name__", "def main():\n    pass\nif __name__"))
    code, _, err, refusals = run(d, "--no-probe")
    assert code == 0 and refusals == [], err
    assert release(d)["waived"] == ["bespoke-runner", "label-by-judged-model"]


def test_a_release_waived_key_is_a_list_of_rule_ids(tmp_path):
    d = make_bank(tmp_path)
    assert run(d)[0] == 0
    doc = release(d)
    assert "waived" not in doc
    for bad in ("label-by-judged-model", ["not-a-rule"]):
        assert any("waived" in p for p in bank.envelope_problems(dict(doc, waived=bad))), bad
    assert bank.envelope_problems(dict(doc, waived=["no-holdout"])) == []


# ------------------------------------------------------------------ final review fixes

def _waive(root_dir, d, rules):
    (root_dir / ".git").mkdir(exist_ok=True)
    (root_dir / ".trimwrit").mkdir(exist_ok=True)
    rel = os.path.relpath(str(d), str(root_dir)).replace(os.sep, "/")
    (root_dir / ".trimwrit" / "bank-waivers.json").write_text(json.dumps(
        {"since": "2026-11-14", "why": "migration", "banks": {rel: rules}}))


@pytest.mark.parametrize("model, effort, fix", [
    ("claude-sonnet-5-5", None, 'EFFORT = "model-default"'),
    ("opus", "medium", 'MODEL = "<full model id'),
])
def test_a_shape_a_schema_2_release_cannot_record_is_refused_before_any_call(
        tmp_path, model, effort, fix):
    """C1 (a): waived on model-not-pinned, the bank still cannot write a schema 2 release with
    that MODEL and EFFORT: refused before the main phase, whatever the waiver says."""
    log = tmp_path / "calls.log"
    d = make_bank(tmp_path, model=model, effort=effort, body=NOTE + "\n" + counting(log))
    _waive(tmp_path, d, ["model-not-pinned"])
    code, _, _, refusals = run(d)
    assert code == 65 and calls(log) == 0
    hits = [r for r in refusals if r["rule"] == "model-not-pinned"]
    assert hits and fix in hits[0]["fix"]
    assert not (d / "RELEASE.json").exists()


def test_a_silent_model_bank_is_refused_on_its_canary_and_caches_nothing(tmp_path):
    """M1: no answer of a refused run is reused (its cost was never recorded); the canary stops
    the run after one call, and the rows answered go to RUNS as evidence."""
    log = tmp_path / "calls.log"
    d = make_bank(tmp_path, model="claude-sonnet-5-5", effort="medium", body=counting(log),
                  extra="def cache_key(case):\n    return case['id']\n")
    code, _, _, refusals = run(d)
    assert code == 65 and calls(log) == 1
    assert [r["rule"] for r in refusals] == ["cost-not-recorded"]
    assert not (d / "RUNS" / bank.CACHE_FILE).exists()
    runs = [f for f in os.listdir(str(d / "RUNS")) if f.endswith(".jsonl")]
    assert len(runs) == 1
    rows = run_rows(d, runs[0][:-len(".jsonl")])
    assert len(rows) == 1 and rows[0]["refused"] == "cost-not-recorded"
    run(d)
    assert calls(log) == 2, "nothing of the refused run was cached"


def test_a_main_phase_refusal_writes_its_rows_first(tmp_path):
    d = make_bank(tmp_path, model="claude-sonnet-5-5", effort="medium",
                  body=NOTE.replace('"model": model', '"model": "claude-haiku-4-5"') + "\n"
                  + PARITY)
    code, _, _, refusals = run(d)
    assert code == 65 and refusals[0]["rule"] == "model-not-pinned"
    runs = [f for f in os.listdir(str(d / "RUNS")) if f.endswith(".jsonl")]
    assert len(runs) == 1 and not (d / "RELEASE.json").exists()


def test_a_malformed_waiver_list_exits_2_with_one_line_naming_it(tmp_path):
    d = make_bank(tmp_path)
    (tmp_path / ".git").mkdir()
    (tmp_path / ".trimwrit").mkdir()
    (tmp_path / ".trimwrit" / "bank-waivers.json").write_text("{not json")
    code, out, err, _ = run(d)
    assert code == 2
    lines = [x for x in err.splitlines() if x.strip()]
    assert len(lines) == 1 and "bank-waivers.json" in lines[0]
    assert "fix .trimwrit/bank-waivers.json" in lines[0]


def test_a_migrated_bank_with_a_schema_1_release_still_runs_to_schema_2(tmp_path):
    d = make_bank(tmp_path)
    bank.write_release(str(d), passed=True, n=1, bar={"accuracy": 0.9}, model=None)
    assert "bespoke-runner" in {r.rule for r in bank.lint(str(d))}
    code, _, err, refusals = run(d)
    assert code == 0 and refusals == [], err
    assert release(d)["schema"] == 2 and bank.lint(str(d)) == []


def test_a_killed_run_keeps_its_answers_and_the_next_run_resumes(tmp_path):
    """The scheduler kills a run at its step timeout (buyer reader bank, 2026-11-23: 398 reads, 20
    minutes, every killed run lost all of them). Once the canary held the cost check each fresh
    answer is on disk as it arrives."""
    log, die = tmp_path / "calls.log", tmp_path / "die"
    die.write_text("1")
    body = counting(log).replace(
        PARITY, NOTE + "\nif case['id'] == 'c30' and os.path.exists(%r):\n    os._exit(9)\n%s"
        % (str(die), PARITY))
    d = make_bank(tmp_path, model="claude-sonnet-5-5", effort="medium", body=body, extra=KEYED)
    p = subprocess.run([sys.executable, str(d / "run.py"), "--no-probe", "--jobs", "1"],
                       capture_output=True, text=True)
    assert p.returncode == 9
    assert not (d / "RELEASE.json").exists()
    kept = (d / "RUNS" / bank.CACHE_FILE).read_text().splitlines()
    assert len(kept) >= 25, "the answers before the kill are on disk"
    die.unlink()
    log.unlink()
    assert run(d, "--no-probe")[0] == 0
    assert calls(log) <= 40 - len(kept) + 8, "the resumed run answers only what the kill lost"


# ------------------------------------------------------------------ a run that stops on its budget

KEY = "def cache_key(case):\n    return [case['id'], case['input']]\n"
SLOW = "import time\ntime.sleep(0.05)\n" + NOTE + "\n" + PARITY


def test_a_run_past_its_budget_keeps_its_answers_and_the_next_resumes(tmp_path, monkeypatch):
    log = tmp_path / "calls.log"
    body = ("with open(%r, 'a') as fh:\n    fh.write(case['id'] + '\\n')\n" % str(log)) + SLOW
    d = make_bank(tmp_path, model="claude-opus-5-5", effort="high", body=body, extra=KEY)
    monkeypatch.setenv(bank.STEP_BUDGET_ENV, "0.6")
    code, out, _, _ = run(d, "--jobs", "1")
    assert code == bank.EXIT_BUDGET_CUT
    assert json.loads(out.strip().splitlines()[-1])["budget_cut"] == "main"
    assert not (d / "RELEASE.json").exists(), "a cut run writes no release"
    kept = len((d / "RUNS" / bank.CACHE_FILE).read_text().splitlines())
    assert 0 < kept < 40 and calls(log) == kept
    monkeypatch.delenv(bank.STEP_BUDGET_ENV)
    code, _, _, _ = run(d)
    assert code == 0 and calls(log) == 40 + 8 + 20 + 20, "40 main (kept ones not asked again)"
    assert release(d)["usage"]["phases"]["main"]["cached"] == kept


def test_a_cut_in_the_probes_resumes_without_asking_the_kept_probes_again(tmp_path, monkeypatch):
    log = tmp_path / "calls.log"
    body = ("with open(%r, 'a') as fh:\n    fh.write(case['id'] + '\\n')\n" % str(log)) + NOTE \
        + "\n" + PARITY
    d = make_bank(tmp_path, model="claude-opus-5-5", effort="high", body=body, extra=KEY)
    # the budget ends inside the probes: the main phase and the repeats are kept
    from trimwrit import bank_run
    real = bank_run._Budget.spend
    seen = {"n": 0}

    def spend(self, phase):
        if phase == "probe":
            seen["n"] += 1
            if seen["n"] > 5:
                with self.lock:
                    self.hit = self.hit or phase
                raise bank.BudgetCut(phase)
        return real(self, phase)

    monkeypatch.setenv(bank.STEP_BUDGET_ENV, "3600")
    monkeypatch.setattr(bank_run._Budget, "spend", spend)
    code, out, _, _ = run(d, "--jobs", "1")
    assert code == bank.EXIT_BUDGET_CUT and "probe" in json.loads(out.strip().splitlines()[-1])["budget_cut"]
    first = calls(log)
    assert first == 40 + 8 + 5
    monkeypatch.setattr(bank_run._Budget, "spend", real)
    code, _, _, _ = run(d)
    assert code == 0
    assert calls(log) == first + 40 - 5 + 0, "main, repeats and 5 probes come from the cache"
    doc = release(d)
    assert doc["usage"]["phases"]["probe"]["calls"] == 40 - 5


def test_the_probes_run_on_the_jobs_of_the_run(tmp_path):
    seen = set()
    lock = threading.Lock()

    def ans(case, model=None, effort=None):
        with lock:
            seen.add(threading.get_ident())
        import time
        time.sleep(0.05)
        return "yes" if case["input"]["x"] % 2 else "no"

    cases = [{"id": "c%d" % i, "input": {"x": i}, "expected": "yes" if i % 2 else "no"}
             for i in range(12)]
    rows = [{"id": c["id"], "right": True} for c in cases]
    d = bank.probe(cases, rows, ans, lambda c, g: g == c["expected"], "claude-opus-5-5",
                   sample=12, jobs=4)
    assert d["n"] == 12 and d["right"] == 12 and len(seen) > 1
