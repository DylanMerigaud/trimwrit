#!/usr/bin/env python3
"""gatekit.trace: the chain cap, the crash report and the refusal witness every gate shares.

Ported from growth-cockpit's hook_trace.py (2026-09-30). Why each part exists:

THE CHAIN CAP. A Stop gate is a regex. A false positive the model cannot write around would
block every answer of the turn, and Claude Code's own override (8 consecutive continuations
shared by every Stop hook) ends such a loop without telling the hook. Each Stop gate counts ITS
OWN consecutive blocks inside one stop chain (`stop_hook_active` true means the chain goes on)
and at CHAIN_CAP lets the turn end, writes a `cap` row and says so in a systemMessage. A
PreToolUse deny has no such loop, so no PreToolUse gate carries a cap.

THREE REFUSALS PER ANSWER. Every Stop gate runs in parallel on the same final text, and a gate
that passes once restarts its own count, so six gates taking turns refused one answer ten times
(2026-12-17). chain_should_block also counts the refused passes of the stop chain (a pass is
its final text, adjacent equal texts are one pass), whatever gates refused them: the fourth
text is shown (an `answer_cap` row), and the third refusal says it is the last (LAST_REFUSAL,
appended by stop_reason). The per-gate cap stays: it ends the loop of an identical text resent.

A CRASH IS LOUD, AND THE SESSION STAYS USABLE. A gate that raises, or has not decided after its
alarm, lets the action through (a broken hook must never brick a session), writes a `crash` or
`timeout` row, runs the configured crash command, and prints a systemMessage the user sees. The
next clean run records the recovery.

NO BYPASS. No environment variable and no marker file turns a gate off. The only knob is
`--home DIR`, an argument no hooks.json passes: tests point every file at a fixture with it.

A LONG SESSION RUNS THE INSTALLED VERSION. Claude Code fixes ${CLAUDE_PLUGIN_ROOT} when a session
starts, so a fix reaches a running session only when its process restarts: one opened on
handback-gate 0.5.0 ran it for three days through 0.6.0, 0.7.0 and 0.7.1 (2026-11-03 to 11-06).
configure() is the first call of every gate, before stdin is read, so a copy that is no longer
the one installed hands over there (follow_install). The registry is read as data: a file it
cannot read, or a target that is not there, leaves the running copy in charge.

A REFUSAL ASKS FOR THE WHOLE ANSWER AGAIN. The user reads only the model's next message (focus
mode), so a re-answer that patches the refused one leaves him a fragment. stop_block() (and
stop_reason() for a gate that refuses by exit 2) ends every Stop refusal on FOCUS_RESEND and
records the refused text's length in <session>.refused; refused_len() reads it back for a gate
that refuses a re-answer much shorter than what was refused, clear_refused() drops it.

EVERY GATE READS A DRAFT AT ONCE. A model learnt the objections one refused answer at a time.
preflight.py (next to this file) runs every Stop gate on a draft with `"preflight": true` in the
payload (exactly the boolean, never an environment variable): the verdict is the real one, only
the bookkeeping goes (no count, no witness row, no ledger row, no state file, no crash command;
a crash exits 3 and a health row is printed on stderr, `preflight-trace: <row>`). A real refusal
names the command (PREFLIGHT_HINT, appended by stop_reason); nothing else changes on a real pass.

WHERE THINGS GO is configuration, section "trace" of trimwrit-gates.json:
  ledger            the health JSONL (default: the plugin's data directory)
  witness_module    a Python file exposing log(door, event, reason_class, session_id) that
                    counts refusals (default: door-refusals.jsonl next to the health ledger)
  on_crash_command  an argv list, run detached as `<argv> hook:<name> --ok` or
                    `<argv> hook:<name> --detail D --reproduce R` (default: none)
"""
import hashlib
import importlib.util
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import traceback
from datetime import datetime

try:
    import fcntl
except ImportError:  # not a POSIX system: the answer file goes unlocked
    fcntl = None

if __package__:
    from . import config, transcript
else:  # run as a script: python3 gatekit/trace.py witness ...
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from gatekit import config, transcript  # noqa: E402

LEDGER_NAME = "hook-health.jsonl"
REFUSALS_NAME = "door-refusals.jsonl"
STATE_NAME = "trimwrit-gates"
REGISTRY_NAME = "installed_plugins.json"
CACHE_NAME = "cache"
CHAIN_CAP = 3
DETAIL_MAX = 600
ENV_SESSION = "CLAUDE_SESSION_ID"
ENV_DATA = "CLAUDE_PLUGIN_DATA"
TRACE_DEFAULTS = {"ledger": "", "witness_module": "", "on_crash_command": []}
# The user reads only the model's NEXT message (focus mode): a refusal answered by a patch of
# the refused text leaves him a fragment. Every Stop refusal ends on this sentence (stop_block),
# and the refused text's length goes to <session>.refused so a later gate can refuse a
# re-answer much shorter than what was refused.
FOCUS_RESEND = ("He sees only your next message (focus mode): write the WHOLE answer again, "
                "corrected, every point he asked included, not a patch of the refused one.")
REFUSED_SUFFIX = ".refused"
REFUSED_CHAIN_S = 120
REFUSED_TTL_S = 3600
# Three refused passes per answer, whatever gates refused them: the fourth text is shown. A
# pass is its final text (every gate of one pass hashes the same last_assistant_message). The
# file <session>.answer.chain holds a head line `chain <first pass key or -> <epoch> <turn or ->`
# written by every gate of a chain's first pass (refusing or passing; the turn is the last row
# the person typed, so the same first text in a new turn is a new chain), then the refused keys,
# one per line.
ANSWER_CAP = 3
ANSWER_SUFFIX = ".answer.chain"
ANSWER_HEAD = "chain"
ANSWER_SAME_PASS_S = 120  # a first-pass gate finding its own key this recent rewrites nothing
ANSWER_TTL_S = 3600  # a file not written for an hour is no chain any more
LAST_REFUSAL = ("This is refusal 3 of 3 for this answer: your next message is shown to him "
                "whatever the gates say. Hand any gesture an objection asks for that outlasts "
                "this message to a background job or a hidden session now, then write the whole "
                "answer again and end it with a short section, one plain line per objection of "
                "this pass you could not clear, saying what is open and what you started for it.")
# Every real Stop refusal names the command that reads a draft with every gate at once.
PREFLIGHT_HINT = ("Before you resend, read the draft with every end-of-turn gate at once: "
                  "`python3 {path} --file DRAFT`.")
PREFLIGHT_KEY = "preflight"
PREFLIGHT_TRACE = "preflight-trace: "
# Printed once on stderr when a preflight payload is remembered: a gate whose gatekit predates
# the draft read never prints it, and preflight.py then says it did not read.
PREFLIGHT_ACK = "preflight-ack"
PREFLIGHT_CRASH_EXIT = 3

_HOME = None
_PAYLOAD = {}
_SETTINGS = None
_RELEASED = None
_ACKED = False


class HookTimeout(Exception):
    """Raised by the alarm when a hook has not decided in time."""


def installed_root(root):
    """The directory Claude Code's registry installs this plugin at now, when `root` is a cached
    copy (<plugins>/cache/<market>/<name>/<version>) and that is another existing directory;
    None otherwise, and for a registry it cannot read. Several entries (a user and a project
    scope): the newest lastUpdated, the rule of every reader of that file."""
    version_dir = os.path.abspath(root)
    name_dir = os.path.dirname(version_dir)
    market_dir = os.path.dirname(name_dir)
    cache_dir = os.path.dirname(market_dir)
    if os.path.basename(cache_dir) != CACHE_NAME:
        return None
    key = "{}@{}".format(os.path.basename(name_dir), os.path.basename(market_dir))
    try:
        with open(os.path.join(os.path.dirname(cache_dir), REGISTRY_NAME),
                  encoding="utf-8") as fh:
            entries = json.load(fh)["plugins"][key]
        rows = [e for e in entries if isinstance(e.get("installPath"), str)
                and os.path.isdir(e["installPath"])]
        newest = max(rows, key=lambda e: str(e.get("lastUpdated") or ""))["installPath"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return None if os.path.realpath(newest) == os.path.realpath(version_dir) else newest


def follow_install(argv):
    """Replace this process with the same script of the installed copy, argv and stdin intact,
    when this copy is not the installed one. Returns when there is nothing to follow."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    script = os.path.abspath(argv[0])
    if not script.startswith(root + os.sep):
        return
    installed = installed_root(root)
    target = os.path.join(installed, os.path.relpath(script, root)) if installed else None
    if target and os.path.isfile(target):
        try:
            os.execv(sys.executable, [sys.executable, target] + argv[1:])
        except OSError:
            pass


def configure(argv):
    """Hand over to the installed copy when this one is stale (follow_install), then take
    `--home DIR` out of argv (in place) and remember it. Returns argv."""
    global _HOME, _SETTINGS
    follow_install(argv)
    if "--home" in argv:
        i = argv.index("--home")
        if i + 1 >= len(argv):
            raise SystemExit("--home needs a directory")
        _HOME = argv[i + 1]
        del argv[i:i + 2]
        _SETTINGS = None
    return argv


def home():
    return _HOME


def trace_settings():
    """The "trace" section. A broken file must not break the crash path that reports it, so an
    error here falls back to the defaults (plugin_settings validates the same section and
    raises it inside run(), where it becomes a crash row)."""
    global _SETTINGS
    if _SETTINGS is None:
        try:
            _SETTINGS = config.load("trace", TRACE_DEFAULTS, _PAYLOAD, _HOME)
        except config.ConfigError:
            _SETTINGS = dict(TRACE_DEFAULTS)
    return _SETTINGS


def plugin_settings(payload=None, root=None):
    """This plugin's own section. Raises config.ConfigError, which run() reports as a crash.
    `root` names the plugin directory whose defaults.json applies; a plugin script passes its
    PLUGIN_ROOT, because one Python process holds a single gatekit module and a gate imported
    next to another would otherwise read the wrong defaults."""
    p = payload if payload is not None else _PAYLOAD
    config.load("trace", TRACE_DEFAULTS, p, _HOME)  # a typo under "trace" is loud here too
    return config.load_plugin(p, _HOME, root)


def data_dir():
    if _HOME:
        return _HOME
    return os.environ.get(ENV_DATA) or os.path.join(os.path.expanduser("~"), ".claude",
                                                    STATE_NAME)


def ledger_path():
    if _HOME:
        return os.path.join(_HOME, LEDGER_NAME)
    configured = trace_settings().get("ledger")
    return config.expand(configured) if configured else os.path.join(data_dir(), LEDGER_NAME)


def refusals_path():
    return os.path.join(os.path.dirname(ledger_path()), REFUSALS_NAME)


def state_dir():
    d = os.path.join(_HOME, "state") if _HOME else os.path.join(tempfile.gettempdir(), STATE_NAME)
    if not is_preflight():  # a read in preflight creates nothing
        os.makedirs(d, exist_ok=True)
    return d


def is_preflight(payload=None):
    """True when the payload's `preflight` is exactly True (the payload `remember`ed when none
    is given): a draft read by preflight.py, whose bookkeeping is skipped."""
    p = payload if isinstance(payload, dict) else _PAYLOAD
    return (p or {}).get(PREFLIGHT_KEY) is True


def _quiet(payload=None):
    """No bookkeeping: the given payload or the remembered one is a preflight read."""
    return is_preflight(payload) or is_preflight()


def preflight_path():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "preflight.py")


def remember(payload):
    """Keep the payload so a crash row can name the session and the cwd. A preflight payload
    is acknowledged once on stderr (PREFLIGHT_ACK)."""
    global _PAYLOAD, _SETTINGS, _ACKED
    _PAYLOAD = payload if isinstance(payload, dict) else {}
    _SETTINGS = None
    if is_preflight(_PAYLOAD) and not _ACKED:
        _ACKED = True
        sys.stderr.write(PREFLIGHT_ACK + "\n")
        sys.stderr.flush()
    return _PAYLOAD


def session_key(payload=None):
    p = payload if isinstance(payload, dict) else _PAYLOAD
    return (p or {}).get("session_id") or os.environ.get(ENV_SESSION, "")


def session_file(session_id, suffix):
    key = hashlib.sha256((session_id or "no-id").encode("utf-8")).hexdigest()[:16]
    return os.path.join(state_dir(), key + suffix)


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _parse_iso(text):
    try:
        return datetime.fromisoformat(str(text))
    except (TypeError, ValueError):
        return None


def _age_s(at):
    """Seconds since the ISO time `at`, or None when it does not parse."""
    when = _parse_iso(at)
    if when is None:
        return None
    if when.tzinfo is None:
        when = when.astimezone()
    return (datetime.now().astimezone() - when).total_seconds()


def refused_path(payload=None):
    """The `.refused` record of this session, or None when no session key is known."""
    key = session_key(payload)
    return session_file(key, REFUSED_SUFFIX) if key else None


def record_refused(payload, final_text):
    """Write {"len": n, "at": iso} for the refused final text; within REFUSED_CHAIN_S of an
    earlier record (the same stop chain) the larger length is kept. No session key, an empty
    text, an unwritable state directory or a preflight read records nothing and never raises."""
    if _quiet(payload) or not isinstance(final_text, str) or not final_text:
        return False
    try:
        path = refused_path(payload)
        if not path:
            return False
        n = len(final_text)
        try:
            with open(path, encoding="utf-8") as fh:
                old = json.load(fh)
            age = _age_s(old.get("at"))
            if age is not None and 0 <= age <= REFUSED_CHAIN_S:
                n = max(n, int(old.get("len") or 0))
        except (OSError, ValueError, TypeError, AttributeError):
            pass
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"len": n, "at": now_iso()}, fh)
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def refused_len(payload=None):
    """The length of the last refused final text of this session, or None when there is no
    record, it does not parse, or it is older than REFUSED_TTL_S."""
    try:
        path = refused_path(payload)
        if not path:
            return None
        with open(path, encoding="utf-8") as fh:
            row = json.load(fh)
        age = _age_s(row.get("at"))
        if age is None or age > REFUSED_TTL_S:
            return None
        return int(row["len"])
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def clear_refused(payload=None):
    if _quiet(payload):
        return
    try:
        path = refused_path(payload)
        if path:
            os.remove(path)
    except OSError:
        pass


def _add(text, part):
    return (text + " " + part) if text else part


def stop_reason(reason, payload=None, final_text=None):
    """The reason of a Stop refusal, in this order: the reason, PREFLIGHT_HINT, LAST_REFUSAL
    when this chain already holds ANSWER_CAP refused passes, FOCUS_RESEND; each once, however
    often the reason comes back through here. The refused text's length is recorded
    (record_refused). In preflight only FOCUS_RESEND is added (the reader cuts there) and
    nothing is recorded. For a gate that refuses by exit 2 with the reason on stderr."""
    text = (reason or "").rstrip()
    if text.endswith(FOCUS_RESEND):
        text = text[:-len(FOCUS_RESEND)].rstrip()
    if not _quiet(payload):
        hint = PREFLIGHT_HINT.format(path=preflight_path())
        if PREFLIGHT_HINT.split("{path}")[0] not in text:  # any copy's hint counts as there
            if LAST_REFUSAL in text:  # the hint goes before it, never after
                head = text[:text.index(LAST_REFUSAL)].rstrip()
                text = _add(_add(head, hint), text[text.index(LAST_REFUSAL):])
            else:
                text = _add(text, hint)
        # relies on the gate having called chain_should_block first (this pass already recorded)
        if LAST_REFUSAL not in text and len(answer_passes(payload)) >= ANSWER_CAP:
            text = _add(text, LAST_REFUSAL)
    text = _add(text, FOCUS_RESEND)
    record_refused(payload, final_text)
    return text


def stop_block(reason, payload=None, final_text=None):
    """The JSON line of a Stop refusal: {"decision": "block", "reason": stop_reason(...)}."""
    return json.dumps({"decision": "block",
                       "reason": stop_reason(reason, payload, final_text)}, ensure_ascii=False)


def append_jsonl(path, rows, ensure_ascii=False):
    """Append records to a JSONL file, never onto a torn line. A full disk or a killed process
    cuts an append mid record; the next one then starts on a fresh line. The records leave in
    one O_APPEND write, so a buffer boundary never splits them. Raises OSError."""
    data = "".join(json.dumps(r, ensure_ascii=ensure_ascii) + "\n" for r in rows).encode("utf-8")
    if not data:
        return
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o666)
    try:
        size = os.fstat(fd).st_size
        if size and os.pread(fd, 1, size - 1) != b"\n":
            sys.stderr.write("gatekit: torn last line in {}, appending after it\n".format(path))
            data = b"\n" + data
        while data:
            data = data[os.write(fd, data):]
    finally:
        os.close(fd)


def _salvage(line):
    """The whole record glued after a torn fragment on one line, else None."""
    at = line.find('{"', 1)
    while at != -1:
        try:
            return json.loads(line[at:])
        except ValueError:
            at = line.find('{"', at + 1)
    return None


def read_jsonl(path):
    """Every readable record of a JSONL file, [] when it does not exist. A torn line costs its
    own record only, said on stderr: a strict read would crash every later run of the hook."""
    rows = []
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for number, line in enumerate(fh, 1):
                if not line.strip():
                    continue
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    sys.stderr.write("gatekit: torn line {} of {}\n".format(number, path))
                    row = _salvage(line.strip())
                    if row is not None:
                        rows.append(row)
    except FileNotFoundError:
        return []
    return rows


def _append(path, row):
    append_jsonl(path, [row], ensure_ascii=True)


def trace(hook, event, outcome, payload=None, **fields):
    """Append one health row. True when written; an unwritable ledger says so on stderr. In
    preflight the row is printed on stderr (PREFLIGHT_TRACE, one JSON line), never written:
    the reader takes an `*_error` outcome as a gate that did not read."""
    p = payload if isinstance(payload, dict) else _PAYLOAD
    row = {"at": now_iso(), "hook": hook, "event": event, "outcome": outcome,
           "session": session_key(p), "cwd": (p or {}).get("cwd") or os.getcwd()}
    for k, v in fields.items():
        if isinstance(v, str) and len(v) > DETAIL_MAX:
            v = v[:DETAIL_MAX]
        row[k] = v
    if _quiet(payload):
        sys.stderr.write(PREFLIGHT_TRACE + json.dumps(row, ensure_ascii=True) + "\n")
        return False
    try:
        _append(ledger_path(), row)
        return True
    except OSError as e:
        sys.stderr.write("gatekit: health ledger unwritable ({}): {}\n".format(e, row))
        return False


def witness_script():
    if _HOME:
        fixture = os.path.join(_HOME, "door_ledger.py")
        return fixture if os.path.isfile(fixture) else None
    configured = trace_settings().get("witness_module")
    return config.expand(configured) if configured else None


def witness(door, event, reason_class, payload=None, script=None):
    """Count one refusal. The door already decided: a witness that cannot be reached changes
    nothing here. `script` lets a caller name a module explicitly. A preflight read counts
    nothing."""
    if _quiet(payload):
        return False
    sid = session_key(payload) or None
    script = script or witness_script()
    if script:
        if not os.path.isfile(script):
            sys.stderr.write("gatekit: witness module missing: {}\n".format(script))
            return False
        try:
            spec = importlib.util.spec_from_file_location("gatekit_witness", script)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return bool(mod.log(door, event, reason_class, sid))
        except Exception as e:  # noqa: BLE001  said on stderr, never a change of decision
            sys.stderr.write("gatekit: witness unreachable: {}\n".format(e))
            return False
    try:
        _append(refusals_path(), {"at": now_iso(), "door": door, "event": event,
                                  "reason_class": reason_class, "session": sid or ""})
        return True
    except OSError as e:
        sys.stderr.write("gatekit: refusal ledger unwritable: {}\n".format(e))
        return False


def _read_int(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return int(fh.read().strip() or 0)
    except (OSError, ValueError):
        return 0


def _write_int(path, n):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(str(n))


def chain_path(hook, payload):
    return session_file(session_key(payload), "." + hook + ".chain")


def pass_key(payload):
    """The key of this pass: sha256 (16 hex) of its final text, "" when there is no text."""
    text = transcript.final_text(payload)
    if not isinstance(text, str) or not text:
        return ""
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]


def answer_path(payload):
    return session_file(session_key(payload), ANSWER_SUFFIX)


def _read_answer(path):
    """(head, keys) of an answer file: head is (first pass key, epoch) or None when the file
    is missing, unreadable, older than ANSWER_TTL_S, or has no head line (a file of keys only,
    written before the head existed, is an old chain to discard); keys are the refused passes
    with ADJACENT equal keys merged (every gate of one pass finishes before the next pass
    starts; a key may appear twice with another one between)."""
    try:
        if time.time() - os.path.getmtime(path) > ANSWER_TTL_S:
            return None, []
        with open(path, encoding="utf-8", errors="replace") as fh:
            lines = [x.strip() for x in fh.read().split("\n") if x.strip()]
    except (OSError, ValueError):
        return None, []
    parts = lines[0].split(" ") if lines else []
    if len(parts) not in (3, 4) or parts[0] != ANSWER_HEAD:
        return None, []
    try:
        turn = parts[3] if len(parts) == 4 and parts[3] != "-" else ""  # 3 fields: no turn
        head = ("" if parts[1] == "-" else parts[1], float(parts[2]), turn)
    except ValueError:
        return None, []
    keys = []
    for line in lines[1:]:
        if not keys or keys[-1] != line:
            keys.append(line)
    return head, keys


def answer_passes(payload):
    """The refused passes of this stop chain, oldest first (_read_answer). A file that cannot
    be read counts as no earlier pass."""
    try:
        path = answer_path(payload)
    except OSError:
        return []
    return _read_answer(path)[1]


def _write_answer(path, head_key, keys, turn=""):
    """Rewrite the answer file: a head line naming this chain's first pass and its turn, then
    `keys`. A rewrite that fails removes the file, so no earlier chain's count survives; the
    error is raised for the caller's row."""
    tmp = "{}.{}.tmp".format(path, os.getpid())
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write("{} {} {:.3f} {}\n".format(ANSWER_HEAD, head_key or "-", time.time(),
                                                turn or "-"))
            fh.write("".join(k + "\n" for k in keys))
        os.replace(tmp, path)
    except OSError:
        for leftover in (tmp, path):
            try:
                os.remove(leftover)
            except OSError:
                pass
        raise


def _append_answer(path, key):
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o666)
    try:
        os.write(fd, (key + "\n").encode("ascii"))
    finally:
        os.close(fd)


class _AnswerLock(object):
    """An exclusive lock on <answer file>.lock around a read and its write, so two gates of
    one pass never interleave theirs. No fcntl (another system): no lock."""

    def __init__(self, path):
        self.path = path + ".lock"
        self.fd = None

    def __enter__(self):
        if fcntl is not None:
            self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o666)
            fcntl.flock(self.fd, fcntl.LOCK_EX)
        return self

    def __exit__(self, *_exc):
        if self.fd is not None:
            os.close(self.fd)  # closing releases the lock
        return False


def turn_id(payload):
    """The turn of this pass: a short id of the last row the person typed in the transcript
    (transcript.last_typed_row_id), "" when it cannot be read."""
    try:
        return transcript.last_typed_row_id((payload or {}).get("transcript_path") or "")
    except Exception:  # noqa: BLE001  an unreadable turn falls back to the key-only rule
        return ""


def _first_pass(path, key, refused, turn=""):
    """A gate of a chain's first pass (`stop_hook_active` false), refusing or passing: the
    file then holds the head of this chain and, when this gate refuses, the pass's key. A file
    whose head already names this pass (same key, within ANSWER_SAME_PASS_S, same turn) is
    this chain: a later pass may have appended, nothing is rewritten. The same first text in a
    new turn is a new chain; a turn that cannot be read on either side (empty) leaves the key
    and the time to decide. An empty key always starts anew."""
    with _AnswerLock(path):
        head, keys = _read_answer(path)
        # abs: the head's time is rounded, so it can sit a fraction of a second ahead
        same = key and head and head[0] == key and \
            abs(time.time() - head[1]) <= ANSWER_SAME_PASS_S and \
            (not head[2] or not turn or head[2] == turn)
        if same:
            if refused and key not in keys:
                _append_answer(path, key)
            return
        _write_answer(path, key, [key] if refused and key else [], turn)


def _later_pass(hook, payload, path, key, detail):
    """A refused later pass: True when ANSWER_CAP passes are already counted before it (an
    `answer_cap` row), else its key appended (a file with no chain head starts one)."""
    with _AnswerLock(path):
        head, passes = _read_answer(path)
        earlier = passes[:-1] if passes and passes[-1] == key else passes
        if len(earlier) >= ANSWER_CAP:
            trace(hook, "Stop", "answer_cap", payload, passes=len(earlier), key=key,
                  detail=detail)
            return True
        if head is None:
            _write_answer(path, "", [key])
        elif not passes or passes[-1] != key:
            _append_answer(path, key)
    return False


def _safe_key(payload):
    try:
        return pass_key(payload)
    except (OSError, ValueError, TypeError, AttributeError):
        return ""


def _answer_released(hook, payload, detail):
    """The answer step of chain_should_block: True when this chain already holds ANSWER_CAP
    refused passes before this one (an `answer_cap` row is written). Otherwise this pass's key
    is recorded (_first_pass on a chain's first pass) and False. The third text resent byte for
    byte is the same pass as the third: it is not recorded again and ends on the per-gate cap.
    Any error writes an `answer_error` row and is False (the per-gate verdict stands)."""
    key = _safe_key(payload)
    try:
        path = answer_path(payload)
        if not (payload or {}).get("stop_hook_active"):
            _first_pass(path, key, True, turn_id(payload))
            return False
        if not key:
            return False
        return _later_pass(hook, payload, path, key, detail)
    except (OSError, ValueError, TypeError, AttributeError) as e:
        trace(hook, "Stop", "answer_error", payload,
              detail="{}: {}".format(type(e).__name__, e))
    return False


def released_by():
    """Why the last chain_should_block that returned False let the turn end: "answer" (this
    answer was refused ANSWER_CAP times), "gate" (this gate blocked CHAIN_CAP times in a row),
    or None before any."""
    return _RELEASED


def chain_should_block(hook, payload, detail):
    """For a Stop gate that found a violation. True: block now. False: the turn ends, the
    caller prints cap_message(). Two bounds: this answer was already refused ANSWER_CAP times
    in this stop chain, by any gates (an `answer_cap` row); or this gate already blocked
    CHAIN_CAP times in a row (a `cap` row: an identical text resent). A preflight read is
    always True and writes nothing: the draft hears every objection, no count moves."""
    global _RELEASED
    if _quiet(payload):
        return True
    if _answer_released(hook, payload, detail):
        _RELEASED = "answer"
        return False
    path = chain_path(hook, payload)
    used = _read_int(path) if (payload or {}).get("stop_hook_active") else 0
    if used >= CHAIN_CAP:
        _write_int(path, 0)
        trace(hook, "Stop", "cap", payload, blocks=used, detail=detail)
        _RELEASED = "gate"
        return False
    _write_int(path, used + 1)
    return True


def chain_clear(hook, payload):
    """For a Stop gate that lets this pass through: its own count restarts, and a chain's
    first pass (`stop_hook_active` false) marks the new chain in the answer file, so another
    turn's count never reaches it (_first_pass). Nothing in preflight."""
    if _quiet(payload):
        return
    if not (payload or {}).get("stop_hook_active"):
        try:
            _first_pass(answer_path(payload), _safe_key(payload), False, turn_id(payload))
        except (OSError, ValueError, TypeError, AttributeError) as e:
            trace(hook, "Stop", "answer_error", payload,
                  detail="{}: {}".format(type(e).__name__, e))
    try:
        os.remove(chain_path(hook, payload))
    except OSError:
        pass


def cap_message(hook, detail):
    if released_by() == "answer":
        return json.dumps({"systemMessage": (
            "{}: this answer was refused {} times, it is shown with this objection open and the "
            "miss is recorded ({}, outcome answer_cap): {}".format(
                hook, ANSWER_CAP, ledger_path(), detail[:200]))}, ensure_ascii=False)
    return json.dumps({"systemMessage": (
        "{}: {} blocks in a row did not clear it, the turn ends anyway and the miss is recorded "
        "({}, outcome cap): {}".format(hook, CHAIN_CAP, ledger_path(), detail[:200]))},
        ensure_ascii=False)


def _crash_marker(hook):
    return os.path.join(state_dir(), hook + ".crashed")


def crash_command():
    if _HOME:
        fixture = os.path.join(_HOME, "autofix.py")
        return [sys.executable, fixture, "record"] if os.path.isfile(fixture) else None
    cmd = trace_settings().get("on_crash_command")
    return [config.expand(w) for w in cmd] if cmd else None


def autofix(hook, ok, detail=""):
    """Run the configured crash command, detached: the session never waits on it. Returns a
    short status for the ledger row. Nothing runs in preflight."""
    if _quiet():
        return "not run (preflight)"
    cmd = crash_command()
    if not cmd:
        return "no crash command configured"
    args = cmd + ["hook:" + hook]
    if ok:
        args.append("--ok")
    else:
        args += ["--detail", detail[-400:], "--reproduce",
                 "replay the last {} row of {} into the hook on stdin".format(hook, ledger_path())]
    try:
        subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True, close_fds=True)
        return "spawned"
    except OSError as e:
        return "spawn failed: {}".format(e)


def crashed(hook, event, kind, detail):
    """The one exit of a broken gate: ledger row, crash command, a visible systemMessage, 0.
    In preflight: the systemMessage alone and PREFLIGHT_CRASH_EXIT, so the reader tells a
    broken gate from a passing one."""
    quiet = _quiet()
    if not quiet:
        status = autofix(hook, ok=False, detail="{} {}: {}".format(hook, kind, detail))
        trace(hook, event, kind, None, detail=detail, autofix=status)
        try:
            with open(_crash_marker(hook), "w", encoding="utf-8") as fh:
                fh.write(now_iso())
        except OSError:
            pass
    where = "not recorded (a draft read)" if quiet else \
        "Recorded in {} (crash command: {})".format(ledger_path(), status)
    print(json.dumps({"systemMessage": (
        "{} {} ({}): this {} goes on UNGUARDED. {}.".format(
            hook, "crashed" if kind == "crash" else "timed out", detail[-200:],
            "turn" if event == "Stop" else "call", where))},
        ensure_ascii=False))
    sys.stdout.flush()
    return PREFLIGHT_CRASH_EXIT if quiet else 0


def recovered(hook):
    """After a clean run: if the last run crashed, record the recovery. Not in preflight."""
    if _quiet():
        return
    marker = _crash_marker(hook)
    if not os.path.exists(marker):
        return
    try:
        os.remove(marker)
    except OSError:
        return
    trace(hook, "", "recovered", None, autofix=autofix(hook, ok=True))


def run(hook, event, body, timeout_s):
    """Run `body()` (returns an exit code) under an alarm; a crash or a timeout goes through
    crashed(), a clean run through recovered(). Returns the exit code for sys.exit."""
    def on_alarm(*_):
        raise HookTimeout()

    signal.signal(signal.SIGALRM, on_alarm)
    signal.alarm(timeout_s)
    try:
        try:
            code = body()
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else 0
        signal.alarm(0)
    except HookTimeout:
        return crashed(hook, event, "timeout", "no decision after {}s".format(timeout_s))
    except Exception as e:  # noqa: BLE001  every error is reported, none is swallowed
        signal.alarm(0)
        tail = "".join(traceback.format_exception(type(e), e, e.__traceback__))[-DETAIL_MAX:]
        return crashed(hook, event, "crash", tail)
    recovered(hook)
    return code or 0


def read_payload():
    """stdin as a JSON object. Anything else raises, and run() reports it as a crash."""
    raw = sys.stdin.read()
    payload = json.loads(raw or "{}")
    if not isinstance(payload, dict):
        raise ValueError("hook payload is not a JSON object: {!r}".format(raw[:120]))
    return remember(payload)


def main(argv=None):
    argv = configure(list(sys.argv[1:] if argv is None else argv))  # --home out first
    session = ""
    if "--session" in argv:  # --session out before the positionals are read
        i = argv.index("--session")
        session = argv[i + 1] if i + 1 < len(argv) else ""
        del argv[i:i + 2]
    if len(argv) >= 4 and argv[0] == "witness":
        witness(argv[1], argv[2], argv[3], {"session_id": session})
        return 0
    sys.stderr.write("usage: trace.py witness DOOR EVENT REASON_CLASS [--session ID] "
                     "[--home DIR]\n")
    return 64


if __name__ == "__main__":
    sys.exit(main())
