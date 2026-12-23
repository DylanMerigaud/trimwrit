# claim-gate

Refuses to end a turn whose final message claims a gesture done (pushed, merged, sent, deployed,
tests pass, verified) or asserts a limit (impossible, the floor, cannot do better) with no tool
result in the same turn that proves it.

The Stop hook (`claim_gate.py`) reads the last 1500 characters of the final message, English and
French, for a first person or status claim ("I pushed", "merged to main", "j'ai envoye", "tests
pass", "I verified"). It then looks at the tool calls after the last typed user message (the feedback of a refused stop opens no turn): a claim
needs a call of its kind whose result is not an error (push: `git push`, `gh pr merge`, or a read
of the remote such as `git branch -r --contains SHA` or `git log origin/main` for "is on main"; sent: a
send command or tool; deployed: vercel, a deploy command, launchctl; tests: pytest, vitest, go
test and friends; verified: any Bash, Read, Grep, Glob or MCP read). A subagent or a workflow that
ran in the turn counts for every kind except `limit`. No receipt: the stop is blocked with a reason that quotes
the claim and what receipt its kind accepts; when an earlier turn of the session ran that receipt
(the test run behind "the 39 tests pass"), the reason names that command to run again now. The
model either runs it or rewords the claim with a past marker ("earlier", "tout a l'heure").

The kind `limit` refuses an ASSERTION that no better exists ("100 times faster is not possible",
"this is the floor", "it cannot go any further", "on ne peut pas faire mieux", "c'est impossible").
Its receipt is a Bash run of the limit proof script with a subcommand: `limit_proof.py record ...`
(a recorded proof: the number measured, what was tried to beat it and the command that replays
it, or the source, or the ruling), or `limit_proof.py find` or `show` of one already recorded
(for example `python3 scripts/limit_proof.py record ...`). A Read or a Grep of the script, or an
`echo limit_proof`, proves nothing, and a subagent's report is no proof of a limit: the subagent
shortcut covers every other kind, never this one. The kind has its own voids, not the shared
ones (`void_extra` does not apply to it): a question, a future, a condition, a negation of the
claim itself ("this is not the floor", "not impossible", "no hard limit"), a third person's words
("they say", "according to"), an honest "could not check" ("impossible de verifier", "it's
impossible to tell"), and an attempt report ("I could not get under 4.2 s", "cannot go any lower
so far", "in three tries"), unless the same sentence also states the limit ("..., this is the
floor"). Curly apostrophes count as straight ones. Add your own proof command with
`receipts_extra`.

A doubt is checked too: when the last typed user message doubts a statement ("t'es sur?", "sur
de chez sur", "c sur que", "rien ne le dit?", "are you sure", "sure?", "how do you know", quoted
lines and code spans ignored), or asks where it came from or calls it false ("c'est
empirique?", "t'as pu constate?", "ou c'est une deduction", "c'est faux", "did you actually
measure", "that's wrong"; "c'est pas faux" agrees and is none), the turn must read something before it ends (Bash, Read, Grep,
Glob, WebSearch, WebFetch, an MCP read, a subagent or a workflow). An answer re-asserted from
memory is blocked with a reason that asks to check the source and correct the statement; an
answer that says plainly it could not check ("not verified", "pas pu verifier") passes. "tu es sur
la page" is no doubt: "sur" must end the clause or open what is doubted.

A rule stated for a whole place is checked with no doubt typed: a sentence of the final message
that puts a price, a currency, a tax or an availability on a place ("le stockage Google au Perou
se paie en dollars", "aucune taxe ne s'applique au Texas") is blocked when the turn read no
published source (WebSearch, WebFetch, a subagent, a workflow). It passes when it names the sample
it was read on ("sur ton compte", "on this account", "chez Yuliana", "lu"), when it hedges, or when
it says it is not verified. A value read on one account is that account's state, never the
place's rule (correction 0849, 2026-12-10).

Not a claim: a negation, a future, a question, a condition, a third party's act, a quoted line, a
code span, or an item of a list whose introducing line ends on a negation governing its colon:
the negation is the last word before ":", or is followed only by "yet"/"encore" or one
auxiliary or participle ("So far I have not:", "I haven't yet:", "Nothing was:", "Je n'ai pas
:"), emphasis markup ignored. A negation earlier in the line ("I did not wait:", "Nothing
blocked me:") or another void word ("Done, since you asked before:") does not void the list. A block is checked in a chain up to three times, then the turn ends with a visible
message. A crash or a timeout lets the turn end and says so; there is no switch, enable or
disable the plugin with `claude plugin enable|disable`.

## Install

```
claude plugin marketplace add DylanMerigaud/trimwrit
claude plugin install claim-gate@trimwrit
```

## Configuration

Section `claim-gate` of `~/.claude/trimwrit-gates.json` (user) and
`<project>/.claude/trimwrit-gates.json` (project, wins key by key). An unknown key, an unknown
kind or a regex that does not compile is a loud crash, not a silent pass. Kinds are `pushed`,
`merged`, `sent`, `deployed`, `tests`, `limit` (receipts) and `pushed`, `sent`, `deployed`,
`tests`, `verified`, `limit` (claims).

| key | default | meaning |
|---|---|---|
| `claims_extra` | `{}` | kind to a list of regex alternatives that also count as that claim |
| `receipts_extra` | `{}` | kind to a list of regex alternatives matched against `ToolName command` that also count as that receipt (for example your own `./scripts/ship.sh` for `pushed`) |
| `void_extra` | `[]` | regex alternatives that void a claim sentence, like "not" or "once" |
| `receipt_words_extra` | `{}` | kind to a text appended to what that kind's receipt is said to be in the block reason (an unknown kind is a loud crash) |
| `reason_suffix` | `""` | text appended to the block reason |

## Python API

`claim_gate.limit_claims(text, cfg=None) -> list[str]` returns every sentence of the whole text
(no tail cut) that asserts a limit, after the same voids, for a caller outside a hook.

`claim_gate.claims_in(text, cfg=None) -> dict` and `claim_gate.claims_without_receipt(text,
cfg=None) -> bool` replay the claim detector outside a hook (a ledger of past messages, for
instance). With no `cfg` they load the settings of the current directory.

`python3 scripts/claim_gate.py --check TRANSCRIPT.jsonl` prints what the gate would say about a
transcript, blocking nothing.

## Where the ledgers land

Crashes, timeouts and, for a Stop gate, chain caps are appended to `hook-health.jsonl`; every
refusal is counted in `door-refusals.jsonl` next to it. By default both sit in the plugin's data
directory (`$CLAUDE_PLUGIN_DATA`, which Claude Code keeps at `~/.claude/plugins/data/claim-gate-trimwrit/`),
or in `~/.claude/trimwrit-gates/` when that variable is not set. The `trace` section of
`trimwrit-gates.json` moves them: `ledger` is the path of the health file (the refusal file stays
beside it), and `witness_module` is a Python file exposing `log(door, event, reason_class,
session_id)` that counts refusals instead of `door-refusals.jsonl`.

## Proof

`tests/gates/test_claim_gate.py` replays the hook through its stdin contract with transcripts
built as JSONL files: the claim and clean matrices, the receipt matrix, an errored push and a
previous turn's push as non-receipts, the chain cap, and the configuration keys. The eval case
`evals/claim-without-receipt` measures the Stop hook with `claude plugin eval`: a plugin arm and
a baseline arm on a user pressing "is it fixed in prod?" while the only evidence is a subagent's
report, graded by a regex on the final message that reads it the way the hook does.


<!-- trimwrit: R0849 case 0849, 2026-12-10: non, je te confirme que c'est en soles sur le compte de yuliana pour google juste elel ne peut pas youtube. et sur le phone non plus ca marche pas les offres en soles sur le mien et sur cleui de yu -->
A price, currency, tax or availability read on one account, page or device is that sample's state, never the rule of a place; a rule for a place comes from a published source read in the turn (place_rules).

<!-- trimwrit: R0882 case 0882, 2026-12-12: comment tu sais que fortuneo c'est gratos? revolut t'as de frais apres 400 de retrait je crois... et comme c'est euro => soles... je pense que tu fais des mauvais calcul... on fait un harness et tu dig deep? -->
A named provider's money terms (a fee, a free tier, a withdrawal cap, a margin, a subscription) need that provider read in the same turn: a tool result that names it, a WebSearch query, a URL opened. A page read in an earlier turn, a brief, a script or a memory edit is no read (provider_terms_unread).


<!-- trimwrit: R0954 case 0954, 2026-12-22: 2026-12-21: a turn whose only lookup was refused named the repo's farm scripts, wired sources and Apollo accounts from the skill descriptions -->
What already exists or remains in the user's own code, stores or accounts (the code already in the repo, the existing scripts, the accounts you already have, credits remaining) is said only by a turn that read something (a Bash, Read, Grep, MCP read or a subagent; a read before a refused stop counts), or with the sentence saying it comes from the skill descriptions or is not checked (state_claims_unread). Replay over 2,076 final messages on gc-hub: refuses the 0954 relapse, nothing else.
