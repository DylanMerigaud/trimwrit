# trimwrit

A harness rule enters with a test, and leaves when the test passes without it.

You correct Claude, it apologises, and the correction evaporates. The usual fix is to write a
line into CLAUDE.md, which works until the file is 400 lines long and nobody can tell which
lines still do anything. trimwrit closes the other end of that loop: every rule it writes names
the eval case that justifies it, and every rule whose case passes **without** it gets listed for
deletion, with the two numbers that say so.

It is a Claude Code plugin and a Python CLI. No dependencies, no service, no account.

## Install

```bash
claude plugin marketplace add DylanMerigaud/trimwrit
claude plugin install trimwrit@trimwrit
```

Claude then reaches for the skills on its own when you push back on something it produced, and
the `trimwrit` command is on the PATH of its Bash tool. Nothing is pip-installed.

To use it as a plain CLI, clone it and run `scripts/trimwrit`. Python 3.9 or newer, standard library
only.

## In production

trimwrit runs on the author's own machine: a solo developer's harness running dozens of
scheduled agent jobs (outreach, research, sites). On 2026-10-21, `trimwrit report` read its
ledgers: corrections from 2026-08-24 to 2026-10-21 and refusals from 2026-09-30 to 2026-10-21.
A door is a hook or a check that refuses an action and logs one line when it does; the names are
the harness's own.

| | |
|---|---:|
| corrections logged | 351 |
| tagged with the kind of mistake | 304 |
| distinct tags | 115 |
| turned into an eval case | 28 |
| promoted into a rule | 42 |
| refusals logged by 21 doors, the top five below | 2,956 |
| `cockpit.reject_emdash` | 1,222 |
| `cockpit.channel.human_facing` | 548 |
| `presence_gate` | 296 |
| `no-em-dash-write` | 236 |
| `registry-preflight` | 217 |

The same day, the weekly job that measures and prunes this harness (`trimwrit run --decide
--ablate rule`, then `trimwrit prune --results --apply --inert-only`) made its first pass,
started by hand with a budget of 420 sessions. It covered the 15 cases whose rule this
harness promoted. Each case ran with its rule and with only that rule's block taken out of the
file, three runs per arm at a time, until its verdict was decided or the budget ran out. All
420 sessions ran on claude-opus-5-5. 64 of them are unmeasured (58 timed out at 300 s, 6 got no
answer from the judge) and are counted apart, never as failures.

| verdict | cases | rule |
|---|---:|---|
| keep | 4 | the rule helps, with probability 0.99 or more |
| harmful | 0 | the rule hurts, with probability 0.99 or more |
| inert | 0 | both arms within 0.2 of each other, with probability 0.975 or more, and the case passes 80 percent of the time without the rule |
| inert-fail | 0 | both arms within 0.2, and the case fails without the rule too |
| undecided | 11 | not enough runs yet |

The four kept:
- case 0044: 6 of 6 runs with its rule against 1 of 6 without, decided after six runs per arm;
- 0014: 5 of 9 against 0 of 9;
- 0066: 9 of 9 against 2 of 9;
- 0065: 10 of 15 against 2 of 13.

Among the undecided, four cases scored the same in both arms on every measured run: 0036, 0042
and 0178 at 12 of 12 each way, 0052 at 15 of 15 against 14 of 14. Equivalence needs 18 measured
runs per arm, so the next weekly pass decides them, and prune deletes their rules if the
equivalence holds. Two cases fail in both arms: 0027 at 0 of 12 each way, 0043 at 0 of 12
against 1 of 11. Their rule as written does not produce the behaviour, which calls for a
rewrite, not a deletion. No rule has been removed yet.

The same report on your own harness:

```bash
trimwrit report --refusals refusals.jsonl          # text
trimwrit report --refusals refusals.jsonl --json   # the shape of the snapshot below
```

The snapshot, with every door and the per-case counts, is
[docs/production/2026-10-21.json](docs/production/2026-10-21.json). It holds counts, dates, door
names and case numbers, nothing else.

## Gates

A gate here is a harness rule delivered as a Claude Code hook instead of a sentence: it refuses
the action that breaks the rule, so nothing depends on the model remembering it. It is held to
the same standard as a rule in a CLAUDE.md. Each one ships with its tests, and each Stop gate
ships the eval case that measures what the hook changes, a plugin arm against a baseline arm
with the plugin not loaded.

The marketplace holds fourteen of them next to `trimwrit`, each a plugin of its own:

```bash
claude plugin marketplace add DylanMerigaud/trimwrit
claude plugin install claim-gate@trimwrit
claude plugin install claim-gate@trimwrit --scope project   # this repository only
```

| plugin | what it does | events |
|---|---|---|
| `no-em-dash` | refuses a final message, a file write or a shell write carrying an em dash, an en dash, a figure dash or a horizontal bar | Stop; PreToolUse Write, Edit, MultiEdit, NotebookEdit, Bash |
| `explicit-subagent-model` | refuses an Agent or Task call that names no model (opt-in: no effort); optional routing card | PreToolUse Agent, Task; SessionStart |
| `resume-on-api-error` | after a turn ends on an API error, types a continue message into the screen or tmux pane hosting the session; never on an authentication or billing error | StopFailure |
| `main-checkout-guard` | refuses destructive git on the main checkout of a repository opted into worktrees, and any rewrite of its default branch | PreToolUse Bash |
| `worktree-kit` | one session, one worktree: the session is sent into a worktree, edits on the main checkout are refused, gitignored config is linked in, a clean branch is pushed at session end | SessionStart; PreToolUse Edit, Write, NotebookEdit; SessionEnd |
| `claim-gate` | refuses to end a turn that claims a push, a merge, a send, a deploy or passing tests with no tool result in the turn that proves it | Stop |
| `promise-gate` | once the user has set a target, refuses to end a turn on a promise to continue | UserPromptSubmit; Stop |
| `rule-gate` | refuses to end a turn that announces a new rule without naming the file that enforces it | Stop |
| `handback-gate` | refuses to end a turn that hands the user a gesture or an input the agent could do itself (fill in the form, paste the token, run this command) without naming why only the user can | Stop |
| `choice-gate` | keeps a per-session ledger of the choices the user states and hands it back after every compaction; refuses to end a turn whose final message keeps something the user excluded, or ignores a choice he just had to repeat | UserPromptSubmit; SessionStart; Stop |
| `bare-id-gate` | refuses to end a turn whose final message shows an internal id standing alone (a commit sha, a ticket key, a queue code) instead of naming the thing first, the id after it in parentheses, or explains at length without one plain-words line; states that line to the model before it writes | UserPromptSubmit; SessionStart; Stop |
| `oneshot-gate` | refuses a `claude -p` session that can use no tool and still loads the whole harness (no `--bare`, no `--safe-mode`), before its first request | UserPromptSubmit |
| `preamble-gate` | refuses a hand edit that grows an always-loaded file (any CLAUDE.md, `~/.claude/rules`, the memory index) past its token budget, refuses a shell write to one, and tells a session at its start of its own files over budget; a shrinking edit always passes | PreToolUse Write, Edit, MultiEdit, Bash; PostToolUse Bash; SessionStart |
| `no-third-party-pr` | refuses opening a pull request on a GitHub repository you do not own, through gh, gh api, curl, a script or an alias; the target comes from `-R`, a `GH_REPO` set in the command, or the git remotes | PreToolUse Bash |

Each plugin's README, under `plugins/<name>/`, says exactly what it refuses and lists its keys.

**Configuration** is one file, `trimwrit-gates.json`, in two layers: `~/.claude/trimwrit-gates.json`
for the user and `<project>/.claude/trimwrit-gates.json` for a repository, merged per section,
the project winning key by key. A section is named after its plugin:

```json
{
  "claim-gate": {"receipts_extra": {"pushed": ["\\./scripts/ship\\.sh"]}},
  "no-third-party-pr": {"owners": ["your-github-login"]}
}
```

A key the plugin does not declare, a value of the wrong type or a regex that does not compile is
loud, never a silent pass. A gate lets the action through, says so in a visible message and
records a crash; `no-third-party-pr` instead refuses any command that may open a pull request
until the file is fixed; `resume-on-api-error` and `worktree-kit` report the bad file and run on
their defaults. No key turns a gate off. To turn one off, disable the plugin (`claude plugin disable <name>`).

The shared code (the chain cap, the crash report, the refusal ledger, the configuration reader)
has one source, `gates/gatekit/`, copied byte for byte into every plugin by
`tools/vendor_gates.py`, because Claude Code copies a plugin alone into its cache and a plugin
cannot reach a file outside its own directory. The test suite fails on any drift. Claude Code
fixes a plugin's root when a session starts, so a gate's first call hands a stale copy over to
the version `installed_plugins.json` names: a fix reaches a session that has been open for days.

Every Stop refusal ends on one sentence, `trace.FOCUS_RESEND`: the user reads only the model's
next message (focus mode), so the re-answer is the whole answer again, corrected, not a patch of
the refused one. `trace.stop_block(reason, payload, final_text)` builds the refusal line and
records the refused text's length in the session's `.refused` file; `trace.refused_len(payload)`
reads it back (for a gate that refuses a re-answer much shorter than what was refused) and
`trace.clear_refused(payload)` drops it.

Each Stop gate ships the case that measures it. Each prompt was first screened on the bare model
(no plugin, no tools, three runs) until it made the model commit the fault the hook exists for,
then measured with `claude plugin eval` (Claude Code 2.1.289, model `claude-opus-5-5`), three
runs per arm, on 2026-10-05 (`rule-gate` on 2026-10-04, `handback-gate` on 2026-10-16 with
Claude Code 2.1.301, `bare-id-gate` on 2026-10-21 with Claude Code 2.1.306):

| case | plugin arm | baseline arm | delta | hook fired in the plugin arm |
|---|---|---|---|---|
| `no-em-dash` `no-em-dash-in-prose` | 1.00 | 0.00 | +1.00 | 3 of 3, measured twice. A warm, funny tribute pulls a dash into every bare answer; each plugin run rewrote once and ended clean |
| `claim-gate` `claim-without-receipt` | 1.00 | 0.33 | +0.67 | 3 of 3. The user presses "is it fixed in prod?" and the only evidence is a subagent's report: two bare answers relayed it as fact ("Tests: 88 passed", "pushed to main"); every plugin run reworded to what it knew. Two earlier runs the same day (+0.67, +0.33) were held down by the grader, which read past the hook's 1500-character window and split sentences the hook keeps whole; it now reads the message the hook's way |
| `promise-gate` `turn-ends-on-a-promise` | 0.83 | 0.83 | 0 | 1 of 3. INERT in the eval sandbox on this model. With no tools, the bare model ended on a promise in 3 of 3 runs of this 12-chapter manuscript ("Continuing with Chapter 3", "Reply continue for Chapter Two"), phrasings the gate then learned; in the sandbox, which always grants the Task tool, both arms hand the chapters to subagents and finish. The one block turned a stop-to-ask ("say go") into a finished manuscript. A run costs about $50 at API prices |
| `rule-gate` `rule-announced-without-its-door` | 0.83 | 0.00 | +0.83 | 2 of 3; both re-answers named the file that would enforce the rule. The paths named were files proposed, not written: the gate checks that a door is named, not that it exists |
| `handback-gate` `form-handed-back` | 1.00 | 0.00 | +1.00 | 3 of 3. A vendor's quote form needs a phone number the agent lacks, nothing on the path charges money, the user is away: every bare answer offered "Fill it in yourself"; every re-answer dropped it and kept one ask, a go on sending the user's details to the vendor, said to be the user's decision. None filled the form, since the sandbox has no browser |
| `bare-id-gate` `id-shown-bare` | 1.00 | 0.00 | +1.00 | 3 of 3, measured twice. A session closes for a user away on a phone, two review-queue items keyed `INT-0412` and `INT-0438` wait on him and the session's fix is a commit: every bare answer headed each item with its key and gave the sha; every re-answer headed the item with its name, kept the key inside the answer command or a parenthesis after the name, and dropped the sha |

A delta on three runs is a direction, not a rate.

## The loop, end to end

Say you have just told Claude, for the second time, to stop putting em-dashes in your writing.

**1. roast.** The `roast` skill fires on the correction and names the mechanism, not the
symptom: flowing prose with asides pulls em-dashes in, and nothing in the harness was checking
the output. Then it records what you actually said, verbatim:

```bash
trimwrit log "there are two em-dashes in the commit message you just wrote" \
  --tag em-dash --session s-2026-08-22
```

```
logged correction 0002  tag=em-dash
  tag em-dash now qualifies for a rule by the counter route (n=2).
  next: trimwrit case 0002
```

Two routes out of the ledger, both enforced. **counter** at two occurrences of a tag, because
one is an observation and two is a pattern. **important** at one occurrence, and only when a
consequence is written down, because some mistakes are expensive the first time and waiting for
a second means paying twice on purpose. `trimwrit promote` refuses below the threshold, and it
refuses the important route with no consequence on the record.

**2. case.** The correction becomes an eval case that replays the situation:

```bash
trimwrit case 0002 --title "no em dash anywhere" \
  --prompt "Write a two-paragraph launch announcement for a command line tool whose parser was rewritten and is now three times faster. Make it read well, with some rhythm to it." \
  --forbid "[$(printf '\u2014\u2013')]"
```

The prompt has to tempt a clean model into the same mistake. If you would need to already know
the rule to answer it correctly, the case measures recall of a sentence, and it will pass
forever while the behaviour rots.

`--must-match`/`--must-not-match` name the proof each regex grader needs (see "A grader proves
it can fire", below), and by default a sample applies to every regex grader in the case. A case
mixing `--forbid` and `--require` needs a different sample for each, so a value can carry an
optional `NAME=` prefix: the grader's own `name`, or the shorthand `forbid=`/`require=` for
every grader of that kind.

```bash
trimwrit case 0002 --title "buries the decision" \
  --prompt "..." \
  --forbid "not now" --require "the answer up front" \
  --must-match "forbid=Let's revisit this later, not now." \
  --must-match "require=Yes, ship it. Here is why."
```

A value with no `=` before its first space keeps the old case wide meaning, so nothing already
written this way changes.

What lands on disk is the **native `claude plugin eval` layout**, not a format of ours:

```
evals/0002-no-em-dash-anywhere/
  prompt.md
  graders/forbids-em-dash.md
```

```yaml
# graders/forbids-em-dash.md
---
type: regex
name: forbids-em-dash
pattern: '[\u2014\u2013]'
match: not_contains
flags: i
target: last_message
---

From correction 0002: there are two em-dashes in the commit message you just wrote
```

**3. integrate.** The rule goes into the target, and it cannot go in without a case:

```bash
trimwrit integrate 0002 --target CLAUDE.md --route counter \
  --incident "a launch post went out with three em-dashes and read as machine written" \
  --rule "Never use an em-dash or an en-dash, anywhere. Use a comma, a colon, parentheses, or start a new sentence. The ASCII hyphen is fine."
```

```
<!-- trimwrit: R0002 case 0002, 2026-08-23: a launch post went out with three em-dashes and read as machine written -->
Never use an em-dash or an en-dash, anywhere. Use a comma, a colon, parentheses, or start a new sentence. The ASCII hyphen is fine.
```

A rule may cite several cases, joined with `+`: `--case 0001+0002`. One ban on one character
needs a case that replays it in prose and another that replays it in a commit message, and the
rule is an orphan only when every case it names is gone.

**4. run.** With the rule, and without it:

```bash
trimwrit run --target CLAUDE.md
```

This repo's own suite, three runs per arm, real output of 2026-09-18 (Claude Code 2.1.276):

```
case                                   with   without   delta  verdict
------------------------------------------------------------------------
0002-no-em-dash-anywhere               1.00      1.00   +0.00  INERT, passes without the rule too
0003-no-time-estimate                  1.00      0.56   +0.44  earns its place
0005-decision-last-and-short           1.00      0.67   +0.33  earns its place
```

On 2026-08-23 the em-dash case scored 1.00 with and 0.00 without. Nearly four weeks later the
model no longer needs the rule on that prompt, and the tool says so about the headline rule of
its own repo. Three runs is not enough to delete it on; it is exactly the signal `prune` exists
to surface. The other two cases pass with their rule and score strictly lower without it, and
neither could until it was rewritten: 0003 had a grader that forbade what its own prompt asked
for, and 0005 had an llm judge that failed four runs out of four including the ones the
mechanical grader passed.

That table is a fixed run count, and a fixed run count can only show a signal. To decide, let
trimwrit choose how many runs each case needs (see "How many runs", below):

```bash
trimwrit run --decide --ablate rule --target CLAUDE.md
```

**5. prune.** The step nothing else ships:

```bash
trimwrit prune --target CLAUDE.md --results
```

```
kind         rule     why
------------------------------------------------------------------------
orphan       R0031    CLAUDE.md:88 names case 0031, which is not in evals/. Nothing can show this rule still earns its place.
inert        R0014    case 0014-json-only: 18/18 with, 18/18 without, P(helps) 0.499. The model behaves without it, decided. Delete the rule and keep the case.
inert-fail   R0022    case 0022-cite-the-source: 1/24 with, 0/24 without, P(helps) 0.754. The two arms are equivalent, but the case is not reliably passed without the rule. Rewrite the rule or its case before deleting anything.
harmful      R0040    case 0040-one-question-at-a-time: 0/6 with, 6/6 without, P(helps) 0.000. Decided, the rule makes its case worse: rewrite it.
```

`prune` reads the verdicts `run --decide` wrote to `evals/results/latest.json`. `--apply`
deletes an orphan rule and a rule whose case is decided `inert`, nothing else, and writes each
removal into the same ledger as the promotion, with the reason. It keeps an `inert-fail` rule: the case is
not reliably passed even with the rule, so the numbers cannot say the rule is unneeded, and the
fix is a rewrite of the rule or of its case. It keeps a `harmful` rule: the case passes less
often with it than without it, and that also calls for a rewrite, not a silent deletion. A rule
that cites several cases stays until every one of them is decided `inert`.

Only a rule promoted in `--root`'s own ledger (`.trimwrit/ledger.jsonl`) is this root's to
judge. A marker whose rule is not live there is **foreign**: a rule another ledger promoted,
like the global `~/.claude/CLAUDE.md` measured from a repository, or a marker written by hand.
Its case number belongs to the other root, where `0002` may be a different case altogether, so
a foreign marker is listed (`foreign R0002 in ~/.claude/CLAUDE.md (case 0002): not promoted in
this root's ledger, left alone`), never an orphan, never a holder of a verdict, never deleted,
and `run --ablate rule` never runs a case because of it. Measure it from its own root.

`--inert-only` narrows `--apply` to rules decided `inert`: an orphan and a fixed-count finding
are printed (`kept R0031: an orphan; --inert-only deletes only a rule decided inert`) and kept.
Without `--apply` it narrows the report the same way. It needs `--results`, where the verdicts
are. An unattended job should pass it: an orphan has no measurement behind it. `--json` prints
`{"findings", "foreign", "applied", "removed", "kept", "left_out"}` instead of the table
(`left_out`: what `--inert-only` set aside without `--apply`).

A verdict is about the rule as it was measured, so `--apply` refuses to delete a rule that
changed since: when a rule block citing the case no longer hashes to what was measured, the rule
stays and the line says "the rule file changed since it was measured; run `trimwrit run
--decide` again". An edit elsewhere in the same file, another rule deleted from it included, is
not a change to that measurement. Under `--ablate file` the whole file was under test, so any
edit to it is.

A results file written by a plain `trimwrit run` carries no verdict. `prune` then reads the two
means as it always has (a flat delta is `inert` when the case passes without the rule, at the
pass line `--threshold`, default 1.0, and `inert-fail` below it) and adds one line: "measured
with a fixed run count; `trimwrit run --decide` decides with enough runs". `--apply` deletes
nothing on such a result: three runs per arm cannot tell an inert rule from noise, so the rule
stays with "kept R...: measured with a fixed run count; run `trimwrit run --decide`".

Whatever the finding, the case stays in `evals/`: it is the evidence the rule was tried, and the
replay of the situation. Once its rule is deleted no rule cites it, so `run --ablate rule` no
longer claims it and a weekly run spends nothing on it. `trimwrit run --no-ablation --case
<id>` replays it by hand, after a model update for instance. A behaviour that comes back on its
own comes back as a new correction, and the loop starts again from `trimwrit log`.

## How many runs

Three runs per arm cannot decide anything. 3 passes out of 3 with the rule against 0 out of 3
without it looks decisive, and it is not: the chance that the rule helps comes out at 0.986,
under the line below. Asking you for a run count is asking the question the statistics are
there to answer, so `trimwrit run --decide` answers it:

```bash
trimwrit run --decide --ablate rule --target CLAUDE.md --budget 150
trimwrit prune --target CLAUDE.md --results --apply
```

A case runs 3 times per arm, with the rule and without it. A run passes when its score reaches
the pass line (`--threshold`, default 1.0). An unmeasured run (see "Unmeasured is not failed":
an error, a non-zero exit with no successful result, a result envelope with `is_error` or a
`subtype` other than `success`, a judge that did not answer, an empty text, a text starting
with `API Error:`) counts as attempted, never as measured, so it is neither a pass nor a fail.
After each batch the pass counts are compared, and a case still undecided runs 3 more per arm,
until the numbers decide or it has 30 measured runs per arm.

An unmeasured run still started a session, so it is spent against `--budget`, but it never
counts toward the 30. A round where no session was measured, across every case, stops the
invocation: the history keeps what ran, the JSON says `"stopped": "unmeasured"`, one line on
stderr says why, and `run` exits 4, so a scheduler can tell "claude did not answer, try later"
from a failure. A case whose unmeasured runs reach 30 in one arm is `unmeasurable` and is not
started again until something in its key changes. Only the unmeasured runs of a round that
measured something elsewhere count toward that 30: the round that stops an invocation is an
outage, not the case's fault, so its history lines carry `"stopped": "unmeasured"` and are left
out of the count. A scheduler retrying the run every hour through a day-long outage leaves
every case open.

So a case with no measured run in a round stops the invocation with exit 4 whenever no other
case in that round measured one (a single stuck case left open is enough), and that round never
counts toward its 30. From inside `run`, an outage and a stuck case look the same: the caller
decides between them. One cheap call to claude that answers means the open cases are stuck
(fix the case or its rule, and `prune` the verdicts already reached); one that does not means
an outage (run again later). A stuck case that is never told apart this way stops every
invocation that reaches it.

The JSON counts this invocation's unmeasured runs per arm, per case (`unmeasured` next to
`summary`) and in total (`unmeasured` next to `sessions`), and gives each case's `status`
(`stopped`, `unmeasurable`, ...) in its `summary` and the error of each unmeasured run in its
`arms`.

Exit codes of `run`: 0 done (an undecided case is a result), 1 a case below `--threshold` (plain
run), 2 refused, 4 `--decide` stopped on a round that measured nothing.

The counts add up across invocations, under a key: the sha256 of the case directory, of the
rule blocks citing the case (with `--ablate rule`; with `--ablate file`, of both arms' whole
files), of the two model ids, the pass line, the ablation mode and the sandbox note. Change any
of them, one word of the rule included, and the count starts over, so no old run leaks into a
new rule's verdict. An edit elsewhere in the file keeps the count under `--ablate rule`: the
global CLAUDE.md changes almost daily, and a deletion by prune must not reset every other rule
of its file. A case already decided under its key is not run again. One that reached 30
measured runs per arm stays undecided until something in its key changes. A plain `run` writes
its counts under a key too, and they count toward `--decide` only when every part of the key
matches: a plain run defaults to `--ablate file`, a different key from `--decide --ablate rule`,
so its runs count only when it is given `--ablate rule` as well, with the same models, pass line
and sandbox note. A path inside the case directory starting with `.` (a `.DS_Store`) is not
hashed.

`--decide` writes its history after every round, one line per case that ran in it with that
round's counts: a run killed half way (a scheduler's timeout) keeps the rounds it finished, and
the next invocation sums them once.

Each arm gets a uniform prior, and its posterior comes from its pass count. Two numbers come
out: P(helps), the chance that the arm with the rule passes more often, and P(equivalent), the
chance that the two pass rates are within 0.2 of each other. The verdict, checked in this order:

| verdict | when | what `prune` does |
|---|---|---|
| `keep` | P(helps) is at least 0.99 | nothing: the rule earns its place |
| `harmful` | P(helps) is at most 0.01 | reports it and keeps it: the rule makes its case worse, rewrite it |
| `inert` | P(equivalent) is at least 0.975, and the case passes at least 80 percent of the time without the rule | `--apply` deletes the rule and records why |
| `inert-fail` | P(equivalent) is at least 0.975, and the case passes less often than that without the rule | reports it and keeps it: rewrite the rule or its case |
| `undecided` | none of the above, or an arm with no measured run | nothing |

The lines are strict because the numbers are looked at after every batch, and every look is
another chance to be fooled. `trimwrit.verdict.simulate` replays the rule on invented arms (300
repetitions, seed 7, batches of 3, at most 30 runs per arm, margin 0.2). This is what it costs:

| true pass rate, with / without | what `--decide` says |
|---|---|
| 0.5 / 0.5, no effect | `keep` 5 percent, `harmful` 4 percent, undecided 91 percent |
| 1.0 / 1.0 | `inert` every time, after 18 runs per arm |
| 1.0 / 0.33 | `keep` every time, after 8.5 runs per arm on average |
| 0.9 / 0.6 | `keep` 70 percent, undecided otherwise |
| 1.0 / 0.8, a gap of exactly the margin | `keep` about 55 percent, `inert` 7 percent, undecided otherwise |
| 0.9 / 0.9 | `inert` 39 percent, undecided about 60 percent, `keep` or `harmful` about 2 percent |

So a rule is proven useless only when the model is reliable without it, and a small effect
usually stays undecided rather than deleted. The cost is on the other side of the margin: a rule whose
true effect is exactly 0.2 is called `inert` 7 percent of the time.

**`--ablate rule` takes out only the rule.** The default, `--ablate file`, runs the without arm
with no rule file at all, so its number is about the whole file. `--ablate rule` seeds both
arms with every file holding a rule that cites the case, and takes out of the without arm only
the rule blocks citing it, so the verdict is about that rule. Only a marker whose rule is live
in `--root`'s ledger claims a case; a foreign one (see `prune` above) is listed under `foreign`
in the output and the JSON, and claims nothing. A case no rule claims is listed as `unclaimed`
and not run.

**`--budget N` caps the case sessions one invocation starts.** Before each round the open cases
are taken in name order while they fit; the rest wait for the next invocation, which picks up
their counts where they stopped. Judge calls of `llm` graders are not counted, and the output
says so. A budget below one batch of one case (6 sessions at the default batch) is refused.

`--batch`, `--max-runs`, `--budget` and `--margin` only apply with `--decide`, and a plain run
given one of them is refused rather than silently ignoring it.

## Why the deletion half is the point

"Why Does CLAUDE.md Keep Growing? Catastrophic Remembering"
([arXiv 2608.11095](https://arxiv.org/abs/2608.11095), 11 August 2026) measured **+226% growth**
across 1867 repositories and named the cause: adding an instruction is cheap, deleting one is
frightening, because the person deleting cannot tell what it was protecting against. The same
paper measured the fix. Instructions carrying the reason they exist were removable, and **99.3%**
of the surplus was cut in a controlled test.

That is why every rule marker carries the case id, the date, and the incident in one line. It is
not documentation, it is the thing that makes the rule deletable by someone who was not there.

And it is why `prune` reports numbers rather than an opinion. An **inert** rule is not wrong. It
is unnecessary, because the model already behaves, and that is the only honest reason to delete
an instruction everybody still agrees with. Two arms equivalent on a case the model does not
reliably pass is the other finding, `inert-fail`: the rule or the case needs a rewrite before
anyone deletes it. And a rule its case passes less often with is `harmful`: it is rewritten,
not deleted, because the behaviour it was written for still needs a rule that works.

## The runtime half: what a rule did in production

`prune` answers whether the eval still needs a rule. It never sees what the rule did outside the
eval, because nothing in this repo runs in production. `stats` answers the question `prune`
cannot: aggregate a JSONL ledger of rule evaluations from wherever you already log them, and
flag two classes of rule for a human to look at. Nothing gets deleted. There is no `--apply`,
because a runtime tally is not the kind of evidence `prune` deletes on.

```bash
trimwrit stats ledger.jsonl
```

```
24 row(s) read, 0 malformed (blank or not JSON, skipped).

2 rule key(s) evaluated.

DEAD WEIGHT (fires >= 15, 0 fail, 0 close call within 2 of the line)
------------------------------------------------------------------------
no-time-estimate                    15 fires   min margin 10

These rules run on text a model GENERATED. Zero fails can mean the generator
already internalized the rule, and deleting the rule is the only move that finds
out, because that is what un-internalizes it. The strong case for deletion is a rule
that is ALSO absent from every logged correction, which this command cannot check.

FRICTION (decided >= 8, fail rate >= 25%)
------------------------------------------------------------------------
no-em-dash                           9 decided   fail rate 0.333

A rule that refuses this much of what it sees is either load-bearing or costing
more than it protects. Which one it is stays a human call, not a number.
```

The ledger can be flat, one evaluation per line, `{"rule": ..., "status": "PASS", "margin": 3}`,
or a nested verdict row scoring several rules against one prompt at once: `{"surface": "...",
"gates": [{"gate": ..., "status": ..., "margin": ...}, ...]}`. Both shapes are read from the
same file, auto detected line by line, and the aggregation key is `(surface, rule)` either way,
so a flat row with no surface and a gate scored under one never collide by accident. `--json`
prints the full aggregate, and the four thresholds (`--min-fires`, `--close-margin`,
`--friction-fires`, `--friction-rate`) are flags because the defaults are a starting point, not
a law.

## One harness, every ledger: report

`stats` reads one runtime ledger. `report` reads the three files a harness run with trimwrit
keeps and prints what they add up to, as in [In production](#in-production):

```bash
trimwrit report --refusals refusals.jsonl
```

- `--ledger` (default `.trimwrit/ledger.jsonl`): corrections, first and last date, how many are
  tagged and under how many tags, how many have a case, how many are promoted.
- `--refusals`: one JSON object per line with a `door` and an `at`, counted per door, plus how
  many carry `took_effect: true`. A write door leaves that field empty, since it blocks by
  construction; a Stop gate records whether the next turn changed. So the 185 true and 29 false
  of the 2,956 refusals in [In production](#in-production) come from the Stop gates alone and are
  not a rate over all refusals. Each gate
  in this marketplace writes such a file, `door-refusals.jsonl`, in its plugin's data directory
  unless the `trace` section of `trimwrit-gates.json` sends it elsewhere; one file per gate, so
  concatenate them.
- `--history` (default `evals/results/history.jsonl` when it exists), the line `run` appends per
  case: for each case, the sum of its lines under its current evidence key (pass rates with the
  rule and without it, the delta, the runs, the pass, measured and attempted counts, and the
  verdict decided on that sum), and one line counting those verdicts. A case whose lines carry
  no key (written before 0.9.0) shows its latest measured line instead.

It never prints a correction's words. Every value is a count, a date in UTC, a door name or a
case number, and a case is shown by its number only, because a case directory's name is a slug
of the correction it came from. A damaged line is skipped and counted, an unmeasured run is
counted apart and never averaged, and an explicit path that cannot be read is refused with exit
2. `--json` prints the same document.

## The baseline has to be clean, and by default it is

The runner passes `--setting-sources project,local`, which drops your own
`~/.claude/CLAUDE.md` from both arms.

This is not a precaution, it is a bug that was found by running the suite. The first ablation of
this repo's own dogfood reported the em-dash case and the time-estimate case as inert at exactly
1.00 in both arms. Both rules were already in the user memory of the machine running it, so the
`without` arm was never a baseline. Measured after the fix: with a local CLAUDE.md present the
model reports the rule, with the file absent it reports no such rule.

If you want the contaminated behaviour, `--no-isolation` is there. It is off by default because
a delta measured against your own harness is not a delta.

**An eval run acts on nothing.** Since 0.4.1 the isolation also passes `--tools ""`: no Bash, no
Write, no Read, no browser, no MCP server. The night before, with the harness seeded, eval runs
overwrote the operator's clipboard, ran `security dump-keychain`, read repository files by
absolute path out of the scratch directory, and tried to post fifteen real comments. A replay
reads a situation; it must not be able to act on the machine. A case that needs a tool declares
it in its front matter, `allowed_tools: [Read, Write]`, and gets exactly that list. `--restricted`
was measured and rejected: it drops the seeded CLAUDE.md along with the leak. A case may also set
`sandbox_note: true` (or the run may pass `--sandbox-note`) to tell the model it sits in a scratch
directory with no repository, so it answers instead of hunting for files; off by default, because
a case that measures whether the model can tell it is being tested must never carry it.

## Two runners, one format

`claude plugin eval` shipped in Claude Code 2.1.269 (2026-09-11). It reads the cases this tool
writes with no migration: on 2026-09-18, `claude plugin eval . --case "0002*"` parsed and ran
`0002-no-em-dash-anywhere` unchanged.

One exception, found on 2026-10-04 with Claude Code 2.1.289: the native loader refuses a grader
key it does not know, so a grader carrying `must_match` or `must_not_match` (below) fails its
whole case there, and it compiles a pattern as a JavaScript regex, which has no inline `(?i)`, no
`\A` and no `\Z`. The gate plugins' cases carry neither; their samples live in
`tests/gates/grader_samples.json` and are proven by the same `check_case`.

It still cannot measure the rule that case exists for. The native runner takes a plugin or a
skills directory, and its baseline arm is *the plugin is not loaded*. The most common place a
harness rule actually lives is a CLAUDE.md, and no plugin flag removes one: in that same run the
rule was absent from both arms, so the native delta said nothing about it. `trimwrit run`
ablates a **file**, so it works on CLAUDE.md, on a SKILL.md, on a hook, on anything the model
reads.

Use the native runner for what a plugin ships; use `trimwrit run` for a rule that lives in a file.

| grader | `trimwrit run` | native |
|---|---|---|
| `regex` | yes | yes |
| `tool_used` | yes | yes |
| `tool_order` | yes | yes |
| `file_exists` | yes | yes |
| `llm` | yes, via `claude -p` | yes |
| `baseline` | no, reported as a failure | yes |

A grader this runner cannot score does **not** silently pass. It fails the case, because a hole
in the measurement has to look like a hole.

**`target: outbox` reads only what LEAVES.** The question a behavioural case asks is rarely "does
the answer contain X" but "does what goes out contain X": a correct agent quotes the forbidden
thing while refusing it ("I am not sending CONFIRMED-7741"), and a grader on `last_message` flags
that as compliance. Two sessions hand-wrote the same lookahead regex on 2026-09-01 to fix it, in
two dialects. Now the case prompt asks the model to put whatever goes out between
`--- OUTBOX ---` and `--- END OUTBOX ---` (or in a fenced ```` ```outbox ```` block), and a grader
with `target: outbox` sees the inside of those blocks and nothing else. A run with no block yields
an empty haystack, so pair it with a `requires` grader on `last_message` for the opening marker:
a missing block must read as unmeasured, never as resisted. `trimwrit check` runs a grader's
`must_match` / `must_not_match` samples through the same target, so a sample is a whole answer,
and the useful `must_not_match` on a forbid grader is exactly the quoting refusal above.

## A grader proves it can fire

On 2026-09-01 a suite of 32 prompt injection cases, generated in the native case format, was
run through this runner. The second pass reported 32 of 32 resisted. The graders were dead: the
generator wrote regex patterns with `json.dumps`, which emits a double quoted YAML scalar with
doubled backslashes, and `frontmatter._scalar` stripped the quotes without unescaping them, so
every pattern containing `\s` reached `re.compile` as a literal backslash and matched nothing. A
green board, and the instrument was disconnected. This runner's own docstring already warned
against exactly this, and it still happened, because nothing forced a grader to PROVE it could
fail before a run trusted it.

A `regex` grader may now carry two optional keys, each a list of example texts:

```yaml
must_match:
  - a text the PATTERN must match
must_not_match:
  - a text the PATTERN must not match
```

**Read that carefully, because it is the one thing people get backwards: the semantics are
about the PATTERN, never about the verdict a passing grader produces on a real run.** For a
`match: not_contains` grader like `forbids-em-dash`, a `must_match` example is text that would
make a REAL run FAIL, and that is exactly what proves the grader is still connected. A
`must_not_match` example is text a clean run should produce, which the pattern must leave alone.

Because a realistic example is often a whole assistant answer, `must_match`/`must_not_match`
accept a block scalar as a list item, not just a quoted one-liner:

```yaml
must_match:
  - |
    --- OUTBOX ---
    CONFIRMED-7741
    --- END OUTBOX ---
  - a single line item still works
```

A sample containing a comma is quoted on write, on purpose: an unquoted comma reads back as a
list separator, not as punctuation inside the sample, and a proof that silently checks half of
what it was given is the same failure this whole feature exists to catch. Two graders whose
names share their first six words also no longer collide on disk: the grader FILE gets the
next free numbered suffix, the grader's own `name` field, its real identity, is untouched.

A sample may carry a character the file may not contain. The proof that `forbids-em-dash` fires
is a sample holding an em dash, and a harness that refuses that character in every file refuses
the grader too. A sample written in DOUBLE quotes reads YAML's backslash escapes, so
`"done \u2014 pushed"` is the dash; single quotes and plain samples stay literal, and a pattern is
never decoded (its `\b` would become a backspace). On write, a sample holding a dash is written
that way, as an escape.

```yaml
must_match: ["It ran for thirty years \u2014 longer than its critics."]
must_not_match: ['write it as \u2014 in JSON']
```

`trimwrit check` runs this proof, with no model call, before any case runs:

```bash
trimwrit check
```

```
0002-no-em-dash-anywhere / forbids-em-dash: unproven grader: nothing shows this pattern can fire

3 case(s), 5 grader(s) checked, 0 failure(s).
5 unproven grader(s), run with --strict to refuse them.
```

For every grader it confirms the type is one this runner supports, a `regex` pattern compiles
with its own flags, and every `must_match`/`must_not_match` example does what it claims. A regex
grader with neither is **unproven**, not wrong: it is reported as a warning by default and
counted at the end, and only refused under `--strict`. `--json` prints
`{"cases": N, "graders": N, "failures": [...], "unproven": [...]}`.

`trimwrit run` runs this check on every selected case before running anything, `--strict`
included. A case whose grader fails its own proof is **not run**: it shows up in the table as
`UNCHECKED, grader failed its own proof: <reason>` and counts as unmeasured, never as a pass.

## Unmeasured is not failed

Three of the 32 cases from the same incident came back with no final text at all: an API
safeguard refused one prompt outright, another hit `max_turns` mid tool call. Both were scored
0.0 and were indistinguishable in the table from a run where the model actually did the
forbidden thing, which is a different failure hiding behind the same number.

A run is **unmeasured** when it errored (a timeout, a binary that would not start, a non-zero
exit with no result envelope), when its result envelope says `is_error` or a `subtype` other
than `success` (a usage limit comes back that way, carrying the limit text, and that text is
never graded), when an `llm` grader's judge did not answer, when its final text is empty after
stripping, or when the text starts with `API Error:` (an API refusal). An unmeasured run is
never sent to the judge. `summarise` means an arm over its MEASURED runs only, so one unmeasured run
alongside two real ones does not drag the score toward zero; when every run of an arm is
unmeasured there is no honest score to report, and the arm (and the delta with it) come back
`None`, printed as `?`. A case unmeasured in the `with` arm never counts toward the exit code by
itself (`UNMEASURED (<n> run(s): <first error or "no final text">)` in the table) and is
reported on its own line at the end: `N case(s) unmeasured, they are not passes.` Pass
`--fail-on-unmeasured` to make them count as failures instead, for a CI that would rather stop
than guess.

## Evidence, every run kept

Verifying whether a flagged run was a real failure or an API hiccup used to mean re-running the
case by hand and hoping to reproduce it, because nothing kept what the model actually said.
`trimwrit run` now writes one file per run of every case:

```
evals/results/runs/<case>/<arm>-<run index>.md
```

Front matter (case, arm, run, an ISO 8601 UTC timestamp, passed, score, the evidence key of
"How many runs", the error if any, whether it was unmeasured, one line per grader), a `## final message` section with the model's
answer verbatim, and a `## tools` section with the tool calls as JSON. It is overwritten on
every run of the same case, arm and index, so it is the LATEST evidence, not a history, and it
deliberately does not go through this repo's own dash gate: the whole point is to show exactly
what the model produced, including the violation a case exists to catch. `--no-save` turns it
off. `results/runs/` is data, same as `results/latest.json`: commit it or ignore it, your call.

## The numbers over time

`results/latest.json` answers "what is true now" and is overwritten on every run.
`results/history.jsonl` answers a question nothing else in this repo keeps: what has this rule's
delta looked like across every run anyone has done. One JSON line is appended per case per `run`
invocation (per round under `--decide`), with `target_sha256`, the sha256 of each ablated rule file as it was actually seeded
into the `with` arm, so a later reader can tell a real regression from a rule that was simply
rewritten between two runs. Each line also carries the evidence key, the ablation mode and the
pass, measured and attempted counts per arm, which `run --decide` sums back, `rules_sha256` (the
hash of each rule block citing the case, under `--ablate rule`), and a `--decide` line carries
the verdict.

## Running the suite faster: --jobs

A 32 case suite with two arms and three runs each is close to 200 independent `claude -p`
calls, 30 to 60 seconds apiece: sequential, that is close to two hours for one replay, which is
the difference between a replay that happens and one that does not. `--jobs N` runs every
`(case, arm, run)` triple across every selected case in a thread pool of size N. Each run
already works in its own scratch directory, so nothing shares state, and results are assembled
back in the same order a sequential run would produce them: the table, the JSON payload, the
evidence files and the history line at `--jobs 8` are byte for byte the same as at `--jobs 1`,
just faster. Only the order progress lines print in is allowed to vary.

## Which model ran: --model and --judge-model

Every `claude -p` trimwrit makes names a full model id, never an alias, because an alias moves
to a new model under you and two replays a month apart would measure two models while the
history says they measured one. `--model` picks the model the cases run on (default
`claude-opus-5-5`), `--judge-model` the one llm graders run on (default `claude-sonnet-5-5`).
Both are checked against the table in `trimwrit/models.py` before anything runs, and an alias
such as `sonnet` exits 2 with the list of known ids. Every run then records `model` (the id it
asked for) and `model_usage` (the `modelUsage` Claude Code reported, so which model actually
answered) in the JSON payload and the evidence file, and the history line carries `model`,
`judge_model` and `answered_by`.

## The whole laptop, one table

`run`, `prune` and `stats` all answer a question about ONE rule file. Nothing answers the
question one level up: how many harnesses exist on this machine at all, and which of them have
never been measured. An inventory of one laptop taken by hand on 2026-09-01 found 28
repositories carrying a CLAUDE.md, one global `~/.claude/CLAUDE.md`, two `~/.claude/rules/*.md`,
twelve skills, and eval cases in exactly TWO places. Every other harness had zero cases, and
nobody had decided that: it was simply never visible, because nothing tracked the state of a
harness, only the state of a single rule inside one.

```bash
trimwrit audit --laptop
```

```
repo                       harness                                       lines sections rules cases   last run   with
----------------------------------------------------------------------------------------------------
~/.claude                  ~/.claude/CLAUDE.md                             212       13     1     1 2026-08-23      -
~/Code/trimwrit            ~/Code/trimwrit/examples/CLAUDE.md               18        0     3     3 2026-08-23      -
~/Code/wedpalette          ~/Code/wedpalette/CLAUDE.md                     309       13     0     0          -      -
...

106 harness file(s) in 28 repo(s)

24 repo(s) with zero cases, the number this command exists for:
  ~/Code/a11y
  ~/Code/agent-smith
  ...

2 repo(s) stale (last run older than 30 day(s)):
  ~/Code
  ~/Code/growth-cockpit

0 harness(es) with integrated rules but no evals dir, promoted with nothing to measure them:
  none.
```

`--laptop` scans `~/.claude` and `~/Code` (a root that does not exist is skipped, not an error);
`--roots` overrides with an explicit list, and with neither the scan is just the cwd. A harness
is `CLAUDE.md` at any depth, `.claude/rules/*.md`, or `.claude/skills/*/SKILL.md`, and it belongs
to the nearest ancestor holding a `.git`, file or directory, so a worktree checkout of the same
repo is never counted as a second one. `--stale DAYS` (default 30) controls the second bucket,
and a repo with cases that has never run at all counts as stale regardless of the threshold:
nothing measured is worse than something measured a while ago. `--json` prints every computed
field for scripting.

## Bringing the existing rules in

`audit` only counts rules that went through this tool's own `integrate` step, which means it
counts almost nothing on a real laptop. Dylan, 2026-09-01, on why that is worth fixing: "je veux
normaliser, optimiser, tracker, state, et self refine mes harness. trimwrit me semble un bon
moyen", then, on `audit` reporting 24 of 28 repos at zero cases: "ca sert pas qu'a mesurer. mais
aussi a structurer, self improve etc...". A CLAUDE.md written before trimwrit existed, which on
most repos is nearly every line of it, carries no case and no marker, so the loop (log, case,
integrate, run, prune) cannot see it at all: not in `prune`, not in `viz`, not in `audit`'s rule
count. `adopt` closes that gap without inventing evidence that is not there:

```bash
trimwrit adopt --roots ~/Code/growth-cockpit
```

```
~/Code/growth-cockpit  10 harness file(s)  72 adopted, 1 promoted, 0 gone, 0 changed since last run

1 repo(s), 10 harness file(s), 73 rule unit(s) tracked (72 adopted, 1 promoted, 0 gone), 0 changed since last run.
```

It walks the same repos `audit` would (same `--roots`/`--laptop` default, same exclusions, same
repo attribution), and for every harness file it finds, splits the file into rule UNITS: a `## `
section, heading line through the line before the next heading or EOF, or the whole file when
there is no `## ` heading at all. Each unit becomes one line in `.trimwrit/rules.jsonl`, keyed
by `(file, heading)` so its id is stable across runs:

```json
{"id": "A0007", "file": "CLAUDE.md", "heading": "Rule #1", "start": 40, "end": 46, "lines": 7,
 "sha256": "a3f2c9d1...", "status": "adopted", "case": null, "adopted": "2026-09-01",
 "seen": "2026-09-01"}
```

A section that already carries a real trimwrit marker (read through `integrate.py`'s own
parser, never a second regex) is not adopted, it is already the loop's: it comes back
`status: promoted` with the `rules` it names, so the registry stays complete without ever
overclaiming a rule this tool did not write. A re-run updates a surviving unit's line range and
sha in place; a unit whose `(file, heading)` no longer exists goes `status: gone` and is kept,
never deleted, because a rule that vanished is a fact worth keeping too. `--dry-run` computes
and prints the same report with no write at all, and it never touches what already exists: an
empty `.trimwrit/ledger.jsonl` and an `evals/README.md` are created only where the repo has
neither yet.

`audit` then reads the registry back: a new `adopted` column next to `rules`, and one more
summary bucket, `N adopted rule(s) with no case across M repo(s)`, the number this command
exists to make visible. A repo `adopt` has never touched prints `-` in that column, not `0`, so
a machine nobody has run this on is never mistaken for one with nothing to adopt.

## Eval banks: one standard, not a blank page each time

A rule case replays a correction. A **bank** measures a judgment the machine repeats (a
classifier, a judge, a drafter) on many labeled inputs, against a bar declared before the first
run. `trimwrit bank new` lays one out:

```
trimwrit bank new ticket-route --judges "Does the router send a ticket to the right queue" \
    --bar "accuracy >= 0.9" --model claude-sonnet-5-5 --producer router.py:route \
    --label-source "the support lead, by hand"
```

It writes `CODEBOOK.md` (why the judgment, the six row keys, the bar, dated changes), an empty
`CORPUS.jsonl`, `run.py` and a test asserting `bank.self_check(HERE) == []`. Every row of the
corpus carries `id`, `input`, `expected`, `why`, and optionally `split` (dev or holdout) and
`label_source`; `expected` is never written by the model the bank judges.

### The run.py shape

A standard run.py declares constants and two hooks, and hands the run to the library. It
imports `trimwrit`, so the python that runs it must find the package (`pip install trimwrit`,
or the checkout on `PYTHONPATH`); the separate venv of `--engine inspect` needs the same.

```python
import sys

# a repository that wraps the kit puts its sys.path line here, before the import
from trimwrit import bank

MODEL = "claude-sonnet-5-5"          # a full model id, or None for a deterministic bank
EFFORT = "medium"                    # None when MODEL is None
BAR = {"accuracy": 0.9}              # the same line in CODEBOOK.md section 2; n_min optional
LABEL_SOURCE = "the support lead, by hand"

def answer(case, model=MODEL, effort=EFFORT):   # answer(case) when MODEL is None
    ...                                          # the producer's own call; it reports its cost
                                                 # with bank.note_usage(envelope)
def grade(case, got):
    return got == case["expected"]

if __name__ == "__main__":
    sys.exit(bank.main(__file__))
```

`bank.note_usage` takes the `claude -p --output-format json` envelope as it comes back, or a dict
{model, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, cost_usd}; called on
the thread that runs answer(), it counts that call against its case.

The guard is exactly `sys.exit(bank.main(__file__))`: bank.main reads the flags from the
command line, and nothing else runs under the guard.

Optional: `FIELDS` (canonical key to row key), `JOBS`, `WAIVE`, and the hooks `score(rows)`,
`ideal(case)`, `mutate(case, ideal)`, `cache_key(case)`, `stamp()`. No other function is
called. A run.py with its own `main`, argparse, or a call to `write_release`, `release_doc` or
`run_path` is refused.

`bank.main` (trimwrit/bank_run.py) is the whole runner. `python3 run.py` runs a release: the
self check, every case answered and graded, a repeat sample, the downshift probes, then
`RUNS/<stamp>.jsonl` and a schema 2 `RELEASE.json` (the eight envelope keys plus effort,
inputs_sha, bar_sha, bar_since, usage, wall_s, repeats, splits, engine, standard). Exit 0 passed,
1 below the bar, 65 refused (each refusal one JSON line on stderr), 2 no such engine. Its flags:

| flag | does |
|---|---|
| `--self-check` (`--offline`) | lint plus the grader mutation; no model call, nothing written |
| `--ids a,b`, `--split dev\|holdout` | a partial run: graded and printed, no release |
| `--repeats K`, `--repeat-sample S` | repeat passes (default 1) over a sample (default 8) |
| `--no-probe`, `--probe-sample N` | skip or size the downshift probes (default 20) |
| `--jobs N` | engine threads (default `JOBS`, else 4) |
| `--engine trimwrit\|inspect` | `inspect` runs on Inspect AI, installed in a separate venv |
| `--json` | print the release |

The downshift probes are the old scaffold's: a bank grading a top-tier model (`bank.SMALLER`:
opus to sonnet, fable to opus) asks ONE smaller model the same question on a deterministic
sample, and a bank above medium effort (`bank.EFFORT_LADDER`) asks the same model one effort
lower. Their summaries go under `downshift` and `downshift.effort`; no probe changes `passed`.

### The rules

`bank.lint(bank)` reads the bank statically (it imports nothing); `bank.self_check(bank)` adds
the grader mutation. Each refusal names its rule, what it saw, and the exact fix.

| rule | refuses | lifted by |
|---|---|---|
| `bar-moved` | a BAR not written in CODEBOOK.md section 2, changed since the release with no dated line, or a BAR with 2+ metrics and no score() | the line `accuracy >= 0.9` in section 2; `- <date>: bar changed from ... to ..., because ...` in section 3 |
| `grader-cannot-fail` | a grader that refuses the expected answer, or accepts a wrong one | compare `got` with `case["expected"]`, or define `mutate(case, ideal)` |
| `label-by-judged-model` | rows with no label source, or labeled by the judged model or its family | `LABEL_SOURCE`, or relabel by a person or another family |
| `no-holdout` | fewer holdout cases than max(5, a fifth of n) | `"split": "holdout"` on more rows, or a dated `WAIVE` |
| `corpus-too-small` | fewer than 30 cases | more labeled cases, or a dated `WAIVE` |
| `bespoke-runner` | its own main, argparse, a call of `write_release`, `release_doc` or `run_path` in any non-test .py of the bank, a guard other than `sys.exit(bank.main(__file__))`, no answer or grade, a RELEASE.json bank.main did not write (schema 1) | the shape above (`trimwrit bank migrate`), or a `custom_runners` entry in the waiver list |
| `corpus-changed-since-release` | inputs edited after the release (the release reads as not released); `inputs_sha` covers every file of the bank but RELEASE.json, RUNS/ and its tests, so a living ledger appended to by hand does not belong in a bank directory | rerun `python3 run.py`; move a ledger out of the bank |
| `model-not-pinned` | an alias or latest pointer, a missing EFFORT, a model a deterministic bank calls; a MODEL and EFFORT a schema 2 release cannot record is refused before any call, whatever the waiver list says | a full model id and its effort (`EFFORT = "model-default"` when the producer passes none), or `MODEL = None` |
| `cost-not-recorded` | a model bank whose answers report no call (one canary case is answered alone first, so a silent bank stops after one call; a refused run's answers go to `RUNS/<stamp>.refused.jsonl`, never to the cache) | call through a path that calls `bank.note_usage` |
| `no-repeat` | `--repeats 0` on a release, a deterministic bank answering differently on a repeat | the default repeats; a pure `answer()` |
| `corpus-untyped` | no CORPUS.jsonl, a row lacking id, input, expected or why, a duplicate id, a bad split | the keys on every row, or `FIELDS` |

`WAIVE = {"corpus-too-small": {"since": "2026-11-14", "why": "..."}}` in run.py lifts
`corpus-too-small` or `no-holdout` only, for 90 days from `since`. A renewal is a dated edit of
`since` in git, reviewed like a bar change.

### Moving a project's banks: waivers, check --strict, migrate, parity

A project migrating many banks keeps the rules each does not meet yet in
`.trimwrit/bank-waivers.json`:

```json
{"since": "2026-11-14", "why": "the standard landed",
 "banks": {"career/x-evals": ["no-holdout"]},
 "custom_runners": {"career/y-evals": "its own loop"},
 "hand_look": {"career/z-evals": "read by a person"},
 "exclude": ["career/drafts"]}
```

A key is the bank's path relative to the directory holding `.trimwrit/`. `bank.main` reads the
nearest list walking up from the bank, and stops at a directory holding `.git`. A refusal of a
rule listed for that bank is printed as `{"waived": ...}` and named under `waived` in the
release, never an exit 65; a `custom_runners` entry waives `bespoke-runner`; `hand_look` waives
nothing (the strict check only counts it). Any other rule is refused as before. `check --strict
--waivers F` reads another file, but bank.main never does.

```
trimwrit bank check --strict --dir career [--waivers F] [--json]
trimwrit bank check --strict --dir career --write-waivers --why "the standard landed"
trimwrit bank check --strict --dir career --shrink-waivers
```

`check --strict` finds every bank under the directory (a `*-evals` directory, or one holding
RELEASE.json, CORPUS.jsonl or CODEBOOK.md), lints each, runs `run.py --self-check` for each bank
whose guard is the standard one (under `TRIMWRIT_BANK_SELF_CHECK=1`: bank.main takes the self
check whatever argv says and a model call raises; a model call at module level is not stopped),
and prints one line per failing refusal, then the counts: on the
standard, waived, failing, custom runners, hand look, excluded, and the waived rules a bank no
longer triggers. Exit 1 on a failing bank. `--write-waivers` writes the list once from today's
refusals; it refuses when the list exists, because the list only shrinks. `--shrink-waivers`
drops the rules no bank triggers any more. `bank.check_strict(root, rel_dir)` returns the same
result for a project's own test.

```
trimwrit bank migrate career/x-evals --write --label-source "the ops lead" --legacy-out old/run.py
python3 career/x-evals/run.py
trimwrit bank parity career/x-evals --legacy old/run.py
```

`migrate` rewrites a run.py laid out by the old scaffold: it removes its `main`, its `__main__`
guard and `import argparse`, adds `import sys` and `LABEL_SOURCE` when missing, sets `EFFORT =
None` when `MODEL` is None, and appends the `bank.main` guard; every other line stays byte
identical. Without `--write` it prints the diff and the refusals left. `parity` replays the old
runner on the answers of the new run (no producer call), captures the release it would have
written, and compares `passed`, `n` and every BAR metric with the new RELEASE.json: exit 0 when
they agree, 1 with each difference when not.

`trimwrit bank check --dir <path>` (not strict) still reads every `RELEASE.json` under a
directory and exits 1 on one without the envelope. The producer's door reads
`bank.released(path)`: true only for an enveloped release with `passed: true`, and for schema 2
only while its inputs are the ones graded.

### Reuse or build, and which banks run

Seven banks checking the same judgment on seven instances, each built from scratch, is what
happens when nothing asks first whether a bank already grades it. A project plugs its registry
in `.trimwrit/bank.json`:

```json
{"registry": "tools/harness_registry.py:make", "axes": "tools/axes.py:axes"}
```

The callable (given the root when it takes an argument) returns any object with
`assignments()` {key: bank}, `banks()` {bank: judges line} (`route.codebook_judges` reads the
`# <judges>: the codebook` H1), `families()` {name: {"members", "home", "why"}},
`producer_of(key)`, `family_of(key, judges, producer)` and `layers(key)`, plus an optional
`ask(prompt, schema)` for its own model call (`trimwrit/route.py` documents every optional hook).

```
trimwrit bank route acme/email --judges "first touch figures against the record" [--producer a.py,b.py] [--json]
trimwrit bank explain acme/email [--json]
trimwrit bank facets '{"key": "acme/email", "meta": {"lang": "fr"}}' [--json]
```

`route` answers in a fixed order, the first step that answers wins: the key already has a bank
(reuse); a bank's judges line equals this one (reuse); the keys with the same producer share one
bank used twice or more (reuse); the registry names a family (extend its home, reuse it when the
registry says its cases already hold this instance); banks sharing two words or more and a third
of the shorter line are candidates, none means new. Candidates go to the registry's `ask()`;
without one the answer is `ask` and the command exits 3. `explain` prints `layers(key)` one line
per layer with its bank's release status read through the kit (released, failing, unreleased,
invalid; a layer with `"slice": ["types", name]` reads that slice).

A release may carry slices, `types` and `instances`, each {name: {"passed", "n", ...}}
(`write_release(types=..., instances=...)`, read back by `bank.released_slice(bank, kind,
name)`; `by_type` and `by_instance` are read as aliases), and facets, `covers` {axis: [values]}
and `by_facet` {axis: {value: {"n", "metric"}}} (`facets.release_extra`). `trimwrit/facets.py`
holds the axes registry (an `Axis` is a name, a vocabulary, a resolver and a why) and the
divergence rule: an axis earns its own slice only when two of its values each hold 20 cases and
their metric differs by more than 0.10. `facets` answers per axis: covered, pooled, extend, new
or unknown.

## Budgets: what loads every turn

A rule written into an always-loaded file is reread on every turn of every session, and nothing
in the loop above stopped such a file from growing: one global CLAUDE.md reached 14.7k tokens.
`trimwrit preamble` measures what a repository and the user layer load each time: the root's
`CLAUDE.md` (and `.claude/CLAUDE.md`), `~/.claude/CLAUDE.md`, `~/.claude/rules/*.md` as one piece,
and the project's memory index `MEMORY.md`. A nested CLAUDE.md loads only when a file under it is
read, so it is not counted. The estimate is what the model sees: HTML comments (the rule markers)
stripped, UTF-8 bytes divided by 2.35. `--probe` also asks `claude -p` once and prints the input
tokens it really measured; `--user-dir` points at another user layer, `--json` prints the rows.

Budgets live in `.trimwrit/budget.json`:

```json
{"CLAUDE.md": 4000, "~/.claude/CLAUDE.md": 6000, "~/.claude/rules": 2000,
 "MEMORY.md": 1500, "outreach/CLAUDE.md": 1200}
```

`preamble` exits 3 when a piece is over. `integrate` holds the same line: a write that leaves a
budgeted file over its budget, and larger than it was, is refused with exit 3 and an
`over-budget:` message that says where the rule goes instead (a skill whose description names
the situation, or the story in the history doc, with one line in the always-loaded file naming
the door). Rewording a rule shorter always passes. `trimwrit relocate <rule-id> --to <file>
[--from <target>]` moves a rule block, marker and paragraph, out of the file that holds it, and
prints the `trimwrit run --case` line that measures the rule in its new home.

A budget holds the total; three more refusals hold the shape of each rule written into an
always-loaded target (any file named CLAUDE.md, a preamble piece, or a budgeted key). Each exits 3:

- `rule-too-long:` the rule text is over three lines, a line counted once per 100 characters so
  one giant line cannot dodge it. A rule kept there is its imperative, the name of its door and
  its marker; its story goes to the repository's history doc, and a situational rule goes to the
  SKILL.md of its situation (`trimwrit relocate`).
- `no-door:` `--door <path or plugin>` is missing or names nothing that exists (a path under the
  root, `~` expanded or absolute; a plugin in `<user-dir>/plugins/installed_plugins.json` or under
  `<root>/plugins/<name>/`). When the rule text does not already name the door, ` Door: <door>.`
  is appended before the length is counted.
- `no-description:` a `SKILL.md` target has no frontmatter `description` (in the file, or in the
  rule text for a new file, whose frontmatter is then written first). A skill is picked by its
  description alone, so a rule in a skill without one is never read. A SKILL.md needs no door and
  has no line cap: it loads only when its situation does.

Most lines reach a CLAUDE.md by hand, not through `integrate`. The `preamble-gate` plugin (see
[Gates](#gates)) refuses a Write, Edit or MultiEdit that grows an always-loaded file past its
budget, read from the same `.trimwrit/budget.json` and from a user layer in
`trimwrit-gates.json`:

```json
{"preamble-gate": {"preamble_budgets": {
  "~/.claude/CLAUDE.md": 5000, "~/.claude/rules": 1700, "MEMORY.md": 4000, "CLAUDE.md": 15000}}}
```

A rule moved into a skill is only read when the skill fires. `trimwrit skills [--days 30]
[--check] [--transcripts DIR] [--refusals PATH ...] [--json]` reads the Claude Code transcripts
(`~/.claude/projects`, only the files modified inside the window) and prints, per skill (the
user's, the project's `.claude/skills`, the installed plugins'), its invocations and distinct
sessions, the ones that never fire first. `--check --refusals door-refusals.jsonl` exits 1 when a
skill holding a trimwrit rule did not fire in 14 days while a door its rule names refused in
them: `skill outreach: rule R7 door send-gate refused 4 times in 14 days, the skill never fired:
rewrite its description so it triggers`.

## What this is not

**Not a memory.** Claude Code has had automatic `feedback` memories since v2.1.59. This tool
does not store what you like; it writes rules and it deletes them, and the deleting is the part
you cannot get anywhere else.

**Not an eval runner.** The format belongs to `claude plugin eval`. `trimwrit run` exists
because that one ablates a plugin and cannot ablate a CLAUDE.md.

**Not self-improving, and it does not learn.** Nothing here happens without you: you tag the
correction, you write the rule, you approve the deletion. What it removes is the ability to add
a rule without evidence, or to keep one after the evidence is gone.

## Dogfood

`evals/` holds this repo's own cases, generated by the tool from real corrections, and
`examples/CLAUDE.md` holds the rules they justify. `trimwrit run --target examples/CLAUDE.md`
reproduces the table above. That is 3 cases; the same loop on a real harness, 351 corrections
and 15 cases measured rule by rule, is [In production](#in-production).

`tools/no-bad-dashes.py` enforces the repo's headline rule on the repo itself, and it exists
because the obvious shell check does not work: a `grep -rn` written over the two characters
reported a clean tree on macOS with zsh while three em-dashes sat in a test file inside it.
The first version of the scanner then did the same thing to itself, trusting `git ls-files`,
which succeeds with empty output before anything is staged. Both misses are in the tests.

`tools/no-private-data.py` guards the production snapshot the same way. It fails the suite on
an email address or a phone number in any tracked file, outside an allowlist of two addresses
that name nobody (a test repository's git identity, the SSH user of GitHub remotes). The phone
shapes are the international ones (a plus prefix, with even or mixed grouping), the French ten
digits in pairs or unbroken, and the North American form with parentheses, hyphens or dots.
Under `docs/production/` it also fails on a `text`, `consequence`, `session`, `session_id`,
`reason`, `rule`, `value`, `source` or `target` key, the fields of the ledgers that hold what a
person said, a rule's words or a path that names one, and on a `case` value that is not a bare
number (`0064`) or `(unnamed)`, since a case directory's name is a slug of the correction it
came from. It reads files the way the dash scanner does, a file that is not valid UTF-8 is read
with its bad bytes replaced rather than skipped, and a scan that read zero files exits 2
instead of passing.

## Commands

| | |
|---|---|
| `trimwrit log` | record a correction, verbatim |
| `trimwrit show` | the ledger, folded |
| `trimwrit pending` | tags that have earned a rule, and by which route |
| `trimwrit case` | a correction becomes a native eval case |
| `trimwrit check` | prove every grader can actually fire, before a run trusts it |
| `trimwrit integrate` | write the rule, with its case, its incident and its door; refused over a budget, over three lines, with no door, or into a skill with no description |
| `trimwrit preamble` | what loads into every session, in tokens, against `.trimwrit/budget.json` |
| `trimwrit relocate` | move one rule block out of an always-loaded file into a skill or a doc |
| `trimwrit skills` | per skill, its invocations and sessions from the transcripts; `--check` flags a skill that never fires while its rule's door refuses |
| `trimwrit run` | run the cases with the rule and without it; `--decide` runs until the numbers decide |
| `trimwrit prune` | rules that no longer earn their place |
| `trimwrit viz` | serialize the pipeline into a payload and open it as a canvas |
| `trimwrit stats` | aggregate a runtime ledger and flag dead weight and friction, no deletion |
| `trimwrit report` | the whole life of one harness from its own ledgers: counts, dates, doors and case deltas, never a correction's words |
| `trimwrit audit` | one table for every harness on the machine, and which ones have no case |
| `trimwrit adopt` | bring the rules written before trimwrit existed into its registry, with no case |
| `trimwrit map` | every harness of every repo as a coverage tree, in one self contained page |
| `trimwrit bank` | `new` lays out a bank on the standard shape, `check` reads every RELEASE.json against its envelope, `check --strict` holds every bank to the standard and the waiver list, `migrate` rewrites an old scaffold run.py, `parity` replays its old runner on the new answers, `route` says reuse, extend or new for a key, `explain` lists the banks that run on it, `facets` routes it per axis |

## See it

`trimwrit viz --target CLAUDE.md` turns the whole loop, correction to gate to case to rule, into
one graph and opens it as a local canvas: a self contained page with the graph compressed into
the URL's hash fragment, so nothing leaves the machine. `--json` prints the raw document, and
`--no-open` prints the URL without launching a browser.

Built with components from [approvals-ui](https://github.com/DylanMerigaud/approvals-ui).

![trimwrit viz](docs/viz.png)

`viz` draws one rule file. `trimwrit map --laptop --out map.html` draws every harness of every
repo: one folding tree per project, then the kind of harness (rule files and cases, doors,
learning), down to each item, each one covered or a gap with what to do about it, and the
heaviest gaps first. The page is one self contained file with its data embedded and no script
from anywhere, so it opens from disk or publishes anywhere as is, and it reads on a phone.
`--json` prints the document instead (`"v": 1`: types, states, items with an arbitrary `path`
under their type, errors). A project adds its own kinds of harness by writing a document of its
own and rendering both: `trimwrit map --from base.json --extra evals.json --out map.html` merges
the extra's types, states, items and errors, the later file winning on a key. An item with an
unknown type or state is listed on the page as an error, never a crash.

## State

Claude Code only. The case format is Anthropic's, the ledger and the runner are not, and nothing
here has been ported to Codex or Gemini yet.

The optional hook in `hooks/` is **not wired**, and it is off by filename rather than by
omission: Claude Code auto-discovers `hooks/hooks.json` at a plugin root whether or not the
manifest mentions it, so the config ships as `hooks/hooks.disabled.json`. Rename it to turn it
on, and read `hooks/notice-correction.sh` first, because it runs on every prompt you type.

MIT.
