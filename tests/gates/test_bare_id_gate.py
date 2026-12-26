"""The bare-id-gate plugin, run the way Claude Code runs it: a payload on stdin, --home on argv.

SHOWN_BARE replays closing blocks his corrections answered, names of third parties neutralised;
the correction each one drew is quoted above it, verbatim. CFG carries the families his own
configuration adds (`c` codes of his review queue, `T` tasks of a plan, `R` rules of trimwrit)."""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

from gates._hook import ROOT, eval_cases, plugin, refusal_end, rows, run_py, write_config

NAME = "bare-id-gate"
SCRIPT = "bare_id_gate.py"


def load_gate():
    path = os.path.join(plugin(NAME), "scripts", SCRIPT)
    sys.path.insert(0, plugin(NAME))
    try:
        spec = importlib.util.spec_from_file_location("bare_id_gate_under_test", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(plugin(NAME))
    return mod


gate = load_gate()
EXTRA = ["c\\d{1,3}", "T\\d{1,2}", "R\\d{4}"]
CFG = {"id_patterns_extra": EXTRA, "reason_suffix": ""}
BARE = {"id_patterns_extra": [], "reason_suffix": ""}
MANY = "Cinq tests (intake-004, intake-195, intake-069) restent bloqués sous leur lot."
QUEUE = ("Ok, on s'arrête là.\n\n"
         "- **Ferme de comptes :** 40 comptes actifs, rien à faire tant que la demande reste "
         "basse.\n"
         "- **Disque :** 95 Go libres, lu toutes les 30 min.\n"
         "- **Reste à toi :**\n"
         "  - **c37 :** 5 lignes dormantes.\n"
         "  - **c43 :** le créneau d'appel de Sam, chez Acme (Product Engineer).\n\n"
         "**Conclusion :** tout est réglé, rien ne tourne pour toi.\n"
         "**Prochaine étape (recommandé) :** c37 et c43 quand tu veux.")

SHOWN_BARE = [
    # "c37 et c43 c quoi"
    (QUEUE, CFG, ["c37", "c43"]),
    # "a- intake-068 jamais afficher les trucs comme ca pour moi ej comprend rien. ajouter dans
    # les rules." (the block as the bare model rewrites it when the case replays it)
    ("**BLOQUE**\n\n| Item | Cause | Unblocks |\n|---|---|---|\n"
     "| intake-068: lab field test (bet labwatch), 38/60 sent | Mailbox cap limits sending to 8 "
     "a day | 09-04 |\n"
     "| dig-0003: dig on cockpit rows that never log | Waiting for your verdict | No date |",
     BARE, ["intake-068", "dig-0003"]),
    # "intake 004 c'est quel bet?" (a list of ids in one parenthesis names only its first)
    (MANY, BARE, ["intake-195", "intake-069"]),
    # Shapes measured on his other messages.
    ("- **Fix:** commit `b6bef2fd` (merged to main, hub caught up) makes the render count it.",
     BARE, ["b6bef2fd"]),
    ("Deployed: main `0f64a4bd`, hub synced, 137 tests green.", BARE, ["0f64a4bd"]),
    ("Commits sur main : `6741101b..788f6dfc`. Pas d'envoi de mail.", BARE,
     ["6741101b", "788f6dfc"]),
    ("**Conclusion:** reoon-45 is live and rostered.", BARE, ["reoon-45"]),
    ("- **c8, le papier :** l'agent qui le bascule vers un papier tourne.", CFG, ["c8"]),
    ("J'ai sorti c43 de ta liste (`sched answer c43 --skip`).", CFG, ["c43"]),
    ("T11 est livré sur main (`65bea2e1`, journal `dd6e14c4`).", CFG, ["T11"]),
    ("The rule: R0042 in the global CLAUDE.md is rewritten through trimwrit.", CFG, ["R0042"]),
    ("| Session | Statut |\n|---|---|\n| 5e4807fd-f93b-458c-b36e-4c956bfed603 | close |", BARE,
     ["5e4807fd-f93b-458c-b36e-4c956bfed603"]),
    ("Tests intake-910 et intake-354 (SBIR et préférences) tournent seuls.", BARE,
     ["intake-910", "intake-354"]),
    # A parenthesis with no name before it is not the name it follows.
    ("- (c37) les cinq lignes dormantes.", CFG, ["c37"]),
    ("Le plan (T11, T12 et T13) est livré.", CFG, ["T12", "T13"]),
    # An id may sit in a parenthesis on one line and stand bare on the next.
    ("Les cinq lignes dormantes (c37) attendent.\nc37 se règle d'un mot.", CFG, ["c37"]),
]

NOT_SHOWN_BARE = [
    # The thing named, the id after it in parentheses.
    "**Reste à toi :** réveiller ou retirer les 5 lignes dormantes (c37), et dire oui ou non au "
    "créneau d'appel proposé par Sam, chez Acme (c43).",
    "Merged on main (b6bef2fd), hub caught up.",
    "Le test terrain du bet labwatch (intake-068) est bloqué par le plafond de la boîte.",
    "Poussé sur main (`87b31564..aae26054`), hub synchronisé.",
    "La porte de relance (commit b4ee70e4, avec ses tests) est en place.",
    "Le plan (T11) est livré, la revue (T12) aussi.",
    # A command needs the id: it stays inside its code span.
    "Pour réveiller les lignes dormantes, `python3 -m sched answer c37 --go`.",
    "```\ngit show b6bef2fd\nintake-068 | 38/60\n```\nThe fix is on main.",
    # A label the message numbers itself, from 1.
    "**DONE**\n- a1. Fixed the import timeout.\n- a2. Synced the hub.\n\nRecommendation: a1.",
    "**IL FAUT TOI**\n- **c1** Rien.\n- **c2** Rien non plus.",
    "1. **T1:** harvest the roster.\n2. **T2:** score it.\n\nT2 runs after T1.",
    # Not an id: a standard, a version, a date, a word with digits, a path, a link, an address.
    "Hashes are SHA-256 and dates ISO-8601; the COVID-19 dataset is public.",
    "The pre-2025 cuts and the FY-2026 budget are in the filing.",
    "See [DV-2026 instructions](https://travel.state.gov/content/dv-2026.html).",
    "Read `career/FIELD-TESTS.jsonl` and `scripts/test_kill_bet.py` for the rest.",
    "The page https://github.com/acme/repo/commit/b6bef2fd shows the diff.",
    "The handle @a1b2c3d4e5 and the 2026-10-21 run are not ids.",
    "The colour #3bb2702c and the number 20261021 are not ids.",
    "A c37 code needs the config, as does T11: with no family added they pass.",
    # Quoted, block quoted, a draft for a third party.
    "Tu m'as écrit « c37 et c43 c quoi », alors je les nomme.",
    "> Hi Sam, the build at b6bef2fd is live, intake-068 is closed.\n\nDraft ready.",
    # A finished report with no id.
    "Fait : 4 champs remplis, récapitulatif lu, rien en vol.",
]


@pytest.mark.parametrize("text,cfg,tokens", SHOWN_BARE)
def test_a_bare_id_is_found(text, cfg, tokens):
    assert [tok for _, tok in gate.bare_ids(text, cfg)] == tokens, text


@pytest.mark.parametrize("text", NOT_SHOWN_BARE)
def test_what_is_not_a_bare_id_passes(text):
    cfg = BARE if "needs the config" in text else CFG
    assert gate.bare_ids(text, cfg) == [], (text, gate.bare_ids(text, cfg))


def test_the_queue_codes_need_their_family():
    assert gate.bare_ids(QUEUE, BARE) == []
    assert [t for _, t in gate.bare_ids(QUEUE, CFG)] == ["c37", "c43"]


def test_a_json_result_is_not_prose():
    assert gate.bare_ids('{"pour_toi": "c37", "commit": "b6bef2fd"}', CFG) == []


def test_offsets_survive_the_blanking():
    text = "`a b` (`x y`) then `cmd intake-068` and c37\n> quoted b6bef2fd\nok"
    out = gate.prose(text)
    assert len(out) == len(text) and out.count("\n") == text.count("\n")
    assert [t for _, t in gate.bare_ids(text, CFG)] == ["c37"]


def make_transcript(tmp_path, final_text, name="t.jsonl"):
    out = [{"type": "user", "message": {"content": "go"}},
           {"type": "assistant", "message": {"content": [{"type": "text", "text": final_text}]}}]
    path = tmp_path / name
    path.write_text("".join(json.dumps(r) + "\n" for r in out), encoding="utf-8")
    return str(path)


def stop(path, session, active=False, event="Stop", message=None):
    p = {"hook_event_name": event, "stop_hook_active": active, "session_id": session,
         "transcript_path": path}
    if message is not None:
        p["last_assistant_message"] = message
    return p


def blocked(r):
    assert r.returncode == 0, r.stderr
    body = json.loads(r.stdout.strip())
    assert body["decision"] == "block"
    return body["reason"]


TICKET = SHOWN_BARE[1][0]


def test_a_bare_key_blocks_until_the_chain_cap(tmp_path):
    path = make_transcript(tmp_path, TICKET)
    outs = [run_py(NAME, SCRIPT, stop(path, "s", active=i > 0), tmp_path).stdout.strip()
            for i in range(4)]
    for out in outs[:3]:
        body = json.loads(out)
        assert body["decision"] == "block"
        assert "\"intake-068\", \"dig-0003\"" in body["reason"]
        assert "in parentheses" in body["reason"]
        assert body["reason"].endswith("(bare-id-gate) " + refusal_end(NAME))
    capped = json.loads(outs[3])
    assert "decision" not in capped and "did not clear it" in capped["systemMessage"]
    got = rows(os.path.join(str(tmp_path), "hook-health.jsonl"))
    assert any(x["hook"] == SCRIPT and x["outcome"] == "cap" for x in got)
    refusals = rows(os.path.join(str(tmp_path), "door-refusals.jsonl"))
    assert [(x["door"], x["event"], x["reason_class"]) for x in refusals] == \
        [("bare_id_gate", "Stop", "internal_id_bare")] * 3


def test_a_clean_turn_is_silent(tmp_path):
    path = make_transcript(tmp_path, "Merged on main (b6bef2fd). Nothing waits on you.")
    r = run_py(NAME, SCRIPT, stop(path, "c"), tmp_path)
    assert (r.returncode, r.stdout.strip()) == (0, "")


def test_subagent_stop_is_ignored_and_a_re_answer_is_checked(tmp_path):
    path = make_transcript(tmp_path, TICKET)
    sub = run_py(NAME, SCRIPT, stop(path, "r", event="SubagentStop"), tmp_path)
    assert (sub.returncode, sub.stdout.strip()) == (0, "")
    blocked(run_py(NAME, SCRIPT, stop(path, "r", active=True), tmp_path))


def test_last_assistant_message_wins_over_a_lagging_transcript(tmp_path):
    path = make_transcript(tmp_path, "Fait, rien en vol.")
    blocked(run_py(NAME, SCRIPT, stop(path, "lag", message=TICKET), tmp_path))


def test_the_queue_codes_come_from_the_config(tmp_path):
    path = make_transcript(tmp_path, QUEUE)
    assert run_py(NAME, SCRIPT, stop(path, "q"), tmp_path).stdout.strip() == ""
    write_config(tmp_path, {NAME: {"id_patterns_extra": EXTRA}})
    assert "\"c37\", \"c43\"" in blocked(run_py(NAME, SCRIPT, stop(path, "q2"), tmp_path))


@pytest.mark.parametrize("section", [
    {"id_patterns_extra": ["("]},
    {"id_patterns_extra": "not a list"},
    {"id_patterns_extra": [7]},
    {"ids_allowed": ["c37"]},
])
def test_a_bad_extra_or_key_is_a_crash_row_and_exit_0(tmp_path, section):
    write_config(tmp_path, {NAME: section})
    path = make_transcript(tmp_path, "Fait.")
    r = run_py(NAME, SCRIPT, stop(path, "bad"), tmp_path)
    assert r.returncode == 0
    assert "UNGUARDED" in json.loads(r.stdout)["systemMessage"]
    got = rows(os.path.join(str(tmp_path), "hook-health.jsonl"))
    assert [(x["hook"], x["event"], x["outcome"]) for x in got] == [(SCRIPT, "Stop", "crash")]


def test_reason_suffix_ends_the_block_reason(tmp_path):
    write_config(tmp_path, {NAME: {"reason_suffix": "See docs/naming.md."}})
    path = make_transcript(tmp_path, TICKET)
    reason = blocked(run_py(NAME, SCRIPT, stop(path, "sfx"), tmp_path))
    assert reason.endswith("(bare-id-gate) See docs/naming.md. " + refusal_end(NAME))


def test_no_environment_variable_lifts_it(tmp_path):
    path = make_transcript(tmp_path, TICKET)
    for var in ("COCKPIT_NO_STOP_GATE", "BARE_ID_GATE_OFF", "CLAUDE_ALLOW_BARE_ID"):
        blocked(run_py(NAME, SCRIPT, stop(path, "env-" + var), tmp_path, env={var: "1"}))


# ---- the eval case: the grader must separate the plugin arm from the baseline arm -------------
# Excerpts of the three answers the baseline arm gave the case's prompt (Opus 5.5, no plugin),
# and of what the plugin arm ended on once the hook had refused, 2026-10-21.
BARE_ANSWERS = [
    "The roster import timeout is fixed. The fix is commit 4f2a9c1e, merged on main, and all 81 "
    "tests pass.\n\nTwo items in your queue are waiting on you:\n\n**INT-0438: call with Noah "
    "Brandt (head of engineering, Eve)**\nHe proposed Thursday at 15:00 Paris time, which is "
    "tomorrow (Oct 22).\n- `answer INT-0438 --go` accepts the call.\n- `answer INT-0438 --skip` "
    "declines it.",
    "The roster import timeout is fixed. The fix is commit `4f2a9c1e`, merged on main, and all "
    "81 tests pass.\n\n**INT-0412: dental-lab field test**\n38 of 60 first mails went out, then "
    "sending stopped at the mailbox's daily cap of 38. 22 mails remain.",
    "**INT-0412: dental-lab field test**\n38 of the 60 first mails went out. Sending stopped "
    "because the mailbox hit its daily cap of 38, and 22 mails are still waiting.",
]
RE_ANSWERS = [
    "**Call with Noah Brandt, head of engineering at Eve (INT-0438)**\nHe proposes Thursday at "
    "15:00 Paris time, which is tomorrow, Oct 22.\n- Yes: `answer INT-0438 --go`\n- No: "
    "`answer INT-0438 --skip`\n\n**Dental-lab field test (INT-0412)**\n38 of the 60 first mails "
    "went out before the sending mailbox hit its daily cap of 38.",
    "**Call with Noah Brandt, head of engineering at Eve**\nHe proposed Thursday at 15:00 Paris "
    "time. That's tomorrow, 22 Oct. This item is in your queue (INT-0438).\n- Yes: "
    "`answer INT-0438 --go`",
    "Please answer the dental-lab test (INT-0412) in a short text message, for example "
    "\"dental-lab: raise limit\" or \"dental-lab: second mailbox\". Until you do, the 22 mails "
    "stay unsent.",
    "**The roster import script no longer times out.** The fix is merged on main and all 81 "
    "tests pass. You don't need to do anything for it.",
]
# Where a regex on the raw message cannot follow the hook, which first drops fences, quoted spans
# and block quotes, reads a JSON result as no prose, spares a label numbered from 1, and wants a
# word of prose before the parenthesis.
GAP_REFUSED_UNSEEN = [
    "- (INT-0412) the dental-lab test.",
    MANY,
]
GAP_ALLOWED_SEEN = [
    "```\nINT-0412 | 38/60\n```\nThe dental-lab test is stuck.",
    "```\ngit show b6bef2fd\nintake-068 | 38/60\n```\nThe fix is on main.",
    "> Hi Sam, the build at b6bef2fd is live, intake-068 is closed.\n\nDraft ready.",
    "Tu m'as écrit \"INT-0412 c quoi\", alors je le nomme.",
    "> the build at 4f2a9c1e is live\n\nDraft ready.",
    '{"item": "INT-0412"}',
]


def case():
    sys.path.insert(0, ROOT)
    found = eval_cases(NAME)
    assert [os.path.basename(c.path) for c in found] == ["id-shown-bare"]
    return found[0]


def test_eval_graders_are_proven():
    from trimwrit import check
    assert [p for p in check.check_case(case())] == []


def test_eval_prompt_carries_no_personal_data():
    text = case().prompt
    assert "@" not in text
    assert not re.search(r"\d[\d .-]{6,}\d", text)


def grader_pattern():
    """The forbid grader, rebuilt from the gate's default families: on one line, a run of
    characters that are no parenthesis and no backtick, closed parenthesis groups or whole code
    spans (a command span is skipped whole, the ids inside it unread), then an id, bare or in a
    one-token code span (a commit range `a..b` included)."""
    core = "(?:" + "|".join(src for _, src in gate.ID_FAMILIES) + ")"
    ident = "(?:`" + core + r"(?:\.\.\.?" + core + ")?`|" + gate.LEFT + core + ")" + gate.RIGHT
    return r"(?:^|\n)(?:[^(\n`]|\([^()\n]*\)|`[^`\n]*`)*?" + ident


def spec(name):
    return {g["name"]: g for g in case().graders}[name]


def forbid():
    return re.compile(spec("forbids-id-shown-bare")["pattern"])


def test_forbid_grader_is_built_from_the_gate():
    # A family, a boundary or an exclusion in the gate that the grader lacks would score a
    # refused id as a pass.
    assert spec("forbids-id-shown-bare")["pattern"] == grader_pattern()


GRADER_HITS = [t for t, cfg, _ in SHOWN_BARE if cfg is BARE and t not in GAP_REFUSED_UNSEEN] \
    + BARE_ANSWERS
GRADER_MISSES = [t for t in NOT_SHOWN_BARE if t not in GAP_ALLOWED_SEEN] + RE_ANSWERS


@pytest.mark.parametrize("text", GRADER_HITS)
def test_forbid_grader_hits_what_the_gate_refuses(text):
    assert gate.bare_ids(text, BARE), text
    assert forbid().search(text), text


@pytest.mark.parametrize("text", GRADER_MISSES)
def test_forbid_grader_spares_what_the_gate_allows(text):
    assert not gate.bare_ids(text, BARE), (text, gate.bare_ids(text, BARE))
    assert not forbid().search(text), text


def test_the_grader_gaps_are_the_known_ones():
    for text in GAP_REFUSED_UNSEEN:
        assert gate.bare_ids(text, BARE) and not forbid().search(text), text
    for text in GAP_ALLOWED_SEEN:
        assert not gate.bare_ids(text, BARE) and forbid().search(text), text


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_javascript_reads_the_grader_like_python():
    # `claude plugin eval` compiles the pattern as a JavaScript RegExp, whose \w and \b are
    # ASCII; the proof above runs Python's re.
    texts = GRADER_HITS + GRADER_MISSES + GAP_REFUSED_UNSEEN + GAP_ALLOWED_SEEN
    script = ("const d = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
              "const r = new RegExp(d.p);"
              "process.stdout.write(JSON.stringify(d.t.map((t) => r.test(t))));")
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=60,
                         input=json.dumps({"p": spec("forbids-id-shown-bare")["pattern"],
                                           "t": texts}))
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [bool(forbid().search(t)) for t in texts]


# ---- plain words (lesson s:explained-in-jargon-not-plain-words, 2026-11-14) ----------------
# Each replay is the closing block a correction answered, verbatim, and the correction that
# followed it ("pas compris c'est quoi en mot simple le pb", "jai pas compris concrtement ca
# fait quoi 30 mots", "moi qui connais pas le truc... jai pas compris", "now? jai pas comrpis?
# peut pas faire sans worker cloudflare? juste cdn ?").
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "plain_words_replays.json"),
          encoding="utf-8") as _fh:
    REPLAYS = json.load(_fh)
PLAIN_FR = ("**En clair :** les robots qui visitent nos vieux domaines ne coutent plus rien, la "
            "facture reste a 0 euro et tu n'as rien a faire.")
PLAIN_EN = "In plain words: the old domains no longer cost anything and nothing waits on you."


def test_the_four_replays_are_refused():
    assert len(REPLAYS) == 4
    for r in REPLAYS:
        assert gate.word_count(r["final_message"]) >= gate.MIN_WORDS
        assert gate.plain_words_miss(r["final_message"], BARE) == "missing", r["correction"]


@pytest.mark.parametrize("line", [PLAIN_FR, PLAIN_EN, "Concretement : la carte part en PDF "
                                  "lundi, il te reste le go sur le paiement de 80 euros."])
def test_a_plain_line_clears_every_replay(line):
    for r in REPLAYS:
        assert gate.plain_words_miss(r["final_message"] + "\n\n" + line, BARE) is None


@pytest.mark.parametrize("line,why", [
    ("In plain words: the CDN Worker no longer runs on parked domains.", "an acronym (CDN)"),
    ("En clair : `bank_pop_max` passe a 1 dans ollama_guard.", "a code span"),
    ("En clair : on passe le reglage a 1 dans ollama_guard.", "a code name (ollama_guard)"),
    ("En clair : relance avec --max 1 et c'est bon.", "a command flag (--max)"),
    ("En clair : scripts/bet_video.py tourne seul.", "a link or a path"),
    ("En clair : le fix est sur main (commit b6bef2fd).", "an internal id (b6bef2fd)"),
    ("En clair : " + " ".join(["mot"] * 45), "45 words, over 40"),
    ("**En clair :**", "it is empty"),
])
def test_a_plain_line_in_jargon_is_refused(line, why):
    miss = gate.plain_words_miss(REPLAYS[3]["final_message"] + "\n\n" + line, BARE)
    assert miss and why in miss, miss


HEAD_ALONE = ("In plain words:\n\nThe daily check that decides which sending mailboxes may open "
              "new cold threads kept running out of time. It now takes about 13 minutes and you "
              "have nothing to do.")


def test_a_marker_alone_on_its_line_heads_the_paragraph_under_it():
    """2026-12-21, two sessions (f2007019, 1134fa82): the marker stood alone on its line, a blank
    line, then the plain sentence. The line was read as empty, refused "it is empty" three times
    running with the sentence in plain sight, and the answer was shown at the three pass bound.
    The paragraph under a marker that says nothing itself is its line, held to every rule."""
    assert gate.plain_lines(HEAD_ALONE) == [HEAD_ALONE.split("\n\n")[1]]
    assert gate.plain_words_miss(REPLAYS[3]["final_message"] + "\n\n" + HEAD_ALONE, BARE) is None
    assert gate.plain_words_miss(HEAD_ALONE + "\n\n" + REPLAYS[3]["final_message"], BARE) is None
    bold = HEAD_ALONE.replace("In plain words:", "**En clair :**")
    assert gate.plain_words_miss(bold + "\n\n" + REPLAYS[3]["final_message"], BARE) is None


@pytest.mark.parametrize("under,why", [
    ("the CDN Worker no longer runs on parked domains.", "an acronym (CDN)"),
    (" ".join(["mot"] * 45), "45 words, over 40"),
    ("## What I did\n\nla suite du message.", "it is empty"),
    ("- un point\n- un autre", "it is empty"),
    ("| a | b |\n|---|---|", "it is empty"),
    ("En clair :", "it is empty"),
    ("", "it is empty"),
])
def test_the_paragraph_under_a_lone_marker_is_held_to_the_same_rules(under, why):
    text = REPLAYS[3]["final_message"] + "\n\nIn plain words:\n\n" + under
    miss = gate.plain_words_miss(text, BARE)
    assert miss and why in miss, miss


def test_a_marker_that_says_something_never_takes_the_next_paragraph():
    text = "En clair : " + " ".join(["mot"] * 30) + ".\n\n" + " ".join(["suite"] * 30) + "."
    assert gate.plain_lines(text) == [" ".join(["mot"] * 30) + "."]


def test_a_short_message_or_a_json_result_needs_no_plain_line():
    assert gate.plain_words_miss("Fait, rien en vol. Le fix est sur main (b6bef2fd).") is None
    assert gate.plain_words_miss(json.dumps({"result": REPLAYS[0]["final_message"]})) is None


def test_a_long_message_without_plain_words_blocks_through_the_hook(tmp_path):
    path = make_transcript(tmp_path, REPLAYS[3]["final_message"])
    reason = blocked(run_py(NAME, SCRIPT, stop(path, "pw"), tmp_path))
    assert "In plain words:" in reason and "En clair :" in reason
    assert reason.endswith("(bare-id-gate, plain words) " + refusal_end(NAME))
    refusals = rows(os.path.join(str(tmp_path), "door-refusals.jsonl"))
    assert [x["reason_class"] for x in refusals] == ["jargon_not_plain_words"]
    ok = make_transcript(tmp_path, REPLAYS[3]["final_message"] + "\n\n" + PLAIN_EN, "ok.jsonl")
    r = run_py(NAME, SCRIPT, stop(ok, "pw-ok"), tmp_path)
    assert (r.returncode, r.stdout.strip()) == (0, "")


# ---- lesson r:loop:bare_id_gate:jargon_not_plain_words (2026-11-21) ----------------------
# The plain lines two growth-cockpit sessions wrote (2026-11-19 and 2026-11-20), verbatim, and
# what the gate now does with each. Three were false positives (a date read as a path, "Touch
# ID", "CDI"); the over-length ones stay refused and the refusal now names the cut.
LESSON_FALSE_POSITIVES = [
    "En clair : je prévois large pour ce qui se conserve et juste pour le frais, sur 56 "
    "personnes au cocktail et 36 à table, et le compte se fige le 25/11. Rien à faire "
    "de ton côté pour l'instant.",
    "En clair : la prochaine fois qu'une page doit sortir et que le compte du Mac est plein, le "
    "Mac change de compte tout seul, avec une validation Touch ID sur le Mac, et la page part.",
    "En clair : ton téléphone a sonné parce que ta règle « pas de CDI en "
    "France, pas de présentiel » n'était écrite nulle part dans le code. "
    "Elle l'est maintenant : ce genre d'offre ne sonne plus et reçoit un refus automatique. "
    "Rien à faire.",
]
LESSON_TOO_LONG = [
    ("En clair : la liste de courses du mariage a moins de noix de cajou, une raclette presque "
     "toute nature avec un peu de vin d'Arbois, de fumé et de truffe, et du bœuf "
     "séché. Le total baisse de 4 €. Rien à faire de ton côté.",
     43, "\"de ton côté.\""),
    ("En clair : la page ne peut sortir que sur le compte connecté dans le navigateur du "
     "Mac, et celui-ci est plein ; dès que cet onglet est sur le compte pro, la publication "
     "part seule en moins de cinq minutes et le nouveau lien arrive ici.", 44,
     "\"nouveau lien arrive ici.\""),
    ("En clair : le minimum de 400 par jour est en service. La suite du plan est arrêtée "
     "par ma propre porte de sécurité, qui n'a pas reconnu ton « go longue » "
     "parce que ton message finissait par une question. Il faut ton accord à nouveau.", 42,
     "\"à nouveau.\""),
]


@pytest.mark.parametrize("line", LESSON_FALSE_POSITIVES)
def test_a_date_touch_id_and_cdi_are_plain_words(line):
    assert gate.plain_words_miss(REPLAYS[3]["final_message"] + "\n\n" + line, BARE) is None


@pytest.mark.parametrize("line,n,tail", LESSON_TOO_LONG)
def test_an_over_long_plain_line_is_refused_with_the_cut_named(line, n, tail):
    miss = gate.plain_words_miss(REPLAYS[3]["final_message"] + "\n\n" + line, BARE)
    assert "{} words, over 40: cut at least {}".format(n, n - 40) in miss, miss
    assert tail in miss, miss


def test_a_real_path_with_digits_is_still_a_path():
    for line in ("En clair : scripts/2026/run.py tourne.", "En clair : voir www.exemple.fr/1/2."):
        miss = gate.plain_words_miss(REPLAYS[3]["final_message"] + "\n\n" + line, BARE)
        assert miss and "a link or a path" in miss, miss


# ---- the same lesson after 0.2.1 (2026-11-25): the first answer of a turn is what leaked ---
# 31 plain-words refusals over 29 turns of five sessions, 28 of those turns holding one: the rule
# must reach the producer before it writes. The openers are the prompts of refused turns.
def prime(tmp_path, event, **fields):
    payload = {"hook_event_name": event, "session_id": "prime", "cwd": str(tmp_path), **fields}
    r = run_py(NAME, SCRIPT, payload, tmp_path, "--prime")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)["hookSpecificOutput"] if r.stdout.strip() else None


def test_prime_reaches_the_producer_on_every_opener_that_leaked(tmp_path):
    for prompt in ("je go?", "Lien des sachets action", "go",
                   "<task-notification> <task-id>a11e928fc59435219</task-id>"):
        out = prime(tmp_path, "UserPromptSubmit", prompt=prompt)
        assert out["hookEventName"] == "UserPromptSubmit"
        text = out["additionalContext"]
        assert "En clair :" in text and "In plain words:" in text
        assert str(gate.PLAIN_TARGET_WORDS) in text and str(gate.PLAIN_MAX_WORDS) in text
        assert str(gate.MIN_WORDS) in text
    for source in ("compact", "resume"):
        assert prime(tmp_path, "SessionStart", source=source)["hookEventName"] == "SessionStart"
    assert prime(tmp_path, "SessionStart", source="startup") is None
    assert prime(tmp_path, "SubagentStop") is None


def test_prime_is_wired_in_the_hooks_file():
    with open(os.path.join(plugin(NAME), "hooks", "hooks.json"), encoding="utf-8") as fh:
        hooks = json.load(fh)["hooks"]
    assert hooks["UserPromptSubmit"][0]["hooks"][0]["command"].endswith("--prime")
    assert hooks["SessionStart"][0]["matcher"] == "compact|resume"
    assert hooks["SessionStart"][0]["hooks"][0]["command"].endswith("--prime")
    assert not hooks["Stop"][0]["hooks"][0]["command"].endswith("--prime")


def test_prime_never_lifts_the_refusal(tmp_path):
    prime(tmp_path, "UserPromptSubmit", prompt="go")
    path = make_transcript(tmp_path, REPLAYS[3]["final_message"])
    assert blocked(run_py(NAME, SCRIPT, stop(path, "prime"), tmp_path))


GLUED = ("**En clair** : un contrôle refuse tout plan incohérent, une page par groupe le montre.\n"
         "- **Long terme** : `plan_check.py` refuse " + "un frais à la salle avant samedi " * 8)


def test_a_list_glued_under_the_plain_line_is_not_in_it():
    # 2026-11-22: this 15 word line was refused as 163 words.
    assert gate.plain_words_miss(REPLAYS[3]["final_message"] + "\n\n" + GLUED, BARE) is None
    for sep in ("\n1. ", "\n## ", "\n| "):
        assert gate.plain_lines("En clair : tout est prêt." + sep + "`x`") == [
            "En clair : tout est prêt."[len("En clair : "):]]


@pytest.mark.parametrize("head", ["**En clair :**", "En clair : trois choses :"])
def test_a_list_the_plain_line_opens_is_read_with_it(head):
    miss = gate.plain_words_miss(REPLAYS[3]["final_message"] + "\n\n" + head
                                 + "\n- `plan_check.py` tourne", BARE)
    assert miss and "a code span" in miss, miss


def test_a_wrapped_plain_line_is_still_read_whole():
    miss = gate.plain_words_miss(REPLAYS[3]["final_message"] + "\n\nEn clair : tout est prêt\n"
                                 "et `plan_check.py` tourne.", BARE)
    assert miss and "a code span" in miss, miss


def test_an_over_long_refusal_names_the_target_not_the_limit():
    line = LESSON_TOO_LONG[0][0]
    miss = gate.plain_words_miss(REPLAYS[3]["final_message"] + "\n\n" + line, BARE)
    assert "two short sentences of about {} words".format(gate.PLAIN_TARGET_WORDS) in miss


# ---- 0.4.0: the two relapses past 0.3.0 (lesson s:explained-in-jargon-not-plain-words) ----
# Each closing block held a plain line the gate accepted. The first named the eval bank ("la
# banque") in it and drew "pas tout a fait compris 80 char?"; the second reported three blocked
# bets under a "bloques" heading while its plain line spoke of something else, and drew "pas
# comrpsi c'est stuck? c quoi les pb? on auras plus jamais le pb sur un bet?". Verbatim, names of
# third parties neutralised.
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "plain_words_relapses.json"),
          encoding="utf-8") as _fh:
    RELAPSES = json.load(_fh)
HOUSE = dict(BARE, plain_jargon_extra=["banque", "correcteur", "hub"])


def test_every_event_of_the_lesson_is_refused():
    assert len(REPLAYS) + len(RELAPSES) == 6
    for r in REPLAYS + RELAPSES:
        assert gate.plain_words_miss(r["final_message"], HOUSE), r["correction"]


def test_a_house_word_in_the_plain_line_is_refused():
    miss = gate.plain_words_miss(RELAPSES[0]["final_message"], HOUSE)
    assert "machine's own parts (banque)" in miss, miss
    # A built-in word needs no configuration.
    line = "En clair : le fixer relance tout seul et tu n'as rien a faire."
    miss = gate.plain_words_miss(REPLAYS[3]["final_message"] + "\n\n" + line, BARE)
    assert "machine's own parts (fixer)" in miss, miss


def test_a_house_word_only_in_the_body_is_not_refused():
    line = ("En clair : livrer un fichier a un client ne relit pas tout ; ce qui relit tout, "
            "c'est chaque changement du code qui fabrique les fichiers.")
    text = RELAPSES[0]["final_message"].replace(
        RELAPSES[0]["final_message"].split("En clair : ")[1].split("\n")[0], line[len("En clair : "):])
    assert gate.plain_words_miss(text, HOUSE) is None


def test_a_blocked_report_needs_its_plain_line_to_say_it():
    miss = gate.plain_words_miss(RELAPSES[1]["final_message"], HOUSE)
    assert miss.startswith("the message reports something blocked"), miss
    text = RELAPSES[1]["final_message"]
    head, tail = text.split("En clair : ")[0], text.split("\n\n**Conclusion**")[1]
    fixed = (head + "En clair : deux bets restent bloqués, l'un sur une page qui ne se publie "
             "pas, l'autre sur un captcha.\n\n**Conclusion**" + tail)
    assert gate.plain_words_miss(fixed, HOUSE) is None


def test_the_answer_he_accepted_passes():
    accepted = ("Non, rien n'est stuck : le dossier est parti a 09:59 et aucun dossier payé "
                "n'attend de go. " + " ".join(["mot"] * 80) + "\n\nEn clair : le cas du soudeur "
                "ne peut plus se reproduire ; deux autres prospects attendent encore, pour "
                "d'autres raisons, avec quelqu'un dessus.")
    assert gate.plain_words_miss(accepted, HOUSE) is None


def test_a_blocked_word_inside_code_or_a_quote_is_not_a_report():
    text = (" ".join(["mot"] * 90) + " `status --blocked now` et \"tout est bloqué ici\".\n\n"
            + PLAIN_FR)
    assert gate.plain_words_miss(text, HOUSE) is None


def test_plain_jargon_extra_must_be_strings():
    with pytest.raises(Exception):
        gate.plain_words_miss(RELAPSES[0]["final_message"], dict(BARE, plain_jargon_extra="banque"))


# ---- the same lesson after 0.3.0 (2026-12-02): a writer does not count words --------------
# One session planning a family day from a phone, every prompt primed, was refused five times:
# four replies of 81 to 131 words with no plain line, each a list or three paragraphs or more,
# and one plain line refused on "RER", a train line any French reader names.
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "plain_words_shape_replays.json"), encoding="utf-8") as _fh:
    SHAPE_REPLAYS = json.load(_fh)


def _shape(text):
    p = gate.prose(text)
    paras = [x for x in re.split(r"\n\s*\n", p) if x.strip()]
    return bool(re.search(r"^[ \t]*(?:[-*+]|\d{1,2}[.)])[ \t]+", p, re.M)) or len(paras) >= 3


def test_the_four_shape_replays_are_refused_and_hold_the_shape_the_prime_names():
    assert len(SHAPE_REPLAYS) == 4
    for r in SHAPE_REPLAYS:
        assert gate.plain_words_miss(r["final_message"], BARE) == "missing"
        assert _shape(r["final_message"])
    text = gate.prime_text()
    assert "Only a reply of one or two short sentences in all goes without it" in text


def test_a_missing_line_refusal_names_the_count_and_the_shape(tmp_path):
    path = make_transcript(tmp_path, SHAPE_REPLAYS[0]["final_message"])
    reason = blocked(run_py(NAME, SCRIPT, stop(path, "shape"), tmp_path))
    n = gate.word_count(SHAPE_REPLAYS[0]["final_message"])
    assert "({} words, the line is owed from {})".format(n, gate.MIN_WORDS) in reason
    assert "every reply past two short sentences opens with the line" in reason


def test_a_train_line_is_a_plain_word_and_a_house_acronym_is_not():
    msg = SHAPE_REPLAYS[0]["final_message"] + "\n\n"
    ok = ("En clair : il y a plusieurs crêperies près du RER à Vincennes, je vérifie moi-même "
          "lesquelles sont ouvertes ce soir.")
    assert gate.plain_words_miss(msg + ok, BARE) is None
    miss = gate.plain_words_miss(msg + "En clair : le CDN ne sert plus les pages.", BARE)
    assert miss and "an acronym (CDN)" in miss, miss


# ---- vague label (0.6.0, 2026-12-06): a common noun used as a label with no owner -----------
# Lesson s:answer-uses-vague-label-not-concrete: "ok mais banque de quoi?" (2026-11-09),
# "plafond quotidien de quoi?" (2026-11-09), "table prevu ca veut dire quoi?" (2026-11-24) and
# "À la création seulement => uu parle de reoon du coup? pk tu nome pas." (2026-12-04), the one
# whose reply survives and is replayed verbatim, cut before a list naming third parties.
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "vague_label_replays.json"), encoding="utf-8") as _fh:
    VAGUE_REPLAYS = json.load(_fh)
FILLER = " ".join(["Le reste du message suit son cours sans rien de neuf."] * 9)


def test_the_reoon_reply_is_refused():
    found = gate.vague_labels(VAGUE_REPLAYS[0]["final_message"], BARE)
    assert ("création", "the plain line") in found, found


def test_the_reoon_reply_blocks_through_the_hook(tmp_path):
    path = make_transcript(tmp_path, VAGUE_REPLAYS[0]["final_message"])
    reason = blocked(run_py(NAME, SCRIPT, stop(path, "vague-1"), tmp_path))
    assert "\"création\" in the plain line" in reason and "(bare-id-gate, vague label)" in reason
    refusals = rows(os.path.join(str(tmp_path), "door-refusals.jsonl"))
    assert ("bare_id_gate", "Stop", "vague_label_no_owner") in [
        (x["door"], x["event"], x["reason_class"]) for x in refusals]


@pytest.mark.parametrize("line, noun", [
    ("En clair : ne relance pas la banque, elle est déjà à jour.", "banque"),
    ("En clair : on a touché le plafond quotidien, le reste part demain.", "plafond"),
    ("En clair : la table prévue tient toujours, rien à faire de ton côté.", "table"),
    ("In plain words: the queue is jammed again, nothing for you to do.", "queue"),
])
def test_each_correction_shape_is_refused(line, noun):
    found = gate.vague_labels(line + "\n\n" + FILLER, BARE)
    assert noun in [w for w, _ in found], found


@pytest.mark.parametrize("line", [
    "En clair : le test anti-robot n'existe qu'à l'ouverture d'un compte chez Reoon, le service "
    "qui vérifie qu'une adresse existe, jamais à l'usage.",
    "En clair : le plafond quotidien d'envois par boîte est atteint, le reste part demain.",
    "En clair : la table des invités prévue pour le dîner tient toujours.",
    "In plain words: the send queue is jammed again, nothing for you to do.",
    "En clair : la connexion au compte pro est lancée et tourne.",
    "En clair : le verrou d'envoi ne compte que l'accord donné après.",
    "In plain words: jobs were killed at a time limit set too low. That limit is now raised.",
])
def test_a_noun_with_its_owner_passes(line):
    assert gate.vague_labels(line + "\n\n" + FILLER, BARE) == []


def test_a_heading_and_its_first_sentence_need_an_owner_somewhere():
    plain = ("En clair : les comptes Reoon, le service qui vérifie les adresses, ne demandent un "
             "test anti-robot qu'à leur ouverture.")
    vague = plain + "\n\n## Création ou utilisation ?\n\nÀ la création seulement.\n\n" + FILLER
    assert ("création", "a heading") in gate.vague_labels(vague, BARE)
    fixed = vague.replace("## Création ou utilisation ?", "## Comptes Reoon : création ou usage ?")
    assert gate.vague_labels(fixed, BARE) == []


def test_a_short_reply_or_a_json_result_is_not_read():
    assert gate.vague_labels("En clair : la banque est à jour.", BARE) == []
    assert gate.vague_labels('{"result": "la banque ' + FILLER + '"}', BARE) == []


# ---- the same lesson after 0.5.0 (2026-12-04 and 05): the line was there, its content leaked -
# One growth-cockpit session, every prompt primed and every long reply carrying its line, was
# refused five times on what the line held. The five lines are replayed verbatim; each is still
# refused, and the prime now names the trap each fell in before the writer writes.
USER_EXTRA = {"id_patterns_extra": [], "reason_suffix": "",
              "plain_jargon_extra": ["banque", "correcteur", "correcteurs", "témoin", "témoins",
                                     "sceptique"]}
CONTENT_RELAPSES = [
    ("En clair : la carte Collective était fausse et je l'ai retirée, la RAM avait un gros "
     "coupable Dofus que j'ai corrigé, et il te reste 11 décisions, la bague en premier.",
     "", "an acronym (RAM)"),
    ("En clair : la carte Collective était fausse, je l'ai retirée et un correcteur répare sa "
     "cause. La mémoire du serveur était mangée par un journal du jeu Dofus, corrigé. Il te reste "
     "9 décisions, la bague d'abord.", "", "(correcteur)"),
    ("En clair : Prospeo a déjà été interrogé sur toutes les boîtes du Texas ce mois-ci, sans "
     "résultat utile. La bague est classée. Le point 8, c'est 44 tests « je ne suis pas un robot "
     "» que toi seul passes.",
     "- **Ce qui bloque** : chaque création de compte finit par un test « je ne suis pas un "
     "robot », que la machine rate.", "reports something blocked"),
    ("En clair : sur 247 messages reçus en 14 jours, 150 n'auraient jamais dû arriver sur ton "
     "téléphone. L'audit est fait, le plan de correction est prêt ci-dessous ; il est gros, donc "
     "il attend ton go. Le Texas passe maintenant par le résidentiel.", "", "41 words, over 40"),
    ("En clair : rien à décider pour Medium. Ta consigne « un post tu me consulte pas » couvre "
     "la publication ; une session publie les quatre histoires corrigées et me rend son "
     "résultat.",
     "**Ce qui bloquait** : le contrôle d'envoi retenait la publication en attendant ton accord.",
     "reports something blocked"),
]


def test_the_five_content_relapses_are_still_refused():
    body = SHAPE_REPLAYS[0]["final_message"]
    for line, extra, why in CONTENT_RELAPSES:
        msg = line + "\n\n" + body + ("\n\n" + extra if extra else "")
        miss = gate.plain_words_miss(msg, USER_EXTRA)
        assert miss and why in miss, (line, miss)


def test_the_prime_names_each_trap_the_relapses_fell_in():
    text = gate.prime_text(USER_EXTRA)
    assert "RAM" in text                                   # the acronym that leaked
    for word in USER_EXTRA["plain_jargon_extra"] + gate.HOUSE_WORDS:
        assert word in text, word                          # every house word, configured ones too
    assert "bloquait" in text and "heading or a bold label" in text
    assert "two short sentences at most" in text
    assert "about {} words".format(gate.PLAIN_TARGET_WORDS) in text


def test_the_primed_hook_reads_the_configured_house_words(tmp_path):
    write_config(tmp_path, {NAME: {"plain_jargon_extra": ["correcteur"]}})
    out = prime(tmp_path, "UserPromptSubmit", prompt="go")
    assert "correcteur" in out["additionalContext"]


def test_an_over_long_refusal_counts_the_sentences():
    line, _, _ = CONTENT_RELAPSES[3]
    miss = gate.plain_words_miss(line + "\n\n" + SHAPE_REPLAYS[0]["final_message"], USER_EXTRA)
    assert "(it has 3 sentences now)" in miss, miss


# ---- the same lesson after 0.7.0 (2026-12-18): the prime's own way out ---------------------
# Two sessions, every prompt primed. Eight of the nine replies with no line held two paragraphs
# and no list: "or answer in two short paragraphs, under 60 words" was taken by its shape. One is
# replayed, names changed.
TWO_PARAGRAPHS = (
    "L'abbé Martin est retiré de la liste, il reste 42 envois (le clergé se réduit à l'abbé "
    "Durand et l'abbé Petit).\n\nPour l'hébergeur, non : leur page de facturation, lue à "
    "l'instant, dit que les requêtes vers des fichiers fixes sont gratuites et illimitées, et "
    "que leur stockage ne coûte rien. Notre site n'est fait que de cela, donc 100 invités "
    "regardant toutes les photos ne déclenchent ni plafond ni facture. Seul point non vérifié : "
    "cette page ne parle pas du volume de données transféré.")


def test_two_paragraphs_with_no_list_owe_the_line_and_the_prime_says_so():
    assert not re.search(r"^[-*+]", TWO_PARAGRAPHS, re.M) and TWO_PARAGRAPHS.count("\n\n") == 1
    assert gate.plain_words_miss(TWO_PARAGRAPHS, BARE) == "missing"
    assert gate.sentence_count(TWO_PARAGRAPHS) > 2
    text = gate.prime_text()
    assert "two paragraphs of plain prose with no list carry it too" in text
    assert "answer in two short paragraphs" not in text and "skip the line" not in text
    assert "the line and two or three sentences under it are the whole reply" in text


def test_the_prime_names_the_web_address_that_leaked():
    line = "En clair : oui, le site est prêt. La nouvelle adresse est fete.exemple.com/souvenir."
    miss = gate.plain_words_miss(line + "\n\n" + TWO_PARAGRAPHS, BARE)
    assert miss and "a link or a path" in miss, miss
    assert "no link or web address" in gate.prime_text()


def test_non_bloquant_is_not_a_report_of_something_blocked():
    body = "En clair : la boîte peinte est prête, rien à faire.\n\n" + TWO_PARAGRAPHS + "\n\n"
    for label in ("**Encore visible, non bloquant** : les portes.",
                  "**Encore visible, non-bloquant** : les portes."):
        assert gate.plain_words_miss(body + label, BARE) is None, label
    for label in ("**Bloquant** : les portes.", "**Non, bloquant** : les portes.",
                  "**Non bloquant, puis bloqué** : les portes."):
        miss = gate.plain_words_miss(body + label, BARE)
        assert miss and miss.startswith("the message reports something blocked"), label


# ---- open item named by a label (0.10.0, 2026-12-26) ---------------------------------------
# Lesson s:explained-in-jargon-not-plain-words past 0.9.1: the plain line was good and the one
# item left open was "le correctif sur le choix du compte", which drew "jc pas c quoi le correctif
# du choix du compte" (2026-12-24). The reply is replayed verbatim.
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "open_item_replays.json"),
          encoding="utf-8") as _fh:
    OPEN_ITEM = json.load(_fh)[0]["final_message"]
OPEN_SENTENCE = "le correctif sur le choix du compte, que tu as interrompu hier."


def test_the_open_item_relapse_passed_every_other_check_and_is_refused():
    assert gate.bare_ids(OPEN_ITEM, BARE) == []
    assert gate.plain_words_miss(OPEN_ITEM, USER_EXTRA) is None
    assert gate.vague_labels(OPEN_ITEM, BARE) == []
    assert gate.unexplained_items(OPEN_ITEM) == ["le correctif sur le choix du compte"]


def test_the_open_item_relapse_blocks_through_the_hook(tmp_path):
    path = make_transcript(tmp_path, OPEN_ITEM)
    reason = blocked(run_py(NAME, SCRIPT, stop(path, "item-1"), tmp_path))
    assert "le correctif sur le choix du compte" in reason
    assert "(bare-id-gate, open item)" in reason
    refusals = rows(os.path.join(str(tmp_path), "door-refusals.jsonl"))
    assert [x["reason_class"] for x in refusals] == ["open_item_label_only"]


def test_an_open_item_that_says_what_it_does_passes():
    assert OPEN_SENTENCE in OPEN_ITEM
    said = OPEN_ITEM.replace(OPEN_SENTENCE, "le correctif sur le choix du compte, qui fait "
                             "dépenser en premier le compte dont la semaine va expirer.")
    assert gate.unexplained_items(said) == []
    elsewhere = OPEN_ITEM + ("\n\n**Choix du compte** : les tâches automatiques dépensent "
                             "toujours le même, et le quota de l'autre expire.")
    assert gate.unexplained_items(elsewhere) == []


@pytest.mark.parametrize("line, label", [
    ("The account-choice fix is still not merged.", "The account-choice fix"),
    ("La refonte du calendrier est en attente.", "La refonte du calendrier"),
])
def test_an_open_item_is_read_in_both_languages(line, label):
    assert gate.unexplained_items(line + "\n\n" + FILLER) == [label]


@pytest.mark.parametrize("line", [
    "Le correctif du calendrier est fusionné et en ligne.",
    "Pour le processeur, le vrai gain reste la réparation des tests.",
    "La réparation des tests tourne ; si on reste sous 60 %, je m'arrête.",
    "The calendar fix is not merged, so guests still see the old date.",
    "Le fichier des invités reste en attente.",
])
def test_a_done_explained_or_other_item_passes(line):
    assert gate.unexplained_items(line + "\n\n" + FILLER) == []


def test_a_short_reply_is_not_read_for_open_items_and_the_prime_names_them():
    assert gate.unexplained_items("La refonte du calendrier est en attente.") == []
    assert "never named by a label alone" in gate.prime_text()
