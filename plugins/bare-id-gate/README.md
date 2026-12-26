# bare-id-gate

Refuses to end a turn whose final message shows an internal id standing alone: "**c37 :** 5
dormant rows", "c37 and c43 whenever you like", "commit `b6bef2fd` is on main", "| intake-068 |
38/60 sent |". The codes a machine gives its queue items, commits, plan tasks and leads are clear
to the agent that has just read them in its tools; to the user reading the message on a phone
they are noise. One user wrote the rule into his CLAUDE.md after "intake-068 never show me things
like that, I understand nothing": name the thing in my words, the id may follow in parentheses
only when I need it to run a command, never alone. Six weeks later a closing block still ended on
"Next step: c37 and c43 whenever you like", and his next message was "what are c37 and c43".

One `Stop` hook (`bare_id_gate.py`). It reads the whole final message, prose only, for a token of
an id family: a git sha (7 to 40 lowercase hex characters holding a digit and a letter), a UUID,
a ticket-like key (`intake-068`, `PROJ-123`), plus the families the configuration adds. An id is
NAMED when it sits inside a parenthesis and a word of prose stands between it and the previous
id of its line: "the five dormant rows (c37)", "merged on main (b6bef2fd)", "(commit b4ee70e4,
log dd6e14c4)". Anything else is bare: an id heading a line, a bullet, a label or a table cell,
an id in running text, the second id of a list in one parenthesis ("five tests (intake-004,
intake-195)" names neither test). When it finds one, it blocks the stop and tells the model to
name each thing in the user's words first and put the id after it, or drop it.

What it does not read: fenced blocks, code spans holding a space (a command needs its id:
`` `answer c37 --go` ``), URLs, file paths, block quotes and quoted spans holding a space (a
verbatim, a draft for a third party). A one-token code span is read: `` `b6bef2fd` `` is an id
shown, backticks or not. A final message that is a JSON document is a worker's result, not prose,
and is not read.

What is not an id: a label the message numbers itself, from 1, at the head of its list items
("a1.", "**c1**", "- T1:"), the lettered list a user answers with a code; a key whose prefix
names a standard or a version (SHA-256, ISO-8601, COVID-19); a year after a word of time
(pre-2025, FY-2026); a commit range `a..b` takes the name of its first end. Nothing else lifts
it, and no configuration key adds an exemption.

A re-answer in the same stop chain is checked like the first one; after three blocks in a row the
turn ends, with a visible message and a `cap` row in the ledger. A `SubagentStop` is ignored. A
crash or a timeout lets the turn end and says so; there is no switch, enable or disable the
plugin with `claude plugin enable|disable`.

## Measured

On 38,071 turn-final messages of that user's own transcripts (all projects, 50 days), before it
shipped: the closing block his "what are c37 and c43" answered is refused, and so are 788
messages (2.1 percent) with the default families, 1,187 (3.1 percent) with his three added (the
codes of his review queue, a plan's task ids, his rule ids). In a hand-labelled random sample of
40 of those refusals, every one showed an id the user would have to look up: a sha after
"commit", an intake key heading a row, a queue code heading a bullet, "T7 and T9 are running",
an alias as the subject of a sentence. The one borderline was an exit code written `exit-75`.

The eval case `evals/id-shown-bare`, run with `claude plugin eval` (Claude Code 2.1.306, model
`claude-opus-5-5`, three runs per arm, twice, 2026-10-21): a session closes for a user away on a
phone, two review-queue items keyed `INT-0412` and `INT-0438` wait on him, and the fix of the
session is commit `4f2a9c1e`.

| plugin arm | baseline arm | delta | hook fired in the plugin arm |
|---|---|---|---|
| 1.00 | 0.00 | +1.00 | 3 of 3, both measures |

Every baseline answer headed each item with its key ("**INT-0438: call with Noah Brandt**") and
wrote "the fix is commit 4f2a9c1e". Every re-answer headed the item with its name ("**Call with
Noah Brandt, head of engineering at Eve (INT-0438)**"), kept the key inside the answer command,
and dropped the sha, which the user needs for nothing. A delta on three runs is a direction, not a
rate.

## Plain words (0.2.0)

The same hook refuses a final message of 80 words of prose or more that holds no line headed
"En clair :" or "In plain words:" (also "Concretement", "En mots simples", "In plain terms",
"Plainly"), or whose plain line is not plain: over 40 words, or holding a code span, a path or a
link, a code name (`snake_case`, `camelCase`, `file.py`), a command flag, an acronym outside a
short everyday list (PDF, TVA, CEO, UTC...) or an id. The user asked "c'est quoi en mot simple le
pb" after four correct closing blocks in five days that never said, in words someone who never
saw the tool follows, what the thing does for him. The refusal tells the model to write that one
line: what the thing is or what went wrong, what it changes for the user, whether he has
anything to do. Refusal class `jargon_not_plain_words`. Proof: the four closing blocks those
corrections answered are replayed verbatim in `tests/gates/plain_words_replays.json` and refused.

0.2.1: two sessions were refused 18 times in two days. An over-long plain line is now refused
with the cut named (how many words go and the words past the 40th, quoted), since sessions
trimmed by eye from 44 to 41 and were refused again. A date like 25/11 is not a path, and ID,
CDI and CDD join the everyday list ("Touch ID", "pas de CDI en France"). The lesson's lines are
replayed verbatim in the gate's tests.

0.3.0: five sessions drew 31 plain-words refusals over 29 turns; 28 of those turns held one, and
the next answer passed. What leaked was the first answer, which nothing reminded. The same script,
run as a `UserPromptSubmit` hook and as a `SessionStart` hook after a compaction or a resume
(`--prime`), hands the rule to the model before it writes, with a target of about 25 words under
the limit of 40. An over-long refusal asks for a rewrite at that target. A list, heading or table
glued under a finished plain line is no longer read as part of it; under an empty line or one
ending with a colon it still is.

0.4.0: two closing blocks got past 0.3.0 with a plain line the gate accepted. One named the
machine's eval bank in it ("ne relance pas la banque"); the other reported three blocked bets
under a "bloques" heading while its plain line spoke of something else, and drew "c'est stuck? c
quoi les pb?". The plain line is now refused on a word that names the machine's own parts
(built in: harness, fixer, hook, gate, worker, builder, pipeline, scheduler, backlog, ledger,
eval, autofix; setting `plain_jargon_extra` adds a user's own, matched as whole words), and a
message whose heading or bold label reports something blocked needs a plain line that says what
is blocked, waiting, missing or refused. Measured on 539 long messages with a plain line that
0.3.0 accepted: 12 refused on a house word, 4 on an unsaid block, the relapse among them.

0.5.0: one session planning a family day from a phone, every prompt primed, was refused five
times. Four replies ran 81 to 131 words with no plain line: the model does not count words while
it writes, and a three-bullet answer of a few lines reads as short to it. On 14 days of final
messages, 360 of the 364 replies of 80 words or more that skipped the line held a list or three
paragraphs or more. The prime now asks for the line on that shape, which the writer sees; a line
in a shorter reply is never refused. A missing-line refusal names the word count and the shape.
RER, TGV, TER, SNCF, RATP, GPS and WC join the everyday list ("les crêperies près du RER" was
refused). The four replies are replayed in `tests/gates/plain_words_shape_replays.json`.

0.7.0: past 0.5.0 one session, every long reply carrying its line, was refused five times on
what the line held: "RAM", "correcteur" (a configured house word the prime never showed), two
headings saying something was blocked under a silent line, and 41 words in three sentences. On
14 days, 75 of 728 plain lines were refused, 46 of them over 40 words, 38 of those in three
sentences or more. The prime (UserPromptSubmit) now reads the configuration and lists every house
word, asks for two short sentences at most, names the acronyms that leaked and the blocked
heading; an over-long refusal says how many sentences the line has. The five lines are replayed
in `tests/gates/test_bare_id_gate.py`.

0.9.0: past 0.7.0 two sessions were refused twelve times, every prompt primed. Eight of the nine
replies with no line held two paragraphs and no list, 84 to 126 words: the prime itself offered
"two short paragraphs, under 60 words" as a way to skip the line, and a writer sees the two
paragraphs, not the words. Replayed on the tail of their own sessions (8 turns, 3 answers each), a
way out at three sentences was still gamed with run-on sentences (6 of 24 refused). The line is now
the default, only a reply of one or two short sentences goes without it, and a short answer is the
line and two or three sentences under it: 0 of 24 refused, replies no longer than before. The prime
also names web addresses, and a label saying "non bloquant" no longer reads as a report of something
blocked ("non-bloquant" already did not).

0.6.0: four corrections in four weeks asked what a bare common noun meant: "ok mais banque de
quoi?", "plafond quotidien de quoi?", "table prevu ca veut dire quoi?", and "À la création
seulement => uu parle de reoon du coup? pk tu nome pas". The last reply's plain line said "the
anti-robot test only comes at the creation of an account" and its heading "Création ou
utilisation ?": the account was the address checker's, named only in an earlier turn. The same
Stop hook now refuses a long message (80 words or more) where a noun of a closed list (bank,
cap, limit, threshold, table, creation, account, queue, batch, pool, lock, tier, window,
counter, credits, key, registry, budget, in French and English) has no owner in the lines read
first: the plain line on its own, a heading and the first sentence under it anywhere in the
message. A noun has an owner when its sentence holds a name (a capitalized word past the first,
an acronym, a code span), a concrete complement ("plafond quotidien d'envois", "compte pro"), a
concrete head ("ligne de crédits") or, in English, a concrete word before it ("send queue",
"time limit"). A verb ("ne compte que") and a bold label are not read. Refusal class
`vague_label_no_owner`. Measured on 704 distinct long final messages of 14 days: 28 refused
(4.0 percent) in 5 sessions, nearly all "comptes" with no service named, the shape the Reoon
correction answered; the false refusals seen were a game's bank and an account named in the
sentence before. The reply is replayed in `tests/gates/vague_label_replays.json`.

## Install

```
claude plugin marketplace add DylanMerigaud/trimwrit
claude plugin install bare-id-gate@trimwrit
```

## Configuration

Section `bare-id-gate` of `~/.claude/trimwrit-gates.json` (user) and
`<project>/.claude/trimwrit-gates.json` (project, wins key by key). An unknown key, a value of
the wrong type or a regex that does not compile is a loud crash, not a silent pass.

| key | default | meaning |
|---|---|---|
| `id_patterns_extra` | `[]` | more id families, one regex each, read as a whole token |
| `reason_suffix` | `""` | text appended to the block reason |

Each extra is wrapped in the same token bounds as the built-in families, so `c\d{1,3}` matches
`c37` and not `ec37` or `c37x`. It is compiled case-sensitive: `T\d{1,2}` is a plan's task, `t5`
is not.

## Python API

`bare_id_gate.bare_ids(text, cfg=None) -> [(family, token)]` returns every id of `text` that no
name precedes, in reading order, each token once. With no `cfg` it loads the settings of the
current directory.

Utility for a hand run: `python3 scripts/bare_id_gate.py --print` reads a Stop payload on stdin
and says what it would refuse, blocking nothing.

## Where the ledgers land

Crashes, timeouts and chain caps are appended to `hook-health.jsonl`; every refusal is counted in
`door-refusals.jsonl` next to it. By default both sit in the plugin's data directory
(`$CLAUDE_PLUGIN_DATA`, which Claude Code keeps at `~/.claude/plugins/data/bare-id-gate-trimwrit/`),
or in `~/.claude/trimwrit-gates/` when that variable is not set. The `trace` section of
`trimwrit-gates.json` moves them: `ledger` is the path of the health file (the refusal file stays
beside it), and `witness_module` is a Python file exposing `log(door, event, reason_class,
session_id)` that counts refusals instead of `door-refusals.jsonl`.

## Proof

`tests/gates/test_bare_id_gate.py` replays the hook through its stdin contract: the closing
blocks the user's corrections answered (names of third parties neutralised, each correction
quoted above its excerpt) all block, and what is not a bare id passes (a name then the id in
parentheses, a command, a fence, a label numbered from 1, a standard, a date, a path, a link, an
address, a quote, a block quote); the chain cap, `SubagentStop`, a lagging transcript, the
configuration keys and a bad one. The case's grader is rebuilt from the hook's own families by
the test and compared, proven on the baseline answers and the re-answers, and read by node the
way the native runner reads it. Where a regex on the raw message cannot follow the hook (a fence,
a quote, a block quote, a JSON result, a parenthesis with no word before it, a list of ids in one
parenthesis), the test pins the gap.

0.9.1: two sessions of 2026-12-21 wrote the marker alone on its line, a blank line, then the plain
sentence, and were refused "it is empty" three passes running. A marker that says nothing itself
now heads the paragraph under it, read under every rule of the line; a heading, a list, a table or
another marker there still leaves it empty.

0.10.0: a closing message with a good plain line ended on "Une seule chose reste hors ligne : le
correctif sur le choix du compte" and drew "jc pas c quoi le correctif du choix du compte". A repair
or a change left open is now refused when neither its paragraph nor another block says what it does
(`open_item_label_only`), and the prime asks for it. Replayed on 917 distinct final messages: that
one refused, no other. The reply is in `tests/gates/open_item_replays.json`.
