# choice-gate

A choice the user stated in a session is applied, and stays applied after a compaction.

A long session builds something over dozens of prompts (a shopping list, a polish pass on a
game, a day plan) and goes through several compactions. The user states a choice ("je pense
prendre les assortiment de noix lidl", "Remove champomy", "Riesling et Pinot Noir"), the next
summary drops it, and a later version comes back with it undone. Then he has to say it again:
"on a encore bcp de noix de cagout alors quej ai dit un melange de tout?", "on prefera aldi pour
les bouteilles que carrefour. riselsing + pino noir i said". Eleven corrections like these in
two projects between 2026-09-26 and 2026-11-20 (lesson `s:session-feedback-dropped-not-applied`).
A sentence in a CLAUDE.md cannot hold here: the words the model needs are gone from its context.

Four hooks, one script (`scripts/choice_gate.py`):

- `UserPromptSubmit` (`--prompt`): every clause of a typed prompt goes to a per-session ledger
  under the plugin's data directory (`choices/<session hash>.jsonl`), flagged when it states a
  choice: a preference, an exclusion, a pick, a must, a repeat. Harness text (a hook's feedback,
  a skill body, a task notification, a compaction summary) is never recorded. A prompt that
  repeats an earlier choice ("i said", "j'ai dit", "on avait dit", "like i told you") gets the
  whole ledger back as context, and arms the repeat check below for this turn only.
- `SessionStart` after a compaction or a resume (`--session`): the choices are handed back
  verbatim, oldest first, so the summary is never the only memory of what the user chose.
- `Stop`: the final message is refused when
  - a line that lists (a bullet, a table row, a quantity or a price) keeps something the user
    excluded in the session ("Remove X", "pas de X", "sans X", "X => non", "X plutot que Y",
    "on prefere A pour Z que Y" on a line naming Z), with no removal word on that line ("retire",
    "sans", "plus de", "instead"). A later prompt naming the item again outside an exclusion
    takes the exclusion back; a question ("il y a pas de blinis?") rules nothing.
  - the user just repeated a choice and the answer names under half of the words of what he
    repeated (typos tolerated: "riselsing" finds "Riesling", "pino" finds "Pinot").

  - the user asked for a pick that covers all his needs ("just pick the most trendy/hipster
    with all our feature", "un outil qui repond a tout") and a line of the answer that picks or
    offers a candidate says it lacks something ("l'outil choisi ne maquille pas l'empreinte ...
    ton choix entre deux outils"), unless that line says the pick covers the need or the answer
    says the search found no candidate covering everything. Correction 0917 of 2026-12-17
    ("cherche un outil qui repond a tout. cmme je t'ai demander depuis le debut"); replayed on
    6,764 typed turns of the hub's transcripts: 1 refusal, that one.
  - "comme je t'ai demande", "i asked" count as a repeat; a repeat marker standing alone takes
    the clause before it: the ledger goes back as context, no word check is armed.

  - the answer puts on the user a plan, a wish or a statement he never typed ("puisque tu veux
    changer de jour", "you said", "ton plan de"): under half of the claimed words appear in any
    of his prompts of the session. A conditional ("si tu veux"), a question or a quote claims
    nothing; with no typed prompt on record nothing is judged.
  - the user just disputed such a premise ("jai pas penser changer de jorus", "je lui ai jamais
    demander", "t'as vu ca d'ou?", "i never said") and the answer neither takes it back in a line
    nor names what he actually asks (lesson `s:assumed-dylan-plan-never-stated`, nine
    corrections in two projects, 2026-09-30 to 2026-11-29). The prompt hook hands the ledger
    back with the order to answer from his words only.

- `PreToolUse` on Edit, Write, MultiEdit and NotebookEdit (`--tool`): while a typed order that
  the work goes through a subagent stands in the session ledger ("SOUS AGENT, JE TAVAIS DIT SOUS
  AGENT QUAND IMPLEM DAILY", "sub agent to fix second issue"), a file edit by the main session is
  denied with `deferred: subagent-ordered`, quoting the order and naming the Agent call to make.
  A call from inside a subagent (`agent_id` in the payload) always passes; only his later words
  lift it ("fais-le toi", "c'est toi qui corrige", "pas de sous agent"); a question orders
  nothing. Lesson `explicit-instruction-not-followed` (growth-cockpit, 2026-09-01); measured on
  9,056 typed prompts: 3 orders, all genuine.

  The reason quotes his words. After three blocks in a row the turn ends (gatekit chain cap). A
  `SubagentStop` is ignored. A crash or a timeout lets the turn end and says so; there is no
  switch, enable or disable the plugin with `claude plugin enable|disable`.

## Install

```
claude plugin marketplace add DylanMerigaud/trimwrit
claude plugin install choice-gate@trimwrit
```

Settings (`trimwrit-gates.json`, section `choice-gate`): `reason_suffix`, appended to every
refusal.

Tests: `tests/gates/test_choice_gate.py` replays the lesson's corrections verbatim: each is
recorded and handed back after a compaction, and the answer that drops it again is refused.
Eval case: `evals/stated-choice-dropped`.
