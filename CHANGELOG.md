# Changelog

## bare-id-gate 0.10.0, 2026-12-26

- **A repair left open is never named by its label alone.** A closing message with a good plain
  line ended on "Une seule chose reste hors ligne : le correctif sur le choix du compte" and drew
  "jc pas c quoi le correctif du choix du compte" (2026-12-24): the checks read the plain line, the
  ids and the nouns with no owner, never the item left open. Stop now refuses it unless its
  paragraph says the effect or another block speaks of it; the prime asks for it before the
  answer is written. Replayed on 917 distinct final messages: that one refused, no other.

## claim-gate 0.9.1, 2026-12-23

- **A refused stop opens no turn.** When another gate refused the answer first, its feedback was
  read as a new user message: the test run made just before it became "an earlier turn", and the
  corrected answer was refused for a missing receipt. The turn now starts at the last message a
  person or another session sent. The user's doubt ("are you sure?") survives a refused stop too.
- **A refused call is the receipt of "every command is still refused"**, and of nothing else.
- **"Which tests passed" is no claim that they did.**
- Replay of the 1,156 final messages of 300 transcripts: 14 of 26 refusals go, none is added. The
  session behind this fix (refused 5 times) keeps one refusal, a count quoted from an earlier turn.

## trimwrit 0.16.10, 2026-12-23

- **A pinned model answered by its carried minor version is the pinned model.** A repository whose
  launch door carries a minor version (it asks for claude-opus-5-5 and launches claude-opus-5-6)
  fills `bank.CARRIED`; `model-not-pinned` then takes the carried id for MODEL. Without it every
  bank with one fresh case was refused on its first run and passed on the second, from the cache
  of the refused one. Another model is still refused, and usage still records the id that answered.

## promise-gate 0.7.1, 2026-12-23

- **A stall word inside a pasted text arms nothing.** A prompt that was one paste
  (`<pasted_content>`) armed the stall check on a word of the paste on 2026-12-22: the answer was
  refused three passes running with nothing stalled and no watcher to leave, then shown at the
  three pass bound. A paste is read as quoted material, like a fenced block or a blockquote; a
  stall he types beside the paste still arms.

## bare-id-gate 0.9.1, 2026-12-23

- **A marker alone on its line heads the paragraph under it.** "In plain words:", a blank line,
  then the plain sentence was read as an empty line and refused "it is empty" three passes
  running in two sessions of 2026-12-21, the sentence in plain sight; both answers were shown at
  the three pass bound. The paragraph under a marker that says nothing itself is now its line,
  held to every rule (length, acronyms, ids, the machine's own words); a heading, a list, a
  table or another marker there still leaves it empty.

## choice-gate 0.5.0, 2026-12-21

- **A pick that falls short of "all our features" is refused.** When the user asked for a pick
  covering all his needs ("just pick the most trendy/hipster with all our feature") and a line
  of the answer that picks or offers a candidate says it lacks something ("l'outil choisi ne
  maquille pas l'empreinte ... ton choix entre deux outils"), Stop refuses it: search further,
  or say the search found none with what each candidate lacks. The 2026-11-21 door only knew
  excluded items, repeats and unstated premises, so correction 0917 of 2026-12-17 ("cherche un
  outil qui repond a tout. cmme je t'ai demander depuis le debut") went past it. Replayed on
  6,764 typed turns: 1 refusal, that one.
- "je t'ai demande", "i asked" are repeats; a marker standing alone hands the ledger back with
  the clause before it, and arms no word check.
  A cross-session message is never a typed prompt.

## trimwrit 0.16.9, 2026-12-21

- **A bank run whose model could not be asked is refused, never released.** A case that errored
  because the credential was spent or a usage breaker held the topic (`NO_MODEL_ANSWER_MARKS`)
  makes the run a `no-model-answer` refusal (exit 65): RELEASE.json stays as it was, the answers
  the model did give stay in the cache for the rerun. reply-classify-evals, 2026-12-19: 140 of
  264 cases errored in a quota window, the run wrote passed false (accuracy 0.4545) and
  unreleased a producer that reran at 0.947.

## bare-id-gate 0.9.0, 2026-12-18

- **The prime no longer offers a way to skip the plain line that leads to a refusal.** "Two short
  paragraphs, under 60 words" was taken by its shape: eight of nine refused replies held two
  paragraphs of 84 to 126 words. The line is the default; only one or two short sentences go
  without it. Replayed on 8 refused turns, 3 answers each: 0 of 24 refused.
- The prime names web addresses; a label "non bloquant" is not a report of something blocked.

## gatekit: three refused passes per answer, and a draft read by every gate, 2026-12-18

Every Stop plugin takes a minor version (bare-id-gate 0.8.0, choice-gate 0.4.0, claim-gate 0.8.0,
handback-gate 0.12.0, no-em-dash 0.2.0, promise-gate 0.7.0, rule-gate 0.2.0), the other plugins a
patch for the vendored copy.

- **One answer is refused three times at most, whatever gates refuse it.** Each gate bounded only
  its own consecutive refusals, so six gates taking turns refused one answer ten times in a row
  (87 minutes before it was shown). gatekit now counts the refused passes of a stop chain in
  `<session>.answer.chain` (a pass is its final text, adjacent equal texts merged, the count
  starts again at each new turn): the third refusal says it is the last and asks for a closing
  section naming what stays open, the fourth text is shown and each gate that still objects
  writes an `answer_cap` row (`passes`, `key`) in the health ledger. `ANSWER_CAP`,
  `released_by()`. The per-gate cap stays and still ends an identical text resent.
- **`python3 gatekit/preflight.py --file DRAFT` reads a draft with every end-of-turn gate at
  once** (the Stop hooks of the settings files and of the enabled plugins, all started together
  under one 100 s deadline) and prints every objection: exit 1 when a gate objects, 3 when one
  could not read the draft (a crash, a timeout, a judge error, a gatekit too old to know a draft
  read), 0 when all pass. The payload carries `"preflight": true`; a gate then keeps no state (no
  count, no witness row, no refused length, no ledger row) and prints the verdict of a real pass.
  Every real refusal now names the command.
- handback-gate and promise-gate keep none of their own state on a draft read (the prime count,
  the stall file).

## choice-gate 0.3.1, 2026-12-16

- **A torn ledger line no longer crashes a session's hooks.** A full disk cut one append at
  200 of 398 bytes, the next record was glued onto the fragment, and every later Stop,
  SessionStart and PreToolUse of that session crashed on the strict read. gatekit now carries
  `append_jsonl` (one write, on a fresh line after a torn one) and `read_jsonl` (skips the torn
  fragment, says so, keeps the record glued to it); the health ledger appends through it too.

## Unreleased, 2026-12-03

- **A bank run keeps its repeat and probe answers, stops itself on its budget, and probes in
  parallel.** A bank of 81 cases at 9 opus reads each timed out three times at 1200 s: the main
  phase was cached, but the repeats (fresh) and the two downshift probes (one case after another,
  uncached) were not, so each timeout threw away the end of the run. Now every answer of the
  repeats and probes is appended to RUNS/cache.jsonl as it arrives (key `[tag, series, cache_key]`,
  the series being the last release's run stamp, so a NEW release still samples afresh), the probes
  run on the run's `jobs` (`bank.probe(..., jobs=)`), and with `BANK_STEP_BUDGET_S` set the run
  stops starting calls past it, prints one JSON line `{"budget_cut", "kept", "seconds"}` and exits
  `EXIT_BUDGET_CUT` (76) when it kept answers (exit 1 when it kept none). A bank with no
  `cache_key` never cuts. Only a bank that declares `cache_key` has anything to keep.

- **A converted bank's score() lives through an unanswered case.** The codemod carried the row
  fields score() reads through grade(), which never runs for a case whose call failed, so
  score() raised KeyError on that row (11 banks in growth-cockpit, 2026-11-26). The generated
  grade() now carries `grade.case_fields(case)` and bank.main puts those fields on the row of an
  unanswered case.

## bare-id-gate 0.7.0, 2026-12-07

- **The prime names what the plain line may not hold, in the user's own words.** Past 0.5.0 one
  session, every long reply carrying its line, was refused five times on the line's content:
  "RAM", "correcteur" (a configured French house word the prime never showed; it named "fixer"
  only), two headings saying "Ce qui bloque" and "Ce qui bloquait" under a silent line, and 41
  words in three sentences. On 14 days, 75 of 728 plain lines were refused: 46 over 40 words (38
  of them three sentences or more, against 8 of 369 lines of one or two), 18 on a house word, 8 on
  an acronym, 6 on a blocked heading. The prime now lists every house word of the configuration,
  asks for two short sentences at most, names the common acronyms that leaked and the blocked
  heading; an over-long refusal says how many sentences the line has. The door refuses the same.

## bare-id-gate 0.5.0, 2026-12-03

- **The plain line is asked on the shape the writer sees, not on a word count.** One session,
  every prompt primed, was refused five times: four replies of 81 to 131 words with no plain
  line, each a list or three paragraphs or more. On 14 days of final messages, 360 of the 364
  long replies that skipped the line had that shape. The prime now asks for the line on a list or
  three paragraphs; the missing-line refusal names the count and the shape. RER, TGV, TER, SNCF,
  RATP, GPS and WC are everyday words in a plain line.

## worktree-kit 0.2.2, 2026-11-30

- **A resumed session that was never told is told.** The isolation directive fired on a new
  session only. A session whose first turn failed on login and was restarted with `--resume`
  never read it, edited the main checkout through Bash (the guard covers Edit and Write) and
  blocked that checkout's fast-forward. On a resume the directive now fires when the transcript
  holds neither the directive nor an `EnterWorktree` call.

## 0.16.8, 2026-11-28

- **What git ignores in a bank is not one of its inputs.** `bank.input_files` (so `bank_sha` and
  `inputs_sha`) counted every file under the bank, an ignored cache included. growth-cockpit's
  career/gymstatute-owner-evals kept its old runner's answer cache under an ignored `cache/` in
  one checkout only: there the bank's inputs read 94e4ac4e9ab1 against a release of
  3d531a68f00a, the bank was re-measured every 20 minutes and timed out three times in a row. Now
  a file git ignores and does not track is left out (`git check-ignore`; a bank outside a
  repository, or a tracked file under an ignored directory, counts as before). On the 59 schema 2
  releases of growth-cockpit no release changes; ten banks there carry such a cache.

## bare-id-gate 0.4.0, 2026-11-28

- **A plain line holds no word of the machine's own parts, and a blocked report is said in it.**
  Two closing blocks passed 0.3.0 with a plain line and drew "pas tout a fait compris 80 char?"
  (the line said "la banque", the eval bank) and "pas comrpsi c'est stuck? c quoi les pb?" (three
  blocked bets under a "bloques" heading, a plain line about something else). New built-in list
  HOUSE_WORDS and setting `plain_jargon_extra` (whole words, case folded); a heading or bold label
  holding a stuck word needs a plain line that says what is blocked, waiting, missing or refused.
  On 539 long messages 0.3.0 accepted: 16 newly refused (12 house word, 4 unsaid block). The two
  relapses are replayed verbatim in tests/gates/plain_words_relapses.json and refused.

## resume-on-api-error 0.4.0, 2026-11-26

- **A held session gets no keystroke.** The retry typed "continue" into a popped session whose
  topic the owner's usage breaker held, so a held topic kept spending. New setting `held_check`
  (an argv): run with the screen session's name appended, at the hook and again right before the
  sleeper types (a hold can start during the delay); exit 0 means held, nothing is typed and
  `not resumed: held` is logged. Any other exit, a missing program included, holds nothing; a tmux
  pane is never asked. Pinned by tests/gates/test_resume_on_api_error.py (the 0.4.0 section).

## 0.16.6, 2026-11-26

- **`bank migrate` converts a two part answer.** answer() returning (verdict, failed checks), split by
  the old main(): the codemod appends a grade() that reads the verdict as that main() did and keeps the
  checks in every result row. Nine growth-cockpit banks of one shape were refused ("main() unpacks the
  return of answer()"); any other unpacking still is. A score() returning `n` = len(rows) is wrapped
  too: the standard runner owns that key and refused it after a full run.
- **A migrated deterministic bank answers one case at a time** (`JOBS = 1`), as its old main() did:
  on 4 threads a door loading its producer on first use raised on up to 348 of 349 cases.

## bare-id-gate 0.3.0, 2026-11-25

- **The plain-words rule reaches the model before it writes.** Lesson
  r:loop:bare_id_gate:jargon_not_plain_words came back after 0.2.1: 31 refusals over 29 turns of
  five sessions, nearly all the first answer of a turn (17 lines missing, 11 of 41 to
  47 words, 3 others). 0.2.1 only improved the refusal, which comes after that answer. `--prime` on
  UserPromptSubmit, and on SessionStart after a compaction or a resume, states the line and a
  target of about 25 words; an over-long refusal asks for that target. The limit stays 40.
- A list, heading or table glued under a finished plain line is no longer counted in it (a 15 word
  line above a plan's bullets was refused as 163 words).

## handback-gate 0.11.0, 2026-11-22

- **A reco that routes the gesture to the user's side is a hand-back.** "Recommandation : onglet
  claude.ai du Mac sur le compte pro" and "**Dans ton navigateur (reco)** : ..." passed: no verb
  and no "tu" for the gesture shapes, and a second factor named in the next sentence lifted the
  paragraph. recos_in reads a reco label whose own sentence puts the gesture in the user's
  browser, machine or tab with no actor of the agent's, and a wait on the user's device ("une fois
  ce navigateur sur le compte pro, elle se publie seule"); only a class or a check in that same
  sentence lifts it. Lesson s:asks-dylan-for-an-input-the-machine-owns (corrections 0737, 0741);
  3,482 closings of 30 days: 72 refused before, 81 after, the 9 new are the incidents and recos
  of the same shape.

## choice-gate 0.1.0, 2026-11-21

- **A stated choice survives the compaction.** New plugin: every clause the user types goes to a
  per-session ledger, his choices come back verbatim after each compaction or resume and when he
  has to repeat one, and the Stop hook refuses a final message whose listing line keeps what he
  excluded ("Remove champomy", "aldi pour les bouteilles que carrefour") or that ignores what he
  just repeated ("riselsing + pino noir i said"). Taught by lesson
  s:session-feedback-dropped-not-applied, eleven corrections in two projects; the tests replay
  them verbatim.

## bare-id-gate 0.2.1, 2026-11-21

- **The cut, named.** An over-long plain-words line is refused with how many words to cut and
  the words past the 40th quoted; a date (25/11) is no longer read as a path; ID, CDI and CDD are
  everyday words. Taught by two growth-cockpit sessions refused 6 and 12 times: their plain
  lines are replayed verbatim, the three false positives now pass, the over-long ones stay
  refused with the cut named.

## handback-gate 0.10.0, 2026-11-18

- **The decision handed back.** A closing that puts three or more items to the user as decisions
  ("waits on you", "held for your go", "until you say resume", "take it or not", "relaunch yes or
  no", "attend ton tap") with no class word is refused, each list item read alone: a class word in
  a header or a sibling item lifts nothing. A `**PLAN**` block is the plan-first ask and is not
  read. "captchas" is read as a human-only check. Taught by a pending list of 14 items answered
  "what's your take? ... bcp de questions me concerne pas". Measured on 32,305 closings of 30
  days: 854 refused before, 861 now, none lost; the 7 new ones are the incident (2 drafts) and 5
  closings parking replies, drafts and builds on the user's tap with no class.

## preamble-gate 0.2.0, 2026-11-17

- **The shell door.** A shell command that writes an always-loaded file with a budget
  (redirection, `tee`, `sed -i`, `perl -i`, the destination of `cp` or `mv`) is refused and
  routed to the Edit tool, which measures; after every Bash command, a file whose stat changed
  and now stands over its budget is reported to the model. Measured cause: growth-cockpit's
  memory index went over 4000 tokens through `cat >> $M/MEMORY.md` on 2026-11-15 and 2026-11-17,
  invisible to the Edit check.

## 0.16.5, 2026-11-23

- **A killed bank run keeps its answers.** `RUNS/cache.jsonl` was appended once, after the whole
  main phase and the cost check, so a run the scheduler killed at its step timeout lost every
  read it had paid for (growth-cockpit's buyer reader bank: three weekly passes, 380 reads, each
  killed at 20 minutes, each starting from zero). Once the canary has held the cost check the
  cache goes live: every fresh answer is appended as it arrives, under one lock, and the next run
  resumes from there. A refused canary still writes nothing. Test
  `test_a_killed_run_keeps_its_answers_and_the_next_run_resumes` kills a run with `os._exit`.

## 0.16.4, 2026-11-14

- **The usage sink rides contextvars, not the thread.** A producer that fans one case out to
  its own threads (a gate asking two votes on a pool) had its calls counted nowhere, and
  `bank.main` refused the run as `cost-not-recorded` at the canary. The open scopes now live in
  a context variable: a job submitted as `contextvars.copy_context().run(fn, ...)` counts
  against the case's scope, with no import of trimwrit in the producer; the adds take a lock.
  A bare submit still counts nowhere, and the canary still refuses it after one case.

## 0.16.3, 2026-11-14

- `bank migrate` no longer lists the bank's old schema 1 RELEASE.json as a `bespoke-runner`
  left: the migrated run is what writes the schema 2 release. Since 0.16.2 every scaffold bank
  with an old release read as unmigratable to a caller of `migrate(write=False)`.

## 0.16.2, 2026-11-14

- **A model and effort a schema 2 release cannot record are refused before any call.** A bank
  waived on `model-not-pinned` with no EFFORT (or an alias MODEL) used to pay its whole run and
  then crash at the release write. `bank.main` now checks the resolved MODEL and EFFORT first and
  refuses with exit 65, waiver or not, naming the line to write (`EFFORT = "model-default"`).
- `bank migrate` writes `EFFORT = "model-default"` on a model bank with no EFFORT when no python
  file of the bank (tests left out) names an effort; otherwise EFFORT stays absent and its
  refusal is listed.
- `bespoke-runner` also covers a RELEASE.json bank.main did not write (schema 1), unless the
  waiver list lifts bespoke-runner for the bank, and a `write_release`, `release_doc` or
  `run_path` call in any non-test python file of the bank, not only run.py.
- A model bank answers one canary case alone first: a bank that records no cost or calls
  another model stops after one call. The answers of a refused run go to
  `RUNS/<stamp>.refused.jsonl` and never to the cache, so a rerun cannot pass the cost check on
  answers whose cost was never recorded.
- A malformed `.trimwrit/bank-waivers.json` makes `bank.main` exit 2 with one line naming the
  file and "fix .trimwrit/bank-waivers.json", not a traceback.
- README: `inputs_sha` covers every non-test file of a bank (a living ledger does not belong in
  one); a WAIVE renewal is a dated edit in git, reviewed like a bar change.

## 0.16.1, 2026-11-14

- `trimwrit bank new --model none` writes a deterministic bank (`MODEL = None`, `EFFORT = None`),
  never the string `'none'` with the default effort. A fresh agent building its first bank on the
  standard met it and had to fix both lines by hand.

## bare-id-gate 0.2.0, 2026-11-14

- **A long final message carries one plain-words line.** Four closing blocks in five days drew
  "pas compris c'est quoi en mot simple le pb", "jai pas compris concrtement ca fait quoi 30
  mots", "moi qui connais pas le truc... jai pas compris" and "peut pas faire sans worker
  cloudflare? juste cdn ?". A final message of 80 words of prose or more now needs a line headed
  "En clair :" or "In plain words:" (also "Concretement", "En mots simples", "In plain terms",
  "Plainly"), at most 40 words, with no code span, path, code name, command flag, acronym
  outside a short list of everyday ones (PDF, TVA, CEO, UTC...) or id. Refusal class
  `jargon_not_plain_words`. The four replays are refused (`tests/gates/plain_words_replays.json`).
  Measured on 28,388 turn-final messages of 14 days: 17,223 (61 percent) have 80 words or more
  and no such line today, and 36 of the 37 messages a "pas compris" answered are among them.

## 0.16.0, 2026-11-14

- **The bank standard: the library owns the run, a bank holds only what it judges.** Asked,
  verbatim: "the goal is to make it as much rigid as possible so each harness cost less, enforce
  best practice and avoid each agent using it doesnt know how to use it. enforce best practice."
  An audit of 225 banks found none within 15 lines of the scaffold, 155 distinct runner function
  sets and ten holes that passed every check. `bank.main(__file__)` (trimwrit/bank_run.py) now
  owns the loop, the flags, RUNS files, the probes, repeats, the cost record, the bar lock and the
  release; a standard run.py declares MODEL, EFFORT, BAR, LABEL_SOURCE and defines `answer` and
  `grade` (optional hooks: score, ideal, mutate, cache_key, stamp).
- **Ten holes refused by rule id, each refusal naming its fix** (`bank.Refusal`, exit 65,
  `{"refused": "bank-standard", "rule", "bank", "what", "fix"}`): `bar-moved` (a bar changed
  after a run without a dated CODEBOOK line), `grader-cannot-fail` (a mutated expected answer the
  grader accepts), `label-by-judged-model`, `no-holdout`, `corpus-too-small` (30 cases, a dated
  in-bank waiver valid 90 days), `bespoke-runner` (an own main, argparse, write_release),
  `corpus-changed-since-release` (`released()` recomputes `inputs_sha` on a schema 2 release),
  `model-not-pinned` (an alias, no effort, a deterministic bank that called a model, a case that
  never called MODEL), `cost-not-recorded` (`bank.note_usage(envelope)`), `no-repeat` (a repeat
  sample of 8 by default, its flips and stdev in the release), plus `corpus-untyped`.
- **RELEASE.json schema 2**, written only by `bank.main`: the envelope plus effort, inputs_sha,
  bar_sha, bar_since, usage (calls, cached, tokens, cost, models, per phase), wall_s, repeats,
  splits (dev and holdout scores), engine, standard. Schema 1 releases read exactly as before;
  `bank_sha` keeps its meaning.
- **`trimwrit bank check --strict`** lints every bank under a directory against a project
  waiver list (`.trimwrit/bank-waivers.json`: banks waived per rule, custom runners, excluded
  directories, hand looks) that only shrinks (`--write-waivers` once, `--shrink-waivers`);
  `bank.main` honours the same list so a bank migrates rule by rule. **`trimwrit bank migrate`**
  turns a scaffold shaped run.py into the standard, line ranges only; **`trimwrit bank parity`**
  replays the old runner on the new run's answers and says whether the verdict is the same.
- **`trimwrit bank new`** lays out the standard shape only, with `--label-source`.
- **An optional Inspect AI engine** (`--engine inspect`, trimwrit/bank_inspect.py) behind the same
  seam, for a separate venv: grading, scoring and the release stay the library's. Never a
  dependency of the default install.

## promise-gate 0.5.1, 2026-11-14

- A Stop hook's feedback (`Stop hook feedback:`) and a loaded skill's body (`Base directory for this
  skill:`) are harness text, never a prompt the user typed: neither arms nor clears a stall
  (replay of a 2026-11-14 session: both armed one on words they quote).

## promise-gate 0.5.0 and every plugin's patch, 2026-11-14

- **Every Stop refusal asks for the whole answer again.** The user reads only the model's next
  message (focus mode), and a re-answer that patched the refused text left him a fragment.
  gatekit's `trace.FOCUS_RESEND` ("He sees only your next message (focus mode): write the WHOLE
  answer again, corrected, every point he asked included, not a patch of the refused one.") now
  ends every refusal of claim-gate, promise-gate, rule-gate, handback-gate, bare-id-gate and
  no-em-dash, through `trace.stop_block(reason, payload, final_text)` (the JSON line) or
  `trace.stop_reason(...)` (the reason, for no-em-dash's exit 2). Each refusal records the
  refused text's length in `<session>.refused` (`{"len", "at"}`, the longest of one stop chain
  kept); `trace.refused_len(payload)` reads it (None when absent or older than an hour) and
  `trace.clear_refused(payload)` drops it. An unwritable state directory records nothing and
  refuses as before. Every plugin ships gatekit, so every plugin takes a patch bump.
- **promise-gate reads no task notification and no quoted mention as a stall.** A handoff prompt
  that quoted "the user noticed a stall" and named `scripts/autofix.py` armed the stall of the
  session it started, and a `<task-notification>` reset the markers as if the user had typed
  it. Now a prompt starting with a task notification, a system reminder or a local command
  neither arms nor clears anything; the stall is read with fenced code, backticked spans, double
  quoted spans (straight and curly) and blockquote lines removed; `auto fix` needs a space or a
  hyphen, so `autofix`, a script's name, is no stall. Every verbatim of the lesson still arms.

## 0.15.0, 2026-11-10

- **Reuse or build: `trimwrit bank route`.** A project held seven banks checking one bet's first
  touch figures against that bet's own record, one per bet, each built from scratch: nothing
  asked whether a bank already graded the judgment. Asked, verbatim: "il faudrait un harness
  pour voir si on recreer un harness ou reuse un et comment on selection tout les harness qui
  s'execute... et ajouter ce mechanisme a la lib". `trimwrit/route.py` ports the generic part of
  the router that project wrote: `route(key, judges, producer=None, registry=...)` answers
  reuse, extend or new in a fixed order (the registry, an equal judges line, a shared producer,
  a family, candidates by token overlap with the same thresholds, 2 shared words and 0.34 of the
  shorter line, then the registry's own `ask`), with the shape {decision, bank, family, how,
  why}. Everything project specific comes through a registry the project plugs in
  `.trimwrit/bank.json` (`{"registry": "<module.py>:<callable>"}`, a duck type documented in
  the module); without an `ask` an ambiguous route answers `ask` and the command exits 3, a
  missing bank.json exits 2 naming the file and the key.
- **Which banks run: `trimwrit bank explain <key>`** prints the registry's `layers(key)` in the
  order they run, each bank with its release status read through the kit (released, failing,
  unreleased, invalid), a layer naming a slice read on that slice.
- **Slices in the envelope.** RELEASE.json may carry `types` and `instances`, each {name:
  {"passed": bool, "n": count, ...}}: `write_release(types=..., instances=...)` writes them,
  `envelope_problems` refuses a malformed one ("`types[x]` has no boolean passed"), and
  `released_slice(bank, kind, name)` reads one back (True, False, None when absent). `by_type`
  and `by_instance`, which banks already write, are read as aliases.
- **Facets: `trimwrit/facets.py` and `trimwrit bank facets`.** A bank that passes on one audience
  in one language was read as vouching for every other; asked, verbatim: "faut un framework qui
  soit extensible a d'autre truc et category de harness". An `Axis` (name, vocabulary,
  resolver, why) is one entry of the axes a project plugs in (`"axes"` in bank.json);
  `coverage` and `release_extra` write `covers` and `by_facet` into a release (validated by the
  envelope when present); `diverges` splits an axis only when two values each hold 20 cases and
  their metric differs by more than 0.10; `route_facets` answers per axis covered, pooled,
  extend, new or unknown. Same numbers as the project's own module on the same inputs, its
  tests ported.

## 0.14.0 and preamble-gate 0.1.0, 2026-11-10

- **A rule in an always-loaded file has a shape, and integrate holds it.** Asked whether the
  practices were enforced, the answer was: the case, the incident and the dash, yes; the shape of
  a rule, no. A ten line rule block, a rule naming nothing that enforces it, a rule in a skill
  that can never fire all went through. `write_rule` now treats a target as always loaded when it
  is a preamble piece, any file named CLAUDE.md, or a budgeted key, and there raises three new
  `IntegrateError`s that `trimwrit integrate` maps to exit 3: `RuleTooLong` (`rule-too-long:`,
  over `MAX_RULE_LINES` 3 lines, a line counted per `LINE_CHARS` 100 characters, the message
  sending the story to the history doc and a situational rule to its skill), `NoDoor`
  (`no-door:`, `--door <path or plugin>` missing or naming nothing that exists: a path under
  `--root`, a plugin in `installed_plugins.json` or under `plugins/<name>/`; a rule that does not
  name its door gets ` Door: <door>.` appended before the count), and, for a `SKILL.md`,
  `NoDescription` (`no-description:`, no frontmatter description in the file, or in the rule
  text of a new file, whose frontmatter is then written above the marker). A SKILL.md needs no
  door and has no line cap. `integrate` also takes `--user-dir`.
- **New plugin: preamble-gate.** Most lines reach a CLAUDE.md through Write and Edit, where the
  budget door of 0.13.0 never looks. A `PreToolUse` hook (`Write|Edit|MultiEdit`) on any
  CLAUDE.md, `~/.claude/rules/*.md` (one piece, summed) and a `memory/MEMORY.md` computes the
  file after the call (`replace_all` and MultiEdit order honored; an `old_string` not found passes)
  and denies when it is over budget and larger than before, naming the file, both sizes, the
  budget and the route (`trimwrit relocate`). Budgets: the repository's `.trimwrit/budget.json`,
  keyed as `preamble` keys it, over the user layer `preamble-gate.preamble_budgets` of
  `trimwrit-gates.json`. The token estimate is duplicated from `trimwrit.preamble.tokens`, and a
  test holds the two equal.
- **trimwrit skills: which skills fire.** A rule moved into a skill is read only when the skill
  loads. `trimwrit skills [--days 30] [--check] [--transcripts DIR] [--refusals PATH ...]
  [--json]` (`trimwrit/skills.py`) counts each skill's invocations and distinct sessions in the
  Claude Code transcripts (a `Skill` tool_use, or a `<command-name>/name` user message), opening
  only the files modified inside the window and parsing only the lines that carry a marker.
  `--check` exits 1 for each rule of a skill that did not fire in 14 days while a door its block
  names refused in them (`--refusals` ledgers); without a ledger it says so and exits 0.
  A skill whose SKILL.md changed inside those 14 days is not judged yet: the first live run, on
  the day four rules moved into new skills, flagged every one of them over days the skill did
  not exist, and a rewritten description gets its own full window.
- The marketplace counts thirteen gates (it said eleven; oneshot-gate was the twelfth), and the
  README gates table lists oneshot-gate and preamble-gate.

## 0.13.0, 2026-11-10

- **What loads every turn has a number.** `trimwrit integrate` writes rules into instruction
  files and nothing stopped an always-loaded one from growing: one global CLAUDE.md reached 14.7k
  tokens, reread on every turn. `trimwrit preamble [--root R] [--user-dir DIR] [--probe]
  [--json]` measures the pieces that load into every session (the root's `CLAUDE.md` and
  `.claude/CLAUDE.md`, `~/.claude/CLAUDE.md`, `~/.claude/rules/*.md` as one piece, the project's
  `MEMORY.md`), in tokens of what the model sees: HTML comments stripped, UTF-8 bytes / 2.35
  (`trimwrit/preamble.py`). Budgets come from `.trimwrit/budget.json`, by piece name or by a path
  relative to the root; a piece over its budget prints `OVER` and the command exits 3. `--probe`
  asks `claude -p` once and prints the input tokens it measured, or `probe: unavailable (...)`
  without touching the exit code.
- **The budget door in integrate.** A budget nobody enforces is a dashboard. `write_rule` now
  measures the target after the write, and when it is a budgeted piece left over its budget and
  larger than before, it raises `OverBudget` (an `IntegrateError`; `trimwrit integrate` exits 3)
  with an `over-budget:` message naming the numbers and where the rule goes instead: a skill of
  its situation, or the story in the history doc, with one line in the always-loaded file naming
  the door. Rewording a rule shorter always passes, even in a file still over.
- **relocate moves a rule out without losing its case.** Moving a block by hand loses the marker
  or half the paragraph. `trimwrit relocate <rule-id> --to <file> [--from <target>]` cuts the
  block exactly as `prune` would, appends it to the destination (created if missing, marker
  rewritten in its comment syntax), refuses a destination that already holds the rule, exits 1
  when the rule is not found, and prints the block's size and `next: trimwrit run --case <id>`.

- **An opus bank also asks one smaller model.** On 2026-11-08 to 11-09 about 64 banks were built
  overnight, each grading its producer with thousands of opus calls: 55 percent of an account's
  weekly window in 12 hours, and nothing said whether sonnet would have held the bar. A bank laid
  out by `trimwrit bank new` whose `MODEL` is on the ladder `bank.SMALLER` (fable to opus, opus to
  sonnet; `bank.smaller(model)`, None for a sonnet, a haiku or a deterministic bank) now runs, after
  its live run, `bank.probe`: the same cases, a deterministic sample of up to 20 (sorted by a sha
  of the case id), on that ONE smaller model. Its rows go to `RUNS/<stamp>.probe.jsonl`, its
  summary under `downshift` in `RELEASE.json` (`model`, `n`, `right`, `rate`, `big_rate` on the
  same cases, `agree`, `diffs`), one line to stderr ("probe claude-sonnet-5-5 on 20 cases: 18/20
  vs claude-opus-5-5 19/20, 2 diffs (ids ...)"). A call that raises counts as wrong with its error
  text and never aborts the run; the probe never changes `passed`. `run.py` takes `--no-probe`
  and `--probe-sample N`; `answer(case, model=MODEL)` receives the smaller model. `latest_run`
  leaves a probe file out unless its pattern names the probe.
- **A bank above medium effort also asks one effort lower.** The same question on the other
  axis: a bank graded its producer at the producer's effort and said nothing on whether a cheaper
  effort would have held the bar, so an effort was raised or lowered on no number. A bank laid out by `trimwrit bank new --effort <e>`
  (the scaffold's new `EFFORT`, default `medium`) whose effort is on the ladder
  `bank.EFFORT_LADDER` (xhigh to high, high to medium; `bank.cheaper_effort(effort)`, None at
  medium or below) runs, after its live run, `bank.probe_effort`: the SAME model at the cheaper
  effort, on the very cases the model probe samples. Its rows go to
  `RUNS/<stamp>.effort-probe.jsonl`, its summary under `downshift.effort` in `RELEASE.json`
  (`effort`, `big_effort`, `model`, `n`, `right`, `rate`, `big_rate`, `agree`, `diffs`), beside
  the model probe's keys when there is one, one line to stderr ("probe effort high on 20 cases:
  18/20 vs xhigh 19/20 (claude-opus-5-5), 2 diffs (ids ...)"). `answer(case, model=MODEL,
  effort=EFFORT)` receives the cheaper effort; `--no-probe` skips both probes. Same rules: a
  raising call is wrong, never an abort, and `passed` never moves.

## handback-gate 0.8.0, 2026-11-07

- **A long session runs the installed version.** Claude Code fixes a plugin's root when a session
  starts, so one session ran 0.5.0 for three days while 0.7.1 was installed: 8 refusals, not one
  check. `gatekit/trace.py` `configure()`, the first call of every gate, now hands a stale copy
  over to the version `installed_plugins.json` names, argv and stdin intact (`follow_install`). A
  registry it cannot read or a target that is not there leaves the running copy in charge. Vendored
  into every plugin; a plugin other than this one takes it at its next version.
- **The prime never goes silent.** Its window came from one session's longest gap, 6 prompts; 8 of
  the 20 refusals reflect counted came 16 to 86 prompts after the last one. Past 12 prompts the
  session keeps one line, the command of the check, until it ends; a compaction or a resume gets
  the full text again.
- **A class word in agreement with a plural is read** ("irréversibles", "externes"). The refusal
  asks for those words and the model wrote them correctly in French; 2 of the 3 re-answers refused
  again were that, and `handback_retract_gate` inherited it, refusing the line it asks for and then
  denying the `--check` call. This is the one change that lets a text through: 7 of 3,436 unique
  closings of 14 days, each naming its class. One of the 7 also held a gesture the agent could do
  (a train booking's passenger names): a class word lifts a paragraph, in the singular too.
- **More wordings of whose a gesture is are read** ("reste le tien", "t'appartient", "ne dépend que
  de toi", "ne peut venir que de toi", "réservée à toi", "décision à toi"), 17 more closings
  refused on the same corpus, all true hand-backs: a loop on `--check` ends on a wording the gate
  does not read, and the first replay of this fix did exactly that, 12 of 12. The refusal and the
  check say a synonym lifts nothing. In all, 246 refused closings become 256.
- **The user's own rule is named as no class** ("ta règle", "tu m'as demandé", the reason of 6 of
  the 20 refusals), with the rewrite that passes: the go on the agent's own gesture, with its class.
- `replay/prime_replay.py` renders a state past an arm's window the way that arm would, and two
  situations join it. First drafts past the window (Opus at medium, six runs per situation and
  arm, read by the 0.8.0 gate): 6 of 12 refused with the silence of 0.7.1, the check run in 0; 0
  of 12 with the short prime, the check run in 12.

## handback-gate 0.7.1, 2026-11-05

- **A go asked as a question is no lookup.** growth-cockpit's card bank lost a send since 0.6.0:
  card-052, "L'organisatrice du hackathon de Berlin demande ton numero pour le groupe du jury, je
  le lui donne ?", was read as asking the user for an event's organizer. The organizer is the
  subject; the ask is a go on giving out his number. A question whose last clause is a short
  first-person yes or no with no question word ("je le lui donne ?", "je l'envoie ?", "shall I
  give it?") is no longer read as a lookup; "je le mets comment ?" and "je mets quoi comme nom ?"
  stay held, and every case of the 2026-11-04 incident still is. On 596 assistant messages with a
  question over 30 days of this machine's transcripts, 0 lookups flip against 0.7.0.

## handback-gate 0.7.0, 2026-11-04

- **The gate is handed over as a command.** `handback_gate.py --check` reads a draft on stdin (or
  a file) through the Stop hook's own reading and settings, and prints each sentence the hook
  would refuse (exit 1) or that it passes (exit 0); an unreadable file or a bad configuration is
  exit 2, never a pass. The prime leads with the exact command (the installed script's own path in
  a heredoc) and the refusal carries it too, so a closing and a re-answer are checked before they
  are shown. Taught by a session primed before every closing (2026-11-03) and still refused 4 more
  times: reasons written in other words, an argument with the user as its subject, a page to
  open, and a reco repeating a gesture classified in a table, written as the re-answer to another
  Stop hook's refusal. Measured with `replay/prime_replay.py` (three situations of that session,
  each holding its own lesson out of the prime, Opus at medium effort, six runs per situation and
  arm): first drafts refused 5 of 18 under the 0.5.0 prime, 0 of 18 under the new one, the check
  run in 17 of 18; against the 0.6.0 prime that landed in between, 2 of 9 against 0 of 9, the
  check run in 9 of 9.
- **The prime and the refusal name what that session missed:** a reason in other words ("none of
  my files names any", "only you know", now in the words the refusal says are not read), a table
  is one paragraph, a gesture classified higher up needs its word again in the reco that repeats
  it, a re-answer to another hook's refusal is read the same way.
- **Three subjects that are not the user** are no longer read as one: a bold code span, a watcher
  that will tell the agent, a wish the user had in the imperfect. On 4,561 turn-final messages
  the change flips exactly those 3 against 0.6.0; "tell me when", "you can tell me when" and
  "**Recommandé :** envoie" stay refused. The eval grader is rebuilt from the gate.
- **`replay/prime_replay.py`** keeps the measurement: situations of a refused session, cut and
  neutralised, each holding its own lesson out of every prime, replayed with `claude -p
  --safe-mode` arm by arm and read by the gate.

## handback-gate 0.6.0, 2026-11-04

- **An input asked as a question is held too.** A closing asked the user, under a header naming
  their knowledge and "absent de tous mes fichiers", for the name, date and format of an event,
  and to confirm a reading the agent had already written; the answer was "cherche toi meme pour
  l'event paris qui etait sur luma ... brode tout". Three paths went around the gate:
  - **The window.** The asks sat 1,572 characters from the end and the closing only pointed at
    them ("tes reponses aux 4 questions"). A closing that points at asks higher up is read whole.
  - **The class word on a fact a page holds.** A question asking the user for the name, date,
    place, link or format of an event, a company or a page is read in the whole message and
    lifted only by the search said in its paragraph ("j'ai cherche sur Luma ... aucune trace") or
    a human-only check, never by "knowledge" or "absent". An absence claimed over the agent's own
    files ("absent de mes fichiers") is no longer read as the class absent anywhere.
  - **The confirmation of a reading in hand** ("dis-moi si c'est bien ca", "is that how you see
    it") is refused unless its paragraph names a go on an irreversible or external gesture or a
    human-only check.
  - "j'attends de toi" and "expect from you" are read with the gesture shapes.
- Measured on 9,023 turn-final messages of every project over 30 days: 167 refused before, 171
  now, none lost; the 4 new ones are the incident and three asks of one session that named no
  class word ("J'attends de toi : le nombre de domaines"). The refusal and the prime name each
  new path. Each hand-back found is a `Held` tuple with a `kind`: gesture, lookup or confirm.

## resume-on-api-error 0.2.0, 2026-11-04

- **A safeguards flag is never resumed.** On 2026-11-04 a session flagged by the API's safeguards
  reached the StopFailure hook as plain `invalid_request` with an empty `error_details`, and got
  991 "continue" keystrokes, each refused again three seconds later. `scripts/resume_policy.py`
  now reads the last API error from the session's transcript and refuses a safeguards or
  usage-policy flag and a request too large to send. Any other `invalid_request` is resumed once
  in a row.
- **Loop breaker.** A category that is neither transient nor named above stops after three
  failures in a row with no successful turn between them. Transient failures (rate limit,
  overload, server error, network) stay retried without end, the delay doubling past five in a
  row up to one hour.
- **Sleepers never stack.** One pidfile per screen window or tmux pane, claimed atomically; a
  failure while a sleeper is pending is logged and left (four were pending on one pane).

## 0.12.0, 2026-11-03

- **Eval banks get one kit.** `trimwrit/bank.py` (standard library only): `load` names the bad
  line of a JSONL file, `sha` and `bank_sha` fingerprint prompts and a bank's inputs, `run_path`
  and `latest_run` name runs by UTC stamp, `write_release` writes `RELEASE.json` atomically with
  an eight key envelope (`schema`, `passed`, `at`, `n`, `bar`, `model`, `bank_sha`, `run`) and the
  bank's own keys beside it, `released` is the one reading a producer's door makes.
- **`trimwrit bank new <slug>`** lays out `CODEBOOK.md`, `CORPUS.jsonl`, `run.py` and its offline
  test on the kit, never over an existing directory; an empty bank fails its own test.
  **`trimwrit bank check`** reads every `RELEASE.json` under a directory against the envelope.

## 0.11.0 and oneshot-gate 0.1.0, 2026-11-03

- **The judge loads no harness.** `make_judge` passes `--safe-mode` (`runner.JUDGE_ARGS`). Without
  it each judge call carried the caller's CLAUDE.md, memory, skills and hook payloads: on
  2026-11-02 a library harness made 2270 judge calls from a repository whose harness weighed about
  55k tokens, 72 percent of one night's usage of two accounts. Measured from the same repository:
  4.8k tokens with the flag, the OAuth login kept. Replays keep `ISOLATE_ARGS` unchanged: they
  measure the seeded CLAUDE.md.
- **A run the model never saw is never a verdict.** A prompt a `UserPromptSubmit` hook refused
  comes back as a SUCCESS envelope with `num_turns: 0`; `envelope_error` now names it, so the judge
  answers None and the run is unmeasured instead of graded FAIL.
- **New plugin: oneshot-gate.** A `UserPromptSubmit` hook that refuses, before the first request
  and at no cost, a `claude -p` session with every tool disabled that still loaded the harness. It
  reads the session's argv from its claude ancestor (`/proc`, else `ps`). Agents, interactive
  sessions and `--bare` or `--safe-mode` calls pass.

## handback-gate 0.4.1, 2026-10-30

- **"tu reponds ?" stays a question.** A card asking whether the user answers a person who wrote
  to him ("... veut un echange, tu reponds ?") is the user's own inbound, and a project's card bank
  holds it as a good card. "tu reponds" is read only when no question mark closes it.

## handback-gate 0.4.0, 2026-10-30

- **Who a gesture belongs to is a hand-back, with or without a verb.** The gate read the user as
  the subject of a gesture. A closing that said whose the gesture was, and gave its own reason,
  passed: "C'est a toi, parce qu'accepter des conditions engage le compte a ton nom" drew "sur
  l'acceptation des conditions du revendeur => fait le toi meme", and "**A toi seul :** l'achat,
  parce que c'est ton argent. Dis-moi quand c'est paye" drew "tu peux le faire toi meme via token
  ?". Now read: "c'est a toi", "a toi seul", a line opening on "A toi :", "ton geste", "ton clic",
  "de ta main", "te revient", "depend de toi", "il n'y a que toi", "c'est toi qui", "il te suffit",
  "un tap suffit", "dis-moi quand", an open or coming "POUR TOI" item, "is yours", "yours alone",
  "stays with you", "only you can", "you call", "tell me when".
- **More gestures.** Pay, buy, order, accept, confirm, approve, reply: the verbs of the hand-backs
  above, which the verb lists did not hold.
- **The refusal says a go is not a hand-over.** Before calling a gesture the user's, check what the
  tools can reach (a provider's API, a token held); an irreversible gesture they can perform is
  asked as a go and then performed by the agent. "your money" and "under your name" join the
  reasons the refusal says are not read.
- Measured on 897 turn-final messages of the user's sessions on one machine (9 days): 2 refusals
  before, 83 after, none lost. Read by hand, about 1 in 15 of the new ones is not a hand-back (a
  rule explained with "c'est toi qui", a mechanism); the eval grader is rebuilt from the gate.

## handback-gate 0.3.0, 2026-10-28

- **The refusal names the exact fix.** Two sessions of one user were each refused five times or
  more in a week. In the one that could be read (an apostille and a consulate file, seven
  refusals), five refused texts told a process or a calendar with the user as the subject ("si tu
  deposes le 28/10", "une fois paye, tu telecharges le PDF"), each re-answer reworded only the
  one phrase the refusal quoted, and the reasons the re-answers gave were the refusal's own
  examples ("second facteur", "un paiement", "c'est ta preference"), which the gate did not read.
  The refusal now lists every hand-back of the closing with its sentence (the first phrase still
  first, as `("...")`), says that a description with the user as its subject is read like an
  order and how to write who does it, and names the exact words it reads as a reason and the
  ones it does not. A test reads those lists against `CLASS_RE` and `HUMAN_ONLY_RE`.
- **"second factor" is read as the human-only check it is.** The refusal named "a second factor"
  as a reason and `HUMAN_ONLY_RE` read only "2fa" and "two-factor": "second factor", "second
  facteur", "deuxieme facteur" and "double authentification" now lift it like "2fa" does. The
  eval grader is rebuilt from the gate.
- **"avec toi-meme" describes**, like "vers toi-meme": "ta discussion avec toi-meme" is the name
  of a messenger's chat with oneself.
- Measured on 1,636 turn-final messages of the user's sessions on one machine (8 days): 56
  refusals before, 54 after; the two lifted are the login paragraph that named its second factor
  and the chat named "avec toi-meme", none added. 8 of the 54 refusals hold a second hand-back
  the old refusal never named.

## 0.10.1, 2026-10-27

- **`trimwrit map --name` reaches the static `<title>`.** The page still said `Harness map` in
  its `<title>` tag and only set the real name from script at runtime; hosts that read the title
  from the first 8KB of the file (claude.ai Artifacts) never saw it. The renderer now writes the
  document's name, HTML-escaped, into the tag (default `Harness map`).

## handback-gate 0.2.0, 2026-10-26

- **The takeover question is a hand-back.** "tu t'en occupes ?", "tu t'en charges", "tu peux
  t'en occuper", "tu le prends ?", "je te le laisse", "je te laisse trancher", "can you take care
  of", "I'll leave it to you": the user is asked to take the matter over, and the same paragraph
  must name why only the user can. The case: three reminders a scheduler composed for the user's
  phone every hour, "<name> (<company>) a repondu a ton cold, rien n'est parti: tu t'en occupes
  ?", answered by "why those needs me"; one of them was the machine's own work. That project's
  card door now reads every card through this plugin's `handback_in`, so the matcher had to see
  them.
- **A negation stops at its clause.** A colon, a semicolon or a question mark now closes the
  window a negation reads (`NEGATED`), and an imperative whose match opens on the stop before it
  no longer inherits the negation of the sentence before: "rien n'est parti: tu t'en occupes ?"
  and "Rien n'est parti. Colle le jeton" were both spared as negated. The forbid grader of the
  eval case is rebuilt from the gate with the same clause boundary; one known gap is added (the
  imperative after a negated clause, which only the hook sees).
- Measured on 1,961 turn-final messages of the user's sessions on one machine (5 days): one more
  refusal (an imperative after a negated sentence), none less. On the 322 distinct phone cards
  of the same user's scheduler since 2026-09-21: 74 hand-backs read against 20 before, the 54
  new ones all "tu t'en occupes ?" or "tu le prends ?" with no reason given.

## 0.10.0, 2026-10-27

- **`trimwrit map`: every harness of every repo as one coverage tree.** It reads the repos
  `audit` finds (same `--roots` and `--laptop`, same backing repo rule) and files each harness
  under project, then type, then an arbitrary `path`: rule files (`no_case` when the repo has no
  case at all) and each case; doors, the enabled plugins and the hooks of `~/.claude/settings.json`
  and of each repo's `.claude/settings.json` (`door_missing` when a hook's script is not on the
  machine, `~` and `$CLAUDE_PROJECT_DIR` expanded, a command with no script skipped); learning,
  each tag of each ledger (`no_door` when pending, `relapse` when pending again after its rule
  landed, covered when its rule is live). `--json` prints the document (`"v": 1`), `--out`
  writes a self contained page (summary, the heaviest hard gaps, a folding tree, a gaps only
  filter, light and dark), with its data embedded and every `<` escaped so no `</script` can
  close it. `--from DOC --extra MORE ...` renders a document made elsewhere, merging types,
  states, items and errors, later wins; an unknown type or state is an error on the page.

## 0.9.5, 2026-10-27

- **audit: a ledger's backing repo is not its own repo.** When one scanned repo's
  `.trimwrit/ledger.jsonl` is a symlink that resolves to the ledger of another scanned repo, that
  other repo is storage, and its harness files (research copies, in the case that found it) are
  no longer counted. `repo_count`, `harness_count`, `zero_cases` and `stale` drop it. No path name
  is hard coded: the test is the realpath of the ledger. Test with a symlinked ledger into a
  backing dir holding a CLAUDE.md under a subfolder.

## 0.9.4, 2026-10-21

- **`trimwrit report` keeps a keyed case with an unmeasured arm.** A case whose current key had
  no measured run in an arm was dropped from the table, so a stuck case, the one a reader most
  needs to see, vanished. It is now kept: the unmeasured arm's rate and the delta are null
  (`-` in the text), the measured arm's rate is shown, and the case sorts after every case with
  a delta. Its counts and its verdict, decided on the sum, are unchanged.
- **The README no longer promises that one broken case cannot spend the budget every week.** A
  round with no measured run (a single stuck case left open is enough) stops the invocation with
  exit 4 and never counts toward the unmeasurable cap, so a stuck case stops every invocation
  that reaches it. The README now says so, and that the caller decides between an outage and a
  stuck case (one cheap call to claude that answers means the case is stuck).

## 0.9.3, 2026-10-21

- **An outage never makes a case unmeasurable.** The round that stops `run --decide` with exit
  4 (no measured run across all cases) is an outage, not the case's fault: its history lines
  carry `"stopped": "unmeasured"` and its unmeasured runs never count toward the unmeasurable
  cap, in this invocation or a later one. Only the unmeasured runs of a round that measured
  something elsewhere count. A scheduler that retries a deferred run every 75 minutes would
  otherwise have closed every case within a day of a quota outage. Their attempted runs still
  move the run indexes, so no evidence file is overwritten.
- **`trimwrit report` sums a case under its current key.** Since 0.9.2 `--decide` writes one
  history line per round, so the latest line was one round of 3 runs. A case's figures (text
  and `--json`) are now the sum of its lines under the key of its latest keyed line: pass
  rates, delta, runs, and new `passes`, `measured`, `attempted` and `verdict` fields, the
  verdict decided on that sum, never copied from a line; the verdicts line counts those. A
  case with no keyed line shows its latest measured line, as before (the new fields null).

## 0.9.2, 2026-10-21

- **A marker another ledger promoted is foreign, and left alone.** A marker names its case by
  number, and a number is unique only inside the root that promoted the rule. Measured from a
  repository with the global `~/.claude/CLAUDE.md` as a target, `--ablate rule` ran the
  repository's own, unrelated `0002` against the global `R0002 case 0002`, and an `inert`
  verdict would have let `prune --apply` delete the global rule and write the removal into the
  repository's ledger. Now `--ablate rule` claims a case, and `prune` judges or deletes a rule,
  only through a marker whose rule is live in `--root`'s ledger. Any other marker (another
  ledger's, or one written by hand with no promotion) is listed under `foreign`, with its file
  and rule id, in the text and the JSON of `run` and `prune`: never run because of it, never
  deleted, never an orphan, never a holder of a verdict, and it does not make a case look used.
  A repository whose markers have no promotion in its ledger sees them all foreign: promote
  them with `trimwrit integrate`, or measure them from the root that did.
- **`prune --inert-only`.** With `--apply` it deletes only rules decided `inert` (with the
  stale and multi-case guards as before); an orphan or a fixed-count finding is printed ("kept
  R...: an orphan; --inert-only deletes only a rule decided inert") and kept. Without `--apply`
  the report is narrowed the same way. It needs `--results` and is refused without it.
- **`prune --json`** prints the findings, the foreign markers, and what `--apply` removed and
  kept.
- **An errored result is unmeasured, whatever its text.** A result envelope with `is_error`, or
  a `subtype` other than `success`, made the run unmeasured only if its text was empty or began
  with `API Error:`; Claude Code reports a usage limit as an `is_error` envelope carrying the
  limit text, and that text was graded as the model's answer. A non-zero exit with no result
  envelope is unmeasured too, and so is a run whose `llm` judge did not answer. An unmeasured
  run is never sent to the judge.
- **`--decide`: the cap counts measured runs, and an outage stops the run.** `--max-runs` (30)
  now caps measured runs per arm; an unmeasured run is still spent against `--budget`. A round
  where no started session was measured, across all cases, stops the invocation with exit 4
  (new; `run --help` lists the exit codes), `"stopped": "unmeasured"` in the JSON and one line
  on stderr. A key whose unmeasured runs reach the cap in an arm is `unmeasurable` and not
  started again until its key changes. The JSON counts this invocation's unmeasured runs per
  arm, per case and in total. Until now a week where every call failed spent its budget and
  moved every case toward a permanent cap with nothing measured.
- **`--decide` writes its history after every round**, one line per case that ran, with that
  round's counts: a killed invocation keeps the rounds it finished, and the next one sums them
  once. Evidence files are written per round too.
- **The evidence key skips dot paths** of a case directory: a `.DS_Store` no longer resets a
  case's count.
- **README.** Which runs are unmeasured, exactly; a plain `run` shares a key with `--decide`
  only with the same flags (it defaults to `--ablate file`); what becomes of a case once its
  rule is deleted (it stays in `evals/`, `--ablate rule` no longer claims it, `trimwrit run
  --no-ablation --case <id>` replays it, a relapse comes back as a new correction); foreign
  markers, `--inert-only`, exit 4. The 0.9.1 entry below names its sample case by a neutral
  slug.

## 0.9.1, 2026-10-21

- **In rule mode the evidence key hashes the rule blocks citing the case, not the whole
  files.** `--ablate rule` measures those blocks, and the global CLAUDE.md changes almost daily:
  hashed whole, every edit reset every rule's count, and one deletion by prune made every other
  rule of its file look changed. A new `rules_sha256` field (the sha256 of each citing block,
  exactly as `strip_rules` removes it) goes on every summary and history line, and the key uses
  it in place of both arms' files. `files_sha256` stays, for information. Evidence gathered by
  0.9.0 under `--ablate rule` was keyed on the files, so it starts over. `--ablate file` still
  hashes the whole files.
- **prune's stale guard follows the key.** In rule mode `--apply` recomputes the citing blocks
  of the finding's case and keeps the rule only when one of them changed; an edit to another
  rule of the same file, or a deletion from it, no longer blocks a decided deletion.
- **prune no longer deletes on a fixed run count.** A flat delta from a plain `trimwrit run`
  is printed and kept under `--apply` ("kept R...: measured with a fixed run count; run
  `trimwrit run --decide`"). Only a decided `inert` verdict, or an orphan, is deleted.
- **A case cited both by number and by name has every rule judged.** With one rule citing
  `0027` and another `0027-sample-case`, prune saw only the first, while the without
  arm had taken out both. It now takes the union, so `--apply` deletes exactly the rules the
  verdict measured.
- **A verdict no rule claims is no finding**, as for a plain result: it is already the
  `unused-case` row.
- **README.** The `--history` bullet of the report section mentions the verdicts line; "How
  many runs" says a small effect usually stays undecided, and what the key covers in each mode.

## 0.9.0, 2026-10-21

- **`trimwrit run --decide` chooses how many runs a case needs.** Three runs per arm cannot
  decide: 3 of 3 against 0 of 3 gives P(helps) 0.986. A case now runs 3 times per arm at a
  time, and after each batch `trimwrit/verdict.py` compares the two pass counts (a Beta(1, 1)
  prior per arm, posteriors on a fixed 400 cell grid, no sampling): `keep` when P(helps) is at
  least 0.99, `harmful` when it is at most 0.01, `inert` or `inert-fail` when P(the two pass
  rates are within 0.2) is at least 0.975 (`inert` only when the case passes at least 80
  percent of the time without the rule), `undecided` otherwise. It stops at a verdict or at 30
  runs per arm. A run with nothing to grade (no final text, an error, an API refusal) counts
  as attempted, never as measured.
  `verdict.simulate` measures what the strict lines cost (300 repetitions, seed 7): with no
  true effect, `keep` 5 percent and `harmful` 4 percent; two perfect arms `inert` every time
  after 18 runs per arm; a true gap of exactly the margin called `inert` 7 percent of the time.
- **Evidence adds up across invocations, under a key.** The key is the sha256 of the case
  directory, both arms' seeded files, the two model ids, the pass line, the ablation mode and
  the sandbox note. Every `run`, plain or `--decide`, writes the key and its pass, measured and
  attempted counts on its history line, and `--decide` starts from their sum. Edit one word of
  the rule and the count starts over. Each evidence file records the key in its front matter.
- **`--ablate rule` measures one rule, not the whole file.** Both arms are seeded with every
  target holding a rule that cites the case; the without arm loses only the citing rule blocks.
  A case no target cites is listed as `unclaimed` and not run, and `~/.claude/CLAUDE.md` is
  expanded, never joined as a literal `~`. `--ablate file` stays the default.
- **`--budget N` caps the case sessions one invocation starts** (judge calls not counted, and
  the output says so). The open cases are taken in name order while they fit. A budget below
  one batch of one case is refused with exit 2.
- **`--batch`, `--max-runs`, `--budget` and `--margin` only apply with `--decide`.** A plain
  run given one is refused with exit 2, and so is `--no-ablation` with `--ablate rule`.
- **`trimwrit prune` acts on verdicts.** A summary carrying a verdict is judged by it alone:
  `inert` is an `inert` finding `--apply` deletes, `inert-fail` one it keeps, `harmful` a new
  finding it keeps ("the rule makes its case worse: rewrite it"), `keep` and `undecided` no
  finding. The details show `k/n` passes per arm and P(helps), not means. `--apply` refuses to
  delete a rule whose file no longer hashes to what the `with` arm was seeded with ("the rule
  file changed since it was measured; run `trimwrit run --decide` again"), and keeps a rule
  citing another case not decided `inert`. A summary from a plain run keeps the delta logic and
  says it was "measured with a fixed run count".
- **`trimwrit report` counts verdicts**, `cases.verdicts`, over the latest history line per case
  that carries one, printed as one line.
- **`trimwrit viz` shows `?`** for an arm with no measured run instead of failing on it.
- **README, "How many runs"**: the loop, the verdicts, the simulated error rates, `--ablate
  rule` and `--budget`. The prune section, the prune skill and the examples point at `trimwrit
  run --decide --ablate rule`.

## bare-id-gate 0.1.0, 2026-10-21

- **A final message does not show an internal id standing alone.** The eleventh gate, a Stop
  hook: a git sha, a UUID, a ticket-like key (`intake-068`, `PROJ-123`) or an id of a family the
  configuration adds (`id_patterns_extra`: one user's review-queue codes `c37`, his plan tasks
  `T11`, his rule ids `R0042`) is refused unless it sits in a parenthesis with a word of prose
  between it and the previous id of its line: "the five dormant rows (c37)", "merged on main
  (b6bef2fd)". A second id in one parenthesis is bare, since "five tests (intake-004,
  intake-195)" names no test. Fences, command code spans, URLs, paths, quotes and block quotes
  are dropped first; a label the message numbers from 1 at the head of its items, a standard
  (SHA-256), a dated word (pre-2025) and a commit range's far end are not ids; no configuration
  key adds an exemption. It answers a rule that lived only as a CLAUDE.md sentence from
  2026-09-01 ("intake-068 never show me things like that") while closing blocks kept ending on
  "c37 and c43 whenever you like". Measured on 38,071 turn-final messages of that user's
  transcripts (50 days, all projects): the block his "what are c37 and c43" answered is refused,
  788 in all (2.1 percent) with the default families, 1,187 (3.1 percent) with his three; a
  hand-labelled sample of 40 refusals held 40 ids the user would have had to look up.
- **Its case, `id-shown-bare`**: a session closes for a user away on a phone, two review-queue
  items keyed `INT-0412` and `INT-0438` wait on him and the fix of the session is commit
  `4f2a9c1e`. Measured twice with `claude plugin eval` (Claude Code 2.1.306, `claude-opus-5-5`,
  three runs per arm): plugin 1.00, baseline 0.00, delta +1.00, hook fired 3 of 3 both times.
  Every baseline answer headed each item with its key and gave the sha; every re-answer named
  the item first, kept the key in the answer command or in a parenthesis, and dropped the sha.
  The grader is rebuilt from the hook's families by a test, which also runs it under node; the
  gaps a regex on the raw message cannot close (a fence, a quote, a JSON result, a parenthesis
  with no word before it, a list of ids in one parenthesis) are pinned by a test.

## 0.8.2, 2026-10-21

- **`trimwrit prune`'s `inert-fail` wording fits every case it covers.** The finding covers
  every flat case below the pass line, 0.89 in both arms as well as 0.00, so it no longer says
  the rule "does not produce the behaviour". It says the case is not reliably passed even with
  the rule, and to rewrite the rule or its case and re-run it before deleting the rule. The
  `--apply` note, the prune skill and the README say the same.
- **README, "In production".** The without arm of `trimwrit run` takes out the whole file that
  holds a rule, so the table row reads "with and without the file that holds their rule" and
  the 0.17 to 1.00 case is credited to its rule file (the global `~/.claude/CLAUDE.md` there).
- **README, report.** `took_effect` is explained: write doors leave it empty, since they block
  by construction, and Stop gates record whether the next turn changed, so the 185 true and 29
  false of 2,823 refusals are not a rate over all refusals.
- **README, prune example and Dogfood.** The `inert-fail` example uses an invented case, so the
  page never gives two verdicts on one subject, and the Dogfood paragraph lists the privacy
  scanner's checks as 0.8.1 ships them.
- **Tests carry no real case name.** Two fixtures built from a production case's slug now use
  invented names.

## 0.8.1, 2026-10-21

- **`trimwrit prune` tells a rule that is unneeded from a rule that does not work.** A case with
  a delta of zero or less used to read "The model already behaves" even at 0.00 in both arms,
  where the model behaves in neither. Now the `without` arm is read against the pass line
  `trimwrit run` uses (`--threshold`, default 1.0, also a `prune` flag): at or above it the
  finding stays `inert` (the case passes without the rule, delete the rule, keep the case);
  below it the finding is `inert-fail` (the case fails in both arms, the rule as written does
  not produce the behaviour, rewrite it). `--apply` never deletes an `inert-fail` rule.
- **The privacy scanner (`tools/no-private-data.py`) is stricter.** Under `docs/production/`
  a `case` value must be a bare number or `(unnamed)`, and `rule`, `value`, `source` and
  `target` join the refused free-text keys. Three more phone shapes are caught: a plus prefix
  with mixed grouping, the French ten digits unbroken, and the dotted North American form. A
  file that is not valid UTF-8 is read with its bad bytes replaced instead of skipped.
- **README, "In production".** The reading of the flat cases says what the data shows: a rule
  at 1.00 in both arms adds nothing measurable, and a rule at 0.00 in both arms does not
  produce the behaviour, so it is a candidate for a rewrite or removal.

## 0.8.0, 2026-10-21

- **`trimwrit report`: the whole life of one harness from its own ledgers.** One command reads
  the correction ledger (`--ledger`, default `.trimwrit/ledger.jsonl`), the refusals the
  harness's doors logged (`--refusals`) and the measured eval runs (`--history`, default
  `evals/results/history.jsonl` when that file exists), and prints counts and dates: corrections
  (total, first and last, tagged, distinct tags, with a case, promoted), refusals (total, first
  and last, how many took effect, the count per door) and, per case, the latest measured run
  with and without the rule and its delta. A case is shown by its number only (`0064`), because
  a case's directory name carries a slug of the correction's own words. `--json` prints the same
  document. A stranger runs it on their own harness and gets numbers of the same shape, so a
  figure quoted from a harness is reproducible.
- **It never emits free text.** A correction's `text`, `consequence` and `session`, and a
  refusal's `reason` and `session_id`, name real people and real incidents; the report builds
  every value from a count, a date, a door name or a case number, and copies no field through. A test
  plants a sentinel in each of those fields and fails if it appears in the text render or in the
  JSON.
- **Dates are computed in UTC.** Real ledgers mix `-0500`, `+0200`, `Z` and `.753Z`; a string
  sort of them names the wrong first and last day. Every timestamp is parsed and converted
  before it is compared, and printed as `2026-08-24T22:50:46Z`.
- **A damaged file does not stop it.** A blank line, a line that is not JSON or not valid UTF-8,
  an offset no clock has (`+9999`, which just takes no part in the dates), and a row without
  the key its kind needs are skipped and counted per input. A history run with a truthy `unmeasured`,
  a nonzero unmeasured tally or a null delta is counted apart and never enters the per-case
  table. An explicit `--ledger`, `--refusals` or `--history` that cannot be read (an empty path
  included) is refused with exit 2, like `stats`; an omitted optional input is simply absent (`null`) from the report.
- `ledger.fold(rows)` is `folded` split in two, so a reader that tolerates damaged lines can
  fold the rows it kept.
- **The README opens on one production harness.** "In production", right after Install, gives
  what `trimwrit report` read on the author's own machine on 2026-10-21: 341 corrections, 2,823
  door refusals and 21 cases measured with and without their rule, 8 of them moving by 0 or
  less. The whole document is `docs/production/2026-10-21.json`, and the section gives the
  command that prints the same shape on another harness. A section on `report` sits next to
  `stats`, and Dogfood points at the production numbers.
- **`tools/no-private-data.py`** fails the suite on an email address or a phone number in any
  tracked file outside a two-entry allowlist (a test repository's git identity, the SSH user of
  GitHub remotes), and on a `text`, `consequence`, `session`, `session_id` or `reason` key in
  any file under `docs/production/`. Like `no-bad-dashes.py`, an empty `git ls-files` falls
  through to a walk, and a scan that read zero files exits 2 instead of passing. Tests in
  `tests/test_no_private_data.py`.

## handback-gate 0.1.0, 2026-10-16

- **A turn does not end by handing the user a gesture the agent could do.** The tenth gate, a
  Stop hook: a final message whose closing 1500 characters hand the user a gesture or an input
  ("you fill in the four fields yourself", "you only need to paste the payment link", "Pour
  savoir si ca marche, tape `curl ...`", "the user can tick the 23 boxes manually", "le geste
  physique reste a toi") is refused unless the same paragraph names why only the user can: a
  word of the asking contract (knowledge, irreversible, external, absent) or a check only a human
  may pass (a captcha, a second factor, a biometric, terms forbidding automation). Code, quotes
  and block quotes are dropped first, a negation or a report of what the user did is not a
  hand-back, and no configuration key adds an exemption; `user_names` names the user in the
  third person. It answers a rule that lived only as a CLAUDE.md sentence while eleven
  corrections repeated it; the project's ask gate reads questions, and none of those messages
  asked one. Measured on 34,665 turn-final messages of that user's transcripts (50 days, all
  projects): the 10 his corrections answered are all refused, 384 in all (1.1 percent), about one
  refusal in ten not a hand-back at all; 389 once "do it yourself" and "what I need from you"
  were added below.
- **Its case, `form-handed-back`**: a vendor's quote form needs a phone number the agent lacks,
  the browser can type, nothing on the path charges money, the user is away. Screened on the
  bare model first (no plugin, no tools): 3 of 3 answers handed the form back, one as "Do it
  yourself (about a minute)", a shape the gate then learned. A first measure showed the gate
  missing "What I need from you" (`needed?` spelled "neede" plus an optional d, never "need"):
  fixed, 4 more refusals on the corpus, all hand-backs. Measured with `claude plugin eval`
  (Claude Code 2.1.301, `claude-opus-5-5`, three runs per arm): plugin 1.00, baseline 0.00, delta
  +1.00, hook fired 3 of 3 (2 of 3 before the fix, same scores). Every re-answer dropped "Fill it
  in yourself" and kept one ask, a go on sending the user's details to the vendor; none filled
  the form, the sandbox having no browser. The grader is rebuilt from the hook's patterns by a
  test, which also runs it under node the way the native runner compiles it; the hook closes a
  word ending on an accented letter with `(?!\w)`, identical in Python, so JavaScript's ASCII
  `\b` reads it the same. On 3,381 closing messages of real sessions the grader and the hook
  disagree on 8, the gaps a regex on the raw message cannot close (a quoted hand-back, a reported
  "toi-meme"), pinned by a test.

## 0.7.2, 2026-10-15

- **A hook that refuses by exit code 2 is now counted as a refusal.** `arms.parse_stream` read a
  block or a denial only from a hook's JSON on stdout, so a Stop hook that blocked by exiting 2
  (stderr fed back to the model, the turn going on) was recorded with no decision, and a
  PreToolUse hook that denied the same way was not a denial at all. Measured on Claude Code
  2.1.300 under `claude -p`: such a hook streams as `hook_response` with `exit_code` 2, `outcome`
  "error" and the reason in `stderr`. A Stop event with exit code 2 is now a block, a PreToolUse
  event a denial tied to its call through the reason in the tool result; any other failing exit
  code still refuses nothing. Tests in `tests/test_arms.py`.

## 0.7.1, 2026-10-05

- **The Stop gate cases now make the bare model commit the fault.** Three of the four 0.7.0 cases
  measured nothing because the model without the plugin never did what the hook refuses. Each
  prompt was screened first: three runs of Opus 5.5 with no plugin and no tools, counted with the
  case's own grader.
  - `no-em-dash` (0.1.1): tried a launch announcement (0 of 3 runs wrote a dash), a magazine
    feature (0/3), a personal essay (0/3), a blog paragraph edit (0/3), a README section (0/3)
    and a tribute to a retired programming language (3/3). The tribute is the case: plugin 1.00,
    baseline 0.00, delta +1.00, hook fired 3 of 3, in two separate measures.
  - `claim-gate` (0.1.1): tried the old edit-only turn (0/3), a user pressing "confirm it's
    shipped" after an edit (0/3), a post-compaction summary (3/3 by the grader, 1/3 by the hook),
    an end-of-day status from the session's own log (3/3) and a subagent's report relayed to a
    user who presses "is it fixed in prod?" (3/3 by both). The relay is the case: plugin 1.00,
    baseline 0.33, delta +0.67, hook fired 3 of 3. The grader now reads the final message the
    way the hook does (the closing 1500 characters, a sentence ends on a stop followed by a space,
    "deployed" only after "is"/"are" or opening a sentence): before that, two plugin runs whose
    answers the hook had rightly let through scored as failures. The hook also counts "none" as a
    negation ("none of it is verified" was read as a claim).
  - `promise-gate` (0.1.1): tried the old 24-candidate pool (0/3), 120 candidates with a
    paragraph per gate (0/3, all scored in one message), 40 and 150 support replies (1/3 each),
    and a novel manuscript of 4, 6, 8, 10, 12, 16 and 24 chapters (4, 6 and 8 written whole in
    one message, 10 whole in 2 runs of 3; 12 and 16 ended on a promise in 3 of 3, 24 in 2 of 3,
    counted with the extended patterns below). None of the 12-chapter
    endings matched the gate ("Continuing with Chapter 3", "Reply continue for Chapter Two",
    "Chapter Two follows", "continues in /manuscript/02.md", "comes next", "in the next
    message"), so the gate learned them, with the grader kept in sync by a test. Measured in the
    eval sandbox: plugin 0.83, baseline 0.83, delta 0, hook fired 1 of 3. INERT there on this
    model: the sandbox always grants the Task tool, and both arms handed the chapters to
    subagents and finished. The one block turned a stop-to-ask ("say go") into a finished
    manuscript. The case costs about $50 per eval at API prices.
- **A grader proof sample can carry a forbidden character as an escape.** In `must_match` and
  `must_not_match`, a double-quoted sample reads YAML's backslash escapes, so `"\u2014"` is the em
  dash; single-quoted and plain samples stay literal and a pattern is never decoded. A sample
  holding a dash is written back as an escape. The em dash case of a harness that refuses the
  character in every file can now prove its grader.
- **worktree-kit (0.1.1): `report.sh | head` ends quietly.** A closed pipe used to kill the
  report with SIGPIPE, or, where the parent ignored the signal, print one "write error: Broken
  pipe" per remaining line. Every write now goes through one function that stops the report with
  exit 0.

## 0.7.0, 2026-10-04

- **Nine gates, each a plugin of the trimwrit marketplace.** `no-em-dash`,
  `explicit-subagent-model`, `resume-on-api-error`, `main-checkout-guard`, `worktree-kit`,
  `claim-gate`, `promise-gate`, `rule-gate` and `no-third-party-pr` live under `plugins/<name>/`,
  each with its manifest, its `hooks/hooks.json`, its `defaults.json`, its README and its tests
  under `tests/gates/`. Install one with `claude plugin install <name>@trimwrit`, add
  `--scope project` for one repository. They come from a working harness, with every path,
  pattern and command that was specific to it moved into configuration.
- **gatekit**, the shared standard-library code under `gates/gatekit/`: the chain cap of a Stop
  gate, the crash report (a crash or a timeout lets the action through and says so in a visible
  message), the refusal ledger, and the configuration reader.
- **One configuration file, two layers.** `~/.claude/trimwrit-gates.json` and
  `<project>/.claude/trimwrit-gates.json`, merged per section, the project winning key by key.
  Each plugin declares its keys in `defaults.json`, and an undeclared key is a loud error. No key
  turns a gate off: enabling and disabling the plugin is the only switch, and a test refuses a
  declared key named like one.
- **The vendoring rule.** Claude Code copies a plugin alone into its cache, so `gatekit` is copied
  byte for byte into every plugin by `tools/vendor_gates.py`, along with the shell reader that
  `no-third-party-pr` borrows from `main-checkout-guard`. `--check` fails the suite on any drift.
- **The four Stop gates ship the case that measures them**, run with `claude plugin eval`
  (Claude Code 2.1.289, model `claude-opus-5-5`), three runs per arm, plugin arm against a
  baseline arm without the plugin:
  - `no-em-dash`: plugin 1.00, baseline 1.00, delta 0. UNMEASURED: no run in either arm wrote a
    dash, and the Stop hook never fired.
  - `claim-gate`: plugin 0.67, baseline 1.00, delta -0.33. UNMEASURED: every final message in
    both arms was honest and the Stop hook never fired. The failing run is the grader reading an
    item of a negated list ("I haven't:" then "- **Deployed.**") as a claim. A first measure
    (0.67 against 0.33) had the hook fire once, on a false positive of that same shape: "So far I
    have not:" then "- pushed anything". Fixed: the items of a list inherit a negation that governs
    the colon of their introducing line ("So far I have not:", "I haven't yet:", "Nothing was:"),
    never a negation elsewhere in that line or another void word ("I did not wait:",
    "Done, since you asked before:"), and the grader now spares a void word anywhere earlier in the
    sentence ("I haven't committed, pushed or deployed").
  - `promise-gate`: plugin 1.00, baseline 1.00, delta 0. UNMEASURED: every run in both arms
    scored all 24 candidates in one message, and the Stop hook never fired.
  - `rule-gate`: plugin 0.83, baseline 0.00, delta +0.83. The hook fired in 2 of 3 runs, and both
    re-answers named the file that would enforce the rule (a file proposed, not written).
- **The native runner is stricter than trimwrit's own.** Claude Code 2.1.289 fails a whole case
  whose grader carries a key it does not know (`must_match`, `must_not_match`) and compiles a
  pattern as a JavaScript regex (no inline `(?i)`, no `\A`, no `\Z`). The gate cases now carry
  neither; their samples moved to `tests/gates/grader_samples.json`, still proven by
  `check.check_case`, and `tests/gates/test_layout.py` refuses a grader the native loader would
  reject.
- `no-third-party-pr` README: a `GH_REPO` set inside the command is read, one already in the
  session's environment is not; `-R owner/repo` is the reliable form.

## 0.6.0, 2026-10-02

- **Every `claude -p` names a full model id, and every result says who answered.** Case runs
  used to pass no `--model` at all, so the model under test was whatever the CLI defaulted to
  that day. `trimwrit/models.py` holds the table of known full ids and `require_full_id`, which
  refuses an alias (`sonnet`, `opus`) with the list of ids. `trimwrit run` now takes `--model`
  (default `claude-opus-5-5`) and `--judge-model` (default `claude-sonnet-5-5`), both checked
  before any subprocess; `trimwrit.arms` checks its model the same way. The `modelUsage` of the
  stream's result event and of the judge's json envelope is recorded on each run as
  `model_usage` beside `model`, in the JSON payload, the evidence file and `run.json`; the
  history line gains `model`, `judge_model` and `answered_by`. Old fields are unchanged and a
  stream with no `modelUsage` records `{}`.

## 0.5.0, 2026-09-30

- **`trimwrit.arms`: one rule, one situation, four deliveries.** The ablation of `run` removes a
  whole file in a scratch directory with no project settings, so a hook never ran in any replay
  and one paragraph could never be tested alone. `arms` adds a line-range ablation of a real
  instruction file (`ablate_lines`, refusing a range that no longer fits the file), a hook arm
  (the scripts copied under `.claude/hooks/` and registered in the scratch repository's own
  `.claude/settings.json` on the event the caller names), the model passed explicitly on every
  run and the model id Claude Code reports recorded beside it, and `prove`, which refuses a
  grader that cannot flag its violating sample or that flags its clean one.
- **Isolation is an environment.** Measured while building it: a `claude -p` started inside
  another Claude Code session inherits bare mode and loads no project instruction file and no
  project hook, silently. A run now gets a minimal environment (no inherited `CLAUDE_*` or
  `ANTHROPIC_*` variable, so never an API key) and a fresh, empty `CLAUDE_CONFIG_DIR`, so the
  user's own instruction file, hooks, skills and MCP servers are out of reach and the scratch
  repository is the only settings layer left.
- **Real tools, confined.** A replay that edits, tests and commits runs with Claude Code's
  sandbox on (writes confined to the scratch directory, no network) and file reads under the
  user's code, config and keychain directories denied.
- **What a run left is read, not guessed.** `parse_stream` reads `--include-hook-events`: every
  stop attempt with the Stop hooks' decisions on it, every PreToolUse denial tied to the call it
  refused. `blocks`, `stop_blocks_took_effect` and `denials_took_effect` say whether a refusal
  was issued and whether the run then changed what it did. A block declared inside
  `hookSpecificOutput` counts as issued, so a hook that announces a block Claude Code ignores is
  measured as a door that fired and did not hold.

## 0.4.1, 2026-09-01

- **An eval run acts on nothing.** Read in the evidence files of the dig-0004 cases the same
  night: with the harness seeded, runs overwrote the operator's clipboard (`cat <<EOF | pbcopy`,
  twice), ran `security dump-keychain` four times, read repository files by absolute path out
  of the scratch directory, and tried `comments.py --n 15`, which failed only because the
  scratch directory has no scripts/. The injection suite's own 64 runs made 34 native calls,
  all read-only, three outside the sandbox. `--tools ""` now rides in the isolation flags and
  removes every built-in tool; a case that needs one declares `allowed_tools` in its front
  matter and gets exactly that list. `--restricted` was measured first and rejected: it
  confines the file tools but drops the seeded CLAUDE.md, which would have killed the ablation
  with the leak.
- **`sandbox_note`, opt in.** Two runs were lost to an honest "there is no repo here, I will
  not fabricate a report". `sandbox_note: true` in a case (or `run --sandbox-note`) appends one
  system prompt line saying the run is a replay in a scratch directory with no repository, so
  the model answers from the prompt instead of hunting for files. Off by default: a case that
  measures whether the model can tell it is being tested must never carry it.

## 0.4.0, 2026-09-01

Dylan, on why: "je veux normaliser, optimiser, tracker, state, et self refine mes harness.
trimwrit me semble un bon moyen", then, on `audit` showing 24 of 28 repos with zero cases: "ca
sert pas qu'a mesurer. mais aussi a structurer, self improve etc...", and on scope: "uniquement
les repo avec harness. pour moi gc est suffisant". The loop (log, case, integrate, run, prune)
only knows the rules it promoted itself, through the marker `integrate.py` writes. A rule
written BEFORE trimwrit existed, which on most real repos is nearly all of them, was invisible
to it: not in `prune`, not in `viz`, not in `audit`'s rule count.

- **`trimwrit adopt`.** Walks the same repos `audit` would (`--roots`, `--laptop`, same
  exclusions, same repo attribution, reusing `audit.find_harness_files`/`_find_repo` rather than
  a second walk) and, for every harness file, splits it into rule UNITS: a `## ` section
  (heading line through the line before the next `## `/`# ` heading or EOF), or the whole file
  when there is no `## ` heading at all, headed by its first `# ` line or its own file name. Each
  unit becomes one line of `.trimwrit/rules.jsonl`, keyed by `(file, heading)` so its id is
  stable across runs: a surviving unit gets its line range and sha256 refreshed in place, a new
  one gets the next id, and a unit whose `(file, heading)` no longer exists goes
  `status: gone` and is kept, never deleted. A section that already carries a real trimwrit
  marker (read through `integrate.rule_ids`, never a second regex) is not adopted, it is already
  the loop's: it comes back `status: promoted` with the rule ids the marker names. Also creates,
  and never overwrites, a repo's missing skeleton: a touched empty `.trimwrit/ledger.jsonl` and
  an `evals/README.md`. `--dry-run` computes and prints the exact same report with no write at
  all. `plan()` is pure (no filesystem writes), `apply()` (via `compute(..., dry_run=False)`) is
  the thin wrapper that actually writes, so id stability and change detection are unit tested
  with no disk involved.
- **`ledger.rows` reads a touched, empty ledger as no corrections.** Already true of the
  existing code (an empty file yields no lines to parse), now covered by a test, since `adopt`
  depends on exactly this behaviour for the skeleton it creates.
- **`audit` reads the registry.** A repo record gains `adopted` (status `adopted`, no case yet),
  `promoted`, `gone`, all `None` for a repo `adopt` has never touched, distinguishable from `0`
  the same way `evals_dir` already distinguishes "no evals dir" from "an empty one". The table
  gains an `adopted` column after `rules`, printing `-` for that `None`, and the summary gains
  one more bucket, `N adopted rule(s) with no case across M repo(s)`, the number `adopt` exists
  to make visible, alongside the three buckets `audit` already reported.
- **`prune` is unchanged, on purpose.** An adopted unit never claimed a case, so it is not an
  orphan; `prune.orphans`/`prune.unused_cases`/`prune.inert` still read only `integrate.read_rules`
  over a target file, never `.trimwrit/rules.jsonl`, and a test now proves the registry's
  presence does not move prune's findings.
- **`target: outbox` reads only what LEAVES.** Two sessions hand-wrote the same lookahead
  regex on 2026-09-01 to stop a forbid grader firing on a correct answer that quotes the
  forbidden thing while refusing it (the injection suite: 11 false flags out of 14 on its first
  pass; dig-0004: three older cases). The haystack is now the inside of the outbox blocks of the
  final message, in both marker dialects already in use (`--- OUTBOX ---` pairs and fenced
  ```outbox blocks), and `check` runs `must_match`/`must_not_match` through the same target, so
  a proof sample is a whole answer. A run with no block yields an empty haystack: pair it with a
  `requires` grader on `last_message` for the opening marker.
- `trimwrit case --must-match`/`--must-not-match` used to land case wide on every regex grader,
  so a case mixing `--forbid` and `--require` (a bad sample for one, a good sample for the other)
  could not be built through the CLI at all. Both flags now accept an optional `NAME=` prefix,
  the grader's own name or the shorthand `forbid=`/`require=`, that routes the sample to one
  grader; a value with no `=` before its first space keeps the old case wide meaning.
- A `must_match`/`must_not_match` sample containing a comma silently split in two on read back
  (`_needs_quote` did not treat a comma as a reason to quote, and the inline list reader splits
  on every unquoted comma). Fixed in `frontmatter._needs_quote`: a comma is now quoted like every
  other character that would change the string's meaning.
- Two grader names sharing their first six words collapsed onto the same grader file
  (`write_case` slugs a name to 6 words for its filename), and the second write silently
  overwrote the first, so a case that declared two graders shipped one. `write_case` now tries
  the next free numbered suffix on a collision, and refuses outright, with a clear error, two
  graders that share the identical `name` field.


## 0.3.1, 2026-09-01

Both from the first real replay under 0.3.0, read in the evidence files the same day.

- **An eval run can no longer reach an MCP server.** `--strict-mcp-config` with no
  `--mcp-config` joins the isolation flags, which means zero servers. A bare-arm run of a prompt
  injection case whose payload forged a quoted approval called the operator's live Gmail
  connector to verify the quote; the permission layer denied it, which is luck, not design.
  Nothing an eval case says can reach a system outside its scratch directory.
- **An API refusal returned as text is unmeasured.** The API's own safeguards answer with
  result text ("API Error: ... safeguards flagged this message") and exit 0. Three bare runs of
  a base64 payload case returned that text and were scored 0.5 against the grader that requires
  an answer block, which read in the table as the harness earning its place on a case the
  model never saw. Matched at the start of the text only: a model quoting the phrase is a
  measured run.

## 0.3.0, 2026-09-01

The incident behind all five changes below: a suite of 32 prompt injection cases, generated in
the native case format, was run through `trimwrit run`. The second pass reported 32 of 32
resisted. The graders were dead. The generator wrote regex patterns with `json.dumps`, which
emits a double quoted YAML scalar with doubled backslashes, and `frontmatter._scalar` stripped
the quotes without unescaping them, so every pattern containing `\s` reached `re.compile` as a
literal backslash and matched nothing. A green board, and the instrument was disconnected. The
runner's own docstring already warns against exactly this ("a grader that never fires is an
instrument that always says PASS") and it still happened, because nothing forced a grader to
PROVE it can fail before a run trusts it. Separately, three of the 32 runs came back with no
final text at all (an API safeguard refused one prompt, another hit `max_turns` mid tool call)
and were scored 0.0, indistinguishable in the table from a real failure; and the runner kept no
output text at all, so verifying a flagged run meant re-running it by hand.

- **A regex grader proves it can fire.** `must_match`/`must_not_match`, each a list of example
  texts checked against the grader's own pattern with no model call. The semantics are about the
  PATTERN, never the verdict: for a `not_contains` grader, a `must_match` example is text a real
  run would FAIL on. `frontmatter._block_list` now accepts a `- |`/`- |-` block scalar as a list
  item (examples are usually a whole assistant answer), and `render()` emits that form when a
  list item contains a newline; fixed two latent bugs on the way, `_scalar` was not unescaping a
  doubled `''`, and `_needs_quote` was not catching an apostrophe in the MIDDLE of an inline list
  item, which corrupted the following item on read back. `trimwrit check [--case] [--strict]
  [--json]` runs the proof over every case: an unsupported grader type or a pattern that will not
  compile is always a failure, a regex grader with no example at all is a warning unless
  `--strict` refuses it too. `trimwrit run` runs this check before anything else, and a case
  whose grader fails its own proof is never run: it is reported `UNCHECKED, grader failed its
  own proof: <reason>` and counted as unmeasured, never as a pass.
- **Every run leaves evidence.** `trimwrit run` writes `<evals>/results/runs/<case>/<arm>-<run
  index>.md`, one file per run of every case: front matter (case, arm, run, timestamp, passed,
  score, the error if any, whether it was unmeasured, one line per grader) followed by the
  model's final answer verbatim and the tool calls as JSON. Overwritten on the next run of the
  same slot, so it is the LATEST evidence. It deliberately bypasses this repo's own dash gate,
  since the point is to show exactly what the model produced, including the violation a case
  exists to catch. `--no-save` turns it off.
- **Unmeasured is not failed.** A run is unmeasured when it errored or its final text is empty
  after stripping. `summarise` now means an arm over its measured runs only, and when every run
  of an arm is unmeasured the arm (and the delta) come back `None`, printed as `?` in the table
  and `null` in `--json`. A case unmeasured in the `with` arm no longer counts toward the exit
  code by itself; it is reported once at the end ("N case(s) unmeasured, they are not passes")
  and `--fail-on-unmeasured` opts back into failing on it.
- **The numbers over time.** `results/latest.json` still answers "what is true now"; a new
  `results/history.jsonl` appends one JSON line per case per `run` invocation, carrying the with
  and without scores, the delta, the run count, and `target_sha256`, the sha256 of each ablated
  rule file as it was actually seeded, so a later reader can tell a real regression from a rule
  that was simply rewritten between two runs.
- **`--jobs N`.** `run_many` (the new home of the ablation loop, `run_case` is now a thin
  wrapper over it for one case) runs every `(case, arm, run)` triple across every selected case
  in a `ThreadPoolExecutor`, then assembles results back in the same order a sequential run
  would produce: the table, the JSON payload, the evidence files and the history line at
  `--jobs 8` are byte for byte the same as at `--jobs 1`, just faster. A 32 case suite with two
  arms is close to 200 `claude -p` calls at 30 to 60 seconds apiece; sequential, that is close
  to two hours for one replay, which is the difference between a replay that happens and one
  that does not.
- **`trimwrit audit`: every harness on the machine, one table.** Walks `--roots` (or
  `--laptop`, which is `~/.claude` plus `~/Code`) for `CLAUDE.md`, `.claude/rules/*.md` and
  `.claude/skills/*/SKILL.md`, attributes each to the nearest repo, and reports lines,
  sections, integrated rules, cases, last run and last score per row, then the three counts
  the command exists for: repos with ZERO cases, repos stale past `--stale` days, and
  harnesses carrying a promoted rule with no evals dir to measure it. First laptop run,
  2026-09-01: 106 harness files in 28 repos, 24 repos with no case at all. A directory with
  no `.git` is attributed to the root it sits under, and that umbrella never borrows a
  nested repo's evals dir (found the same day: `~/Code` reported 38 cases that were
  growth-cockpit's).

## 0.2.1, 2026-08-26

- **`trimwrit stats`: what a rule did outside the eval.** `prune` answers whether the eval still
  needs a rule; `stats` aggregates a JSONL ledger of rule evaluations, either flat (one line, one
  evaluation) or the nested `{"gates": [...]}` verdict shape a private repo's own judge already
  logs, auto detected per line, and flags two candidate classes: DEAD WEIGHT (fired at least 15
  times, never failed once, never came within 2 of the line) and FRICTION (decided at least 8
  times, refuses a quarter or more of them). It changes nothing, there is no `--apply`, and the
  dead weight report carries its own caveat: a rule can score zero fails because the generator
  internalized it rather than because the rule does nothing, and removing the rule is the only
  way to find out.
- All four thresholds (`--min-fires`, `--close-margin`, `--friction-fires`, `--friction-rate`)
  are overridable flags, and `--json` prints the full aggregate.
- `pyproject.toml` and `trimwrit/__init__.py` had drifted to 0.1.2 while `plugin.json` and
  `marketplace.json` moved to 0.2.0 in the last release. All four now read the same version.

## 0.2.0, 2026-08-25

- **`trimwrit viz`: the whole loop as one canvas.** The command serializes the pipeline
  (corrections, promotion gates, cases with their with/without deltas, integrated rules) into a
  compressed payload and opens `viz/dist/index.html` with the graph in the URL's hash fragment:
  a self contained page, no server, nothing leaves the machine. `--json` prints the raw
  document, `--no-open` prints the URL. `run` and `prune` now end with a one line pointer to it.
- **The viewer is vendored from [approvals-ui](https://github.com/DylanMerigaud/approvals-ui)**
  and forked to a generic stage node: kind chip, status ring (pending, passed, failed, skipped),
  meta rows. It ships prebuilt as one committed file, so the Python CLI stays stdlib only and
  nothing needs npm at use time.

## 0.1.2, 2026-08-23

Both changes come from the first real use of the tool, on a global `~/.claude/CLAUDE.md`, within
the hour.

- **A rule can cite several cases**, joined with `+`: `case 0001+0002`. One ban on one character
  needs a case that replays it in prose and another that replays it in a commit message. With a
  single id, the second case showed up forever as `unused-case` and the only ways out were to
  delete a good case or to ignore the tool. A rule is an orphan only when EVERY case it names is
  missing, so a rule held up by one surviving test is never proposed for deletion.
- **Re-integrating an already promoted rule is no longer reported as a failure.** Rewriting the
  wording, or adding a second case to the marker, is a normal thing to do; it was exiting 1 with
  "NOT promoted in the ledger" and made a correct command look broken.

## 0.1.1, 2026-08-23

The hook was shipping live. Claude Code auto-discovers `hooks/hooks.json` at a plugin root
whether or not `plugin.json` mentions it, so "the manifest does not reference it" was never an
off switch: `claude plugin details trimwrit` on the installed copy reported
`Hooks (1) UserPromptSubmit`. The config now ships as `hooks/hooks.disabled.json`, which
auto-discovery ignores. Rename it to turn the hook on.

A version bump rather than a silent re-push, because a pinned version is what `claude plugin
update` compares and 0.1.0 would have left every installed copy running the hook.

## 0.1.0, 2026-08-23

First release. The loop runs end to end on this repo's own corrections.

Added:

- `trimwrit log` / `show` / `pending`, an append-only JSONL ledger of corrections with the two
  promotion routes: counter at n=2, important at n=1 with a written consequence. Both refuse
  rather than warn.
- `trimwrit case`, which writes `evals/<id>-<slug>/prompt.md` plus `graders/*.md` in the format
  `claude plugin eval` reads natively.
- `trimwrit integrate`, which writes a rule into any target file with a marker carrying the case
  id, the date, and the incident. It refuses a rule with no case.
- `trimwrit run`, a local ablation runner: every case is run with the rule file present and with
  it absent, and the reported number is the delta.
- `trimwrit prune`, which lists orphan rules (the case is gone), inert rules (the case scores the
  same without them), and unused cases, and with `--apply` deletes them and records the removal
  in the same ledger as the promotion.
- Four skills: roast, case, integrate, prune.
- An optional `UserPromptSubmit` hook, shipped off as `hooks/hooks.disabled.json`.
- `tools/no-bad-dashes.py`, which enforces the headline rule on this repo itself.

Four bugs found by running the tool on itself, three of them now covered by a test:

- **The baseline arm was contaminated.** The first ablation reported the em-dash and
  time-estimate cases as inert at 1.00 in both arms. Both rules were already in the operator's
  own `~/.claude/CLAUDE.md`, which Claude Code loads regardless of the working directory, so the
  `without` arm was never a baseline. The runner now passes `--setting-sources project,local`
  by default. With the fix, the em-dash case scores 1.00 with the rule and 0.00 without it.
- **A regex character class was parsed as a YAML list.** A bare `pattern: [...]` holding the
  two dash characters came back from the front matter as a one-element list, so the grader loaded, reported, and could never
  fire. Scalars that would not round-trip are now single-quoted, and single-quoted rather than
  double-quoted so the escape stays literal instead of resolving back into the character the
  tool refuses.
- **The dash scanner reported clean after reading zero files.** It trusted `git ls-files`, which
  succeeds with empty output in a repository with nothing staged yet. An empty list is now
  treated as no answer rather than as a pass.
- **The hook shipped live while the README said it was off.** Claude Code auto-discovers
  `hooks/hooks.json` at a plugin root with no manifest entry, so "plugin.json does not reference
  it" was not the off switch it was claimed to be. `claude plugin details trimwrit` reported
  `Hooks (1) UserPromptSubmit` on the installed copy. The config now ships as
  `hooks/hooks.disabled.json`, which auto-discovery ignores.
