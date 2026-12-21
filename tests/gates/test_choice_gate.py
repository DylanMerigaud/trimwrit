"""The choice-gate plugin, run the way Claude Code runs it: a payload on stdin, --home on argv.

The replay of lesson s:session-feedback-dropped-not-applied: every one of its eleven corrections
(verbatim below) is recorded in the session ledger and handed back after a compaction, and the
answer that dropped the choice again is refused at Stop."""
import json
import re

import pytest

from gates._hook import RESEND, eval_cases, run_py

NAME = "choice-gate"
SCRIPT = "choice_gate.py"

# The lesson's events, verbatim (growth-cockpit .trimwrit/ledger.jsonl, id: text).
EVENTS = {
    "0745": "on prefera aldi pour les bouteilles que carrefour.  riselsing + pino noir i said. "
            "peut etre 1 blanc alsace et 1 rouge. je prendrais plus de vin d'aldi , idealment "
            "tout le vin aldi ou lidl",
    "0704": "t'as update ? on a encore bcp de noix de cagout alors quej ai dit un melange de "
            "tout?\ngrimbergent tjr en unite vs grande boutaille de ambree? \nfoie gras c pour le "
            "vin d'honneur ou le repas?",
    "0698": "combien ca me fait perdre de faire le max max de courses pour ce samedi 21 ? et "
            "eviter le max de courses le vendedi prochain... du moins les aldi, lidl etc...? "
            "Remove champomy, hedgehog Bloc de foie gras de canard Mets des Rois => pas autre "
            "que boite? frais? panetonne jai dit cosco Coca-Cola, pack de 8 L en bouteilles => "
            "pas compris c 4 bouteille s de 2l? Thé glacé pêche River => iced "
            "tea. de maniere generale flag les trucs que ta prix moins bon, sous marque. "
            "Tire-bouchon limonadier => on en as donc non. jus clementine => non jus d'orange.",
    "0632": "non ca me vas pas gingy. celui que jai envoyé c pas bon?",
    "0517": "samedi 28 on avait aussi dit eglise a cote de st eugene. de austerliz on peut aller "
            "a oberkampft poser les sacs et on les reprends le soir?",
    "0343": "orchestrateur du papier => ON AVAIT PAS DIT DE LE LIMITé? kill le ptin. Ferme "
            "Apollo=> hiberne ou fou une ligne weekly qui check si new domain mais je vais pas "
            "en buy, de toute facon 0 interet.",
    "0168": "ok et quels piste d'amelioration on a ? stats des bets. stats de cold. j'ai en tete "
            "de send bientot 1 mail a chaque boite yc/sf hyper scalup,moins de 20 employés",
    "0122": "les tts doivent rester coherant en fonction de l'ennemeie, la meme voix pour le "
            "meme enemie. pour le reste des feature tu pense finir quand?",
    "0116": "il y a tjr les glitch noir, les load prennent trop de temps... tu pense que tout "
            "polish ca prend cb de temps?",
    "0097": "it's really buggy the arrows make sure to fix them like i told you before the v1 "
            "arrows erre great.",
    "0699": "Noix de cajou Alesto, 200 => ok mais il faut differentes graines (noix, noisette, "
            "noix du bresil...) ajoute lefe blanche pour papa",
}


def prompt(home, session, text):
    return run_py(NAME, SCRIPT, {"hook_event_name": "UserPromptSubmit", "session_id": session,
                                 "prompt": text}, home, "--prompt")


def session_start(home, session, source):
    return run_py(NAME, SCRIPT, {"hook_event_name": "SessionStart", "session_id": session,
                                 "source": source}, home, "--session")


def stop(home, session, message, active=False, event="Stop"):
    return run_py(NAME, SCRIPT, {"hook_event_name": event, "session_id": session,
                                 "stop_hook_active": active, "last_assistant_message": message,
                                 "transcript_path": ""}, home)


def blocked(r):
    assert r.returncode == 0, r.stderr
    body = json.loads(r.stdout.strip())
    assert body["decision"] == "block"
    assert body["reason"].endswith(RESEND)
    return body["reason"]


def passed(r):
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "", r.stdout


@pytest.mark.parametrize("cid", sorted(EVENTS))
def test_every_event_is_recorded_and_survives_a_compaction(tmp_path, cid):
    """Changed by the door: the correction is in the ledger and comes back after a compaction,
    verbatim, whatever the summary kept."""
    r = prompt(tmp_path, cid, EVENTS[cid])
    assert r.returncode == 0, r.stderr
    r = session_start(tmp_path, cid, "compact")
    assert r.returncode == 0, r.stderr
    ctx = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "choice-gate" in ctx
    parts = [" ".join(p.split()) for p in re.split(r"(?<=[.!?])\s+|\n+", EVENTS[cid])]
    assert any(p and p in ctx for p in parts), ctx


def test_startup_hands_nothing_back(tmp_path):
    prompt(tmp_path, "s", EVENTS["0745"])
    passed(session_start(tmp_path, "s", "startup"))


def test_0698_champomy_kept_after_remove_is_refused(tmp_path):
    prompt(tmp_path, "s", EVENTS["0698"])
    reason = blocked(stop(tmp_path, "s", "Liste :\n- Champomy, 6 bouteilles, 11,94 EUR\n"
                                         "- Coca-Cola 2 L x4"))
    assert "Remove champomy" in reason


def test_0698_champomy_said_removed_passes(tmp_path):
    prompt(tmp_path, "s", EVENTS["0698"])
    passed(stop(tmp_path, "s", "Fait. Champomy retire, 0 EUR.\n- Panettone : Costco\n"
                               "- Coca-Cola 2 L x4"))


def test_0698_arrow_no_excludes_the_item(tmp_path):
    prompt(tmp_path, "s", EVENTS["0698"])
    blocked(stop(tmp_path, "s", "- Jus clementine Carrefour, 4 L, 7,96 EUR"))


def test_0745_wine_at_carrefour_after_preferring_aldi_is_refused(tmp_path):
    prompt(tmp_path, "s", EVENTS["0745"])
    reason = blocked(stop(tmp_path, "s", "Vin :\n- 10 bouteilles de Riesling, drive Carrefour, "
                                         "59,90 EUR\n- 6 Pinot Noir Aldi"))
    assert "carrefour" in reason


def test_0745_carrefour_for_something_else_passes(tmp_path):
    prompt(tmp_path, "s", EVENTS["0745"])
    passed(stop(tmp_path, "s", "Vin : 6 Riesling et 6 Pinot Noir, tout chez Aldi.\n"
                               "- Baguettes tradition, Carrefour, 12 x 1,10 EUR"))


def test_0745_repeat_unapplied_is_refused(tmp_path):
    prompt(tmp_path, "s", EVENTS["0745"])
    reason = blocked(stop(tmp_path, "s", "Page a jour : 23 champagnes, 6 Macon chez Aldi."))
    assert "i said" in reason


def test_0704_mix_of_nuts_repeat_unapplied_is_refused(tmp_path):
    prompt(tmp_path, "s", EVENTS["0704"])
    blocked(stop(tmp_path, "s", "1. Noix de cajou : 4 sachets Alesto, 8,76 EUR"))
    passed(stop(tmp_path, "s", "1. Noix : le mélange est fait, cajou, noisettes, amandes."))


def test_0517_church_repeat_unapplied_is_refused(tmp_path):
    prompt(tmp_path, "s", EVENTS["0517"])
    blocked(stop(tmp_path, "s", "Samedi 28 : Austerlitz puis Oberkampf pour les sacs."))
    passed(stop(tmp_path, "s", "Samedi 28 : l'église à côté de "
                               "Saint-Eugène, puis Oberkampf."))


def test_0343_limit_repeat_unapplied_is_refused(tmp_path):
    prompt(tmp_path, "s", EVENTS["0343"])
    blocked(stop(tmp_path, "s", "Apollo est ferme."))
    passed(stop(tmp_path, "s", "L'orchestrateur est tue ; il depassait sa limite."))


def test_0097_one_typo_word_does_not_block_a_good_answer(tmp_path):
    prompt(tmp_path, "s", EVENTS["0097"])
    passed(stop(tmp_path, "s", "Fixed: the arrows are back to the v1 behaviour."))


def test_a_repeat_arms_only_its_own_turn(tmp_path):
    prompt(tmp_path, "s", EVENTS["0517"])
    prompt(tmp_path, "s", "ok merci")
    passed(stop(tmp_path, "s", "Avec plaisir."))


def test_a_later_mention_takes_an_exclusion_back(tmp_path):
    prompt(tmp_path, "s", "non pas de bassine ni bouteilles.")
    prompt(tmp_path, "s", "9 bouteilles de vin? on peut pas checker avec aldi?")
    passed(stop(tmp_path, "s", "- 9 bouteilles de vin Aldi, 47,91 EUR"))


def test_a_question_rules_nothing(tmp_path):
    prompt(tmp_path, "s", "il y a pas de blinis?")
    passed(stop(tmp_path, "s", "- Blinis : 11 sachets"))


def test_repeat_prompt_hands_the_ledger_back(tmp_path):
    prompt(tmp_path, "s", "Remove champomy.")
    r = prompt(tmp_path, "s", EVENTS["0745"])
    ctx = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "Remove champomy." in ctx and "riselsing + pino noir i said" in ctx


def test_harness_text_is_never_a_choice(tmp_path):
    prompt(tmp_path, "s", "Stop hook feedback: Remove champomy")
    passed(session_start(tmp_path, "s", "compact"))
    passed(stop(tmp_path, "s", "- Champomy x6, 11,94 EUR"))


def test_subagent_stop_is_ignored(tmp_path):
    prompt(tmp_path, "s", "Remove champomy.")
    passed(stop(tmp_path, "s", "- Champomy x6, 11,94 EUR", event="SubagentStop"))


def test_chain_cap_lets_the_turn_end(tmp_path):
    prompt(tmp_path, "s", "Remove champomy.")
    msg = "- Champomy x6, 11,94 EUR"
    blocked(stop(tmp_path, "s", msg))
    blocked(stop(tmp_path, "s", msg, active=True))
    blocked(stop(tmp_path, "s", msg, active=True))
    r = stop(tmp_path, "s", msg, active=True)
    assert r.returncode == 0 and "decision" not in r.stdout


def test_eval_case_graders_bite():
    from trimwrit.check import check_case
    for case in eval_cases(NAME):
        assert check_case(case) == [], case.path


# Lesson s:assumed-dylan-plan-never-stated: the answer put on the user a plan he never stated, and
# he had to dispute it. Verbatim (growth-cockpit .trimwrit/ledger.jsonl, id: text).
PREMISE = {
    "0823": "jai rien compris, jai pas penser changer de jorus. le jours ou devait prendre le "
            "louvre on fait quoi d'autres?",
    "0754": "chercher a laeroport? je crois pas t'as vu ca d'ou? vaut mieux un uber non ?",
    "0620": "heloise je lui ai jamais demander! wtf, bah ecoute faut l'inviter encore avec le "
            "faire part",
}


def test_0823_inferred_day_change_is_refused(tmp_path):
    """The answer before 0823 moved the Louvre to another day when he asked whether to buy now."""
    prompt(tmp_path, "s", "pour le louvre tu me reco de le prendre? maintenant?")
    reason = blocked(stop(tmp_path, "s", "Puisque tu veux changer de jour pour le Louvre, "
                                         "je te recommande aujourd'hui avant le train."))
    assert "changer" in reason and "never typed" in reason


def test_a_claim_he_typed_passes(tmp_path):
    prompt(tmp_path, "s", "pour le louvre tu me reco de le prendre? maintenant?")
    passed(stop(tmp_path, "s", "Tu as demande si on prend le Louvre maintenant : oui, 10:30."))


def test_a_conditional_or_a_question_claims_nothing(tmp_path):
    prompt(tmp_path, "s", "pour le louvre tu me reco de le prendre? maintenant?")
    passed(stop(tmp_path, "s", "Oui, prends-le maintenant. Si tu veux changer de jour, le "
                               "jeudi reste ouvert. Tu veux que je prepare le panier ?"))


def test_no_typed_prompt_judges_nothing(tmp_path):
    passed(stop(tmp_path, "s", "Puisque tu veux changer de jour pour le Louvre, voici."))


@pytest.mark.parametrize("cid", sorted(PREMISE))
def test_a_dispute_needs_the_premise_taken_back(tmp_path, cid):
    r = prompt(tmp_path, cid, PREMISE[cid])
    ctx = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "never made" in ctx
    blocked(stop(tmp_path, cid, "Voici le plan mis a jour pour la journee."))


def test_0823_retracted_and_answered_passes(tmp_path):
    prompt(tmp_path, "s", PREMISE["0823"])
    passed(stop(tmp_path, "s", "Pardon, j'avais mal compris : on ne change pas de jour. Le jour "
                               "du Louvre, on ajoute les Tuileries et Notre-Dame."))


def test_0823_retracted_but_question_ignored_is_refused(tmp_path):
    prompt(tmp_path, "s", PREMISE["0823"])
    reason = blocked(stop(tmp_path, "s", "Pardon, j'avais mal compris. La machine est saturee."))
    assert "louvre" in reason


def test_0754_uber_answered_passes(tmp_path):
    prompt(tmp_path, "s", PREMISE["0754"])
    passed(stop(tmp_path, "s", "Tu n'as jamais dit qu'on venait les chercher, j'avais suppose. "
                               "Oui, un Uber Van depuis CDG, environ 70 EUR."))


def test_0620_invite_answered_passes(tmp_path):
    prompt(tmp_path, "s", PREMISE["0620"])
    passed(stop(tmp_path, "s", "Pardon, je l'avais suppose. Heloise est ajoutee a la liste du "
                               "faire-part pour l'inviter."))


def test_a_dispute_arms_only_its_own_turn(tmp_path):
    prompt(tmp_path, "s", PREMISE["0823"])
    prompt(tmp_path, "s", "ok merci")
    passed(stop(tmp_path, "s", "Avec plaisir."))


# Lesson explicit-instruction-not-followed (growth-cockpit corrections, 2026-09-01): Dylan
# ordered that the daily be implemented through a subagent, the main session edited it itself,
# and he had to repeat: "SOUS AGENT, JE TAVAIS DIT SOUS AGENT QUAND IMPLEM DAILY MTN POP LES NEW
# TAB ET FOCUS SUR CE QUE JE T'AI DIT DANS LE MESSAGE AVANT". The orders below are his typed
# prompts (~/.claude/history.jsonl); the 9,056 typed prompts there hold no other order.
SUBAGENT_ORDERS = [
    "sous agent quand tu implem le daily. pop les new tab et focus sur ce que je t'ai dit",
    "SOUS AGENT, JE TAVAIS DIT SOUS AGENT QUAND IMPLEM DAILY MTN POP LES NEW TAB ET FOCUS SUR "
    "CE QUE JE T'AI DIT DANS LE MESSAGE AVANT",
    "sub agent to fix second issue and recap of 1",
    "c'est le core de l'app je totorise full burn en sub agent",
]
NOT_ORDERS = [
    "t'as utilier des vrais sous agent opus 5.5 ? c'est top quality harnessed?",
    "Was it yours or one of your subagents?",
    "If a subagent of yours is still fixing galafood, please stop it.",
    "ok go pour le daily, ajoute les onglets",
]


def edit(home, session, agent_id=None, tool="Edit"):
    payload = {"hook_event_name": "PreToolUse", "session_id": session, "tool_name": tool,
               "tool_input": {"file_path": "/repo/scripts/daily.py"}}
    if agent_id:
        payload["agent_id"] = agent_id
    return run_py(NAME, SCRIPT, payload, home, "--tool")


def denied(r):
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout.strip())["hookSpecificOutput"]
    assert out["permissionDecision"] == "deny"
    assert out["permissionDecisionReason"].startswith("deferred: subagent-ordered")
    return out["permissionDecisionReason"]


@pytest.mark.parametrize("order", SUBAGENT_ORDERS)
def test_main_session_edit_after_a_subagent_order_is_denied(tmp_path, order):
    prompt(tmp_path, "s", order)
    reason = denied(edit(tmp_path, "s"))
    assert "Agent call" in reason


@pytest.mark.parametrize("tool", ["Write", "MultiEdit", "NotebookEdit"])
def test_every_file_edit_tool_is_held(tmp_path, tool):
    prompt(tmp_path, "s", SUBAGENT_ORDERS[0])
    denied(edit(tmp_path, "s", tool=tool))


def test_the_order_holds_over_later_prompts(tmp_path):
    prompt(tmp_path, "s", SUBAGENT_ORDERS[2])
    prompt(tmp_path, "s", "ok et le recap?")
    denied(edit(tmp_path, "s"))


def test_the_subagent_itself_edits_freely(tmp_path):
    prompt(tmp_path, "s", SUBAGENT_ORDERS[0])
    passed(edit(tmp_path, "s", agent_id="a40c49e66dfe2f5c0"))


@pytest.mark.parametrize("text", NOT_ORDERS)
def test_no_order_no_refusal(tmp_path, text):
    prompt(tmp_path, "s", text)
    passed(edit(tmp_path, "s"))


@pytest.mark.parametrize("revoke", [
    "les sous agent doivent jamais remplir eux meme c'est toi qui corrige. relance pas les sous agent",
    "fais-le toi directement",
    "pas de sous agent pour ca",
])
def test_his_later_words_lift_the_order(tmp_path, revoke):
    prompt(tmp_path, "s", SUBAGENT_ORDERS[1])
    prompt(tmp_path, "s", revoke)
    passed(edit(tmp_path, "s"))


def test_a_read_tool_is_never_held(tmp_path):
    prompt(tmp_path, "s", SUBAGENT_ORDERS[0])
    passed(edit(tmp_path, "s", tool="Read"))


def test_tavais_dit_is_a_repeat():
    import importlib.util
    import os
    from gates._hook import plugin
    spec = importlib.util.spec_from_file_location(
        "cg", os.path.join(plugin(NAME), "scripts", SCRIPT))
    cg = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cg)
    ws, _ = cg.insist_words(SUBAGENT_ORDERS[1])
    assert ws[:2] == ["sous", "agent"]


def test_a_torn_ledger_line_never_crashes_a_hook(tmp_path):
    prompt(tmp_path, "torn", "Remove champomy")
    (ledger,) = (tmp_path / "choices").glob("*.jsonl")
    with open(ledger, "a", encoding="utf-8") as fh:
        fh.write('{"at": "x", "text": "cut he{"at": "y", "text": "pas de coca", "choice": true}\n')
    r = session_start(tmp_path, "torn", "compact")
    assert "champomy" in r.stdout and "pas de coca" in r.stdout
    blocked(stop(tmp_path, "torn", "- 2 champomy"))


# Correction 0917 (2026-12-17, growth-cockpit): the pick he asked to cover all his needs was
# settled on a tool the answer itself said lacked one, and he had to ask again.
ALL_NEEDS = "dont do for all... just pick the most trendy/hipster with all our feature. and test with this one"
GAP_ANSWER = ("En clair : non, l'outil choisi ne maquille pas l'empreinte du navigateur, il montre "
              "celle de notre serveur. La migration n'est donc pas faite, elle attend ton choix "
              "entre deux outils.\n\n- **Gain rapide**: migrer tout de suite vers zendriver, sans "
              "maquillage d'empreinte.\n**Choix**: Long terme.")
EVENT_0917 = ("cherche un outil qui repond a tout. cmme je t'ai demander depuis le debut. ou alors "
              "test avec un truc par dessus zendriver")


def test_a_pick_short_of_all_needs_is_refused(tmp_path):
    prompt(tmp_path, "s0917", "compare the best stealth browsers chromium based with full headed "
                              "mode and proxy")
    prompt(tmp_path, "s0917", ALL_NEEDS)
    reason = blocked(stop(tmp_path, "s0917", GAP_ANSWER))
    assert "all our feature" in reason and "covers everything" in reason


@pytest.mark.parametrize("answer", [
    "**Choix : je migre vers zendriver + empreinte masquee en windows.** Il remplit ton exigence "
    "et va plus vite, meme sans lire plus de pages.",
    "Aucun outil gratuit ne couvre tout a la fois : zendriver ne masque pas l'empreinte, "
    "CloakBrowser limite a un navigateur. **Choix**: zendriver sans masque.",
    "En clair : j'ai trouve une combinaison qui coche tout, son essai tourne.",
])
def test_a_pick_that_covers_or_a_search_that_found_none_passes(tmp_path, answer):
    prompt(tmp_path, "s0917ok", ALL_NEEDS)
    passed(stop(tmp_path, "s0917ok", answer))


def test_no_requirement_of_all_no_refusal(tmp_path):
    prompt(tmp_path, "s0917none", "compare the best stealth browsers chromium based")
    passed(stop(tmp_path, "s0917none", GAP_ANSWER))


def test_je_tai_demande_repeats_the_clause_before(tmp_path):
    r = prompt(tmp_path, "s0917rep", EVENT_0917)
    assert "repeating a choice" in r.stdout and "cherche un outil" in r.stdout
    passed(stop(tmp_path, "s0917rep", "En clair : j'ai trouve une combinaison qui coche tout."))


def test_a_cross_session_message_is_not_typed(tmp_path):
    r = prompt(tmp_path, "xs", "Another Claude session sent a message:\nas i asked, ship it")
    assert r.stdout.strip() == ""
