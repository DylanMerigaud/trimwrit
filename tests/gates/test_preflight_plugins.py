"""A plugin gate read on a draft ("preflight": true in the payload) keeps no state.

Each case first runs the gate for real on a refused text, so the home folder holds the state
the gate keeps (chain counts, refusal rows, a stall, a prime file), then runs the preflight
payload with a text that trips the gate and one that passes: every file of the folder, the
state directory included, stays byte-identical, and the verdict is the usual one."""
import json
import os

import pytest

from gates._hook import run_py

EM = chr(0x2014)

BARE_ID = ("**BLOQUE**\n\n| Item | Cause | Unblocks |\n|---|---|---|\n"
           "| intake-068: lab field test (bet labwatch), 38/60 sent | Mailbox cap limits "
           "sending to 8 a day | 09-04 |\n"
           "| dig-0003: dig on cockpit rows that never log | Waiting for your verdict | No date |")
FORM = ("**A toi de decider :** c'est ton nom, ton email et ton telephone qui partent chez un "
        "vendeur, et il s'en servira pour te demarcher.\n\n"
        "- **Option 1 (reco) :** tu remplis les 4 champs toi-meme dans l'onglet ouvert, puis tu "
        "m'ecris \"go\". J'enchaine jusqu'au recapitulatif et je m'arrete avant de payer.\n"
        "- **Option 2 :** tu me dis de les remplir avec ton email et ton numero.")
RULE_BAD = ("Wrote the standing order down: from now on, a behavioural rule ships with the code "
            "that holds it, in the same commit as its text. Landed in STANDING-ORDERS.md and in "
            "CLAUDE.md. Nothing for you.")
FINE = "Done. Three rows merged, nothing else pending."


def user_prompt(session, text):
    return {"hook_event_name": "UserPromptSubmit", "session_id": session, "prompt": text}


def monitor_rows():
    """A turn whose watcher gesture (a Monitor call) answers a stall the user noticed."""
    return [{"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "m1", "name": "Monitor", "input": {}}]}}]


# name, script, setup prompt (script arg, payload) or None, trip text, passing text, rows added
# to the passing transcript before its final text
CASES = [
    ("bare-id-gate", "bare_id_gate.py", None, BARE_ID, FINE, []),
    ("choice-gate", "choice_gate.py",
     ("--prompt", user_prompt(
         "s", "combien ca me fait perdre de faire le max max de courses pour ce samedi 21 ? "
              "Remove champomy, hedgehog Bloc de foie gras de canard Mets des Rois => pas "
              "autre que boite? frais? panetonne jai dit cosco")),
     "Liste :\n- Champomy, 6 bouteilles, 11,94 EUR\n- Coca-Cola 2 L x4",
     "Fait. Champomy retire, 0 EUR.\n- Panettone : Costco\n- Coca-Cola 2 L x4", []),
    ("claim-gate", "claim_gate.py", None, "Done. I pushed the branch to main and the tests pass.",
     "Nothing is pushed or run yet.", []),
    ("handback-gate", "handback_gate.py", None, FORM, FINE, []),
    ("no-em-dash", "no_em_dash.py", None, "No news " + EM + " pausing here.", FINE, []),
    ("promise-gate", "promise_gate.py", ("--prompt", user_prompt("s", "ca avance pas")),
     FINE, FINE, monitor_rows()),
    ("rule-gate", "rule_gate.py", None, RULE_BAD, FINE, []),
]


def write_transcript(path, final_text, extra):
    out = [{"type": "user", "message": {"content": "go"}}] + extra + [
        {"type": "assistant", "message": {"content": [{"type": "text", "text": final_text}]}}]
    path.write_text("".join(json.dumps(r) + "\n" for r in out), encoding="utf-8")
    return str(path)


def snapshot(folder):
    """Every file under folder: its relative path and its bytes."""
    found = {}
    for here, _dirs, files in os.walk(str(folder)):
        for name in files:
            full = os.path.join(here, name)
            with open(full, "rb") as fh:
                found[os.path.relpath(full, str(folder))] = fh.read()
    return found


def stop_payload(transcript, text, preflight=False):
    p = {"hook_event_name": "Stop", "session_id": "s", "stop_hook_active": False,
         "transcript_path": transcript, "last_assistant_message": text}
    if preflight:
        p["preflight"] = True
    return p


def refuses(r):
    if r.returncode == 2:
        return bool(r.stderr.strip())
    return r.returncode == 0 and r.stdout.strip() != "" and \
        json.loads(r.stdout).get("decision") == "block"


@pytest.mark.parametrize("name,script,setup,trip,fine,extra", CASES, ids=[c[0] for c in CASES])
def test_no_plugin_gate_writes_in_preflight(tmp_path, name, script, setup, trip, fine, extra):
    home = tmp_path / "home"
    home.mkdir()
    work = tmp_path / "work"
    work.mkdir()
    if setup:
        arg, payload = setup
        assert run_py(name, script, payload, home, arg).returncode == 0
    tripped = write_transcript(work / "trip.jsonl", trip, [])
    real = run_py(name, script, stop_payload(tripped, trip), home)
    assert refuses(real), (real.returncode, real.stdout, real.stderr)
    before = snapshot(home)
    assert before, "the real pass left no state, the test would prove nothing"

    for text, rows_before, want in ((trip, [], True), (fine, extra, False)):
        transcript = write_transcript(work / "draft.jsonl", text, rows_before)
        got = run_py(name, script, stop_payload(transcript, text, preflight=True), home)
        assert refuses(got) is want, (name, text[:40], got.returncode, got.stdout, got.stderr)
        assert snapshot(home) == before, name
