"""Helpers to run a plugin hook the way Claude Code does: a payload on stdin, --home on argv,
no inherited CLAUDE_* or ANTHROPIC_* variable."""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def plugin(name):
    return os.path.join(ROOT, "plugins", name)


_SCRATCH = []


def scratch_cwd():
    """A directory outside any project, so a hook run from it never finds a live config."""
    if not _SCRATCH:
        _SCRATCH.append(tempfile.mkdtemp(prefix="gates-cwd-"))
    return _SCRATCH[0]


def clean_env(extra=None):
    """The parent env minus every CLAUDE_* and ANTHROPIC_* variable (CLAUDE_PROJECT_DIR,
    CLAUDE_SESSION_ID and CLAUDE_PLUGIN_DATA among them), unless a test passes them in extra."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE_", "ANTHROPIC_"))}
    env.update(extra or {})
    return env


def run_py(name, script, payload, home, *args, env=None, cwd=None):
    stdin = payload if isinstance(payload, str) else json.dumps(payload)
    return subprocess.run([sys.executable, os.path.join(plugin(name), "scripts", script),
                           "--home", str(home), *args], input=stdin, capture_output=True,
                          text=True, env=clean_env(env), cwd=cwd or str(home), timeout=60)


def run_sh(name, script, payload, *args, env=None, cwd=None):
    stdin = "" if payload is None else (payload if isinstance(payload, str) else json.dumps(payload))
    return subprocess.run(["bash", os.path.join(plugin(name), "scripts", script), *args],
                          input=stdin, capture_output=True, text=True, env=clean_env(env),
                          cwd=cwd or scratch_cwd(), timeout=120)


def write_config(home, data):
    os.makedirs(str(home), exist_ok=True)
    with open(os.path.join(str(home), "trimwrit-gates.json"), "w", encoding="utf-8") as fh:
        json.dump(data, fh)


def rows(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]
    except FileNotFoundError:
        return []


def eval_cases(name):
    """The plugin's eval cases, each regex grader given its samples from grader_samples.json.

    `claude plugin eval` rejects any grader key it does not know, `must_match` and
    `must_not_match` among them (Claude Code 2.1.289: "Unrecognized key(s) in object"), so the
    shipped grader files carry none and their proof samples live here, read back by
    `trimwrit.check.check_case` exactly as if they sat in the grader."""
    sys.path.insert(0, ROOT)
    from trimwrit import cases
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "grader_samples.json"),
              encoding="utf-8") as fh:
        samples = json.load(fh).get(name, {})
    found = cases.discover(os.path.join(plugin(name), "evals"))
    names = {g.get("name") for case in found for g in case.graders}
    stale = sorted(set(samples) - names)
    assert not stale, "grader_samples.json names graders {} no longer has: {}".format(name, stale)
    for case in found:
        for grader in case.graders:
            grader.update(samples.get(grader.get("name"), {}))
    return found


def _gatekit_constant(name):
    """A constant of gatekit's trace.py read from the source by ast, so no test imports one
    gatekit copy over the copy a plugin under test loads."""
    import ast
    with open(os.path.join(ROOT, "gates", "gatekit", "trace.py"), encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == name
                                                 for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError("gatekit trace.py has no " + name)


RESEND = _gatekit_constant("FOCUS_RESEND")
_PREFLIGHT_HINT = _gatekit_constant("PREFLIGHT_HINT")


def refusal_end(name):
    """How a real Stop refusal of plugin `name` ends: its gatekit copy's preflight command, then
    RESEND."""
    path = os.path.join(plugin(name), "gatekit", "preflight.py")
    return _PREFLIGHT_HINT.format(path=path) + " " + RESEND
