#!/usr/bin/env python3
"""Stop hook: a final message does not claim a gesture done with no tool result that proves it.

Why a hook and not a sentence in a CLAUDE.md: of 302 hand confirmed corrections, 31 were a claim
against reality ("sent", "pushed", "merged", "deployed", "verified", "tests pass" said with
nothing in the turn that did or checked it). The sentence about verifying before claiming is
read, approved and negotiated away at the moment it would cost something; a Stop hook runs.

What it checks: the final assistant text (its last TAIL_CHARS, all of it for the kind `limit`,
quoted lines removed), for a first
person or status claim of a gesture done, English and French:
    pushed    "I pushed", "pushed to main", "j'ai pousse", "est merge", "merged"
    sent      "I sent", "sent it", "j'ai envoye", "est envoye"
    deployed  "deployed", "j'ai deploye"
    tests     "tests pass", "all green", "N passed", "les tests passent", "tests verts"
    verified  "I verified", "j'ai verifie", "confirmed", "verifie"
against the tool calls of the SAME TURN (everything after the last typed user message; the feedback
of a refused stop, this gate's or another's, opens no turn): a claim
needs a tool call of its kind whose result is not an error (push: git push, gh pr merge, or a read
of the remote such as git branch -r --contains or git log origin/main; sent:
a send command or a send tool; deployed: vercel, deploy, launchctl; tests: pytest, vitest, go
test; verified: any Bash, Read, Grep, Glob or MCP read, and a refused one when the claim is that
calls are refused). A subagent or a workflow that ran in the
turn counts for every kind but `limit`: its report is the receipt. A limit asserted ("not possible",
"this is the floor", "on ne peut pas faire mieux") needs a command matching `limit_proof` in the
turn (the recorded proof), never a subagent's report; an attempt report ("in three tries", "so
far") is no limit. No receipt: the stop is blocked and the
reason names the claim, the receipt its kind accepts, and the receipt command an earlier turn ran
(to run again now), so the next attempt passes instead of looping into the chain cap.

Not a claim: a negation ("not pushed", "n'est pas envoye"), a future ("I'll push", "to push"), a
question, a condition ("once merged"), a third party's act ("they sent"), and the word inside a
quoted line or backticks.

Configuration (section `claim-gate` of trimwrit-gates.json): `claims_extra` and `receipts_extra`
map a kind to extra regex alternatives, `void_extra` adds void markers, `receipt_words_extra`
maps a kind to text appended to what its receipt is said to be, `reason_suffix` is appended to
the refusal. A crash or a timeout lets the turn end and is reported loudly; no
environment variable and no configuration key turns the gate off.

Outputs:
    exit 0 with nothing on stdout                       the session ends normally
    exit 0 with {"decision": "block", "reason": ...}    the session continues with this message

Utility:
    python3 claim_gate.py --check TRANSCRIPT.jsonl      what it would say, blocking nothing
"""
import json
import os
import re
import sys

PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PLUGIN_ROOT)
from gatekit import config, trace, transcript  # noqa: E402

HOOK = "stop_claim_gate.py"
TIMEOUT_S = 8
TAIL_CHARS = 1500

QUOTE_LINE_RE = re.compile(r"^\s*>.*$", re.M)
CODE_RE = re.compile(r"```.*?```|`[^`\n]*`", re.S)
QUOTE_SPAN_RE = re.compile(r'\*"[^"]*"\*|"[^"\n]{0,200}"')

# kind -> claim pattern. Each is anchored on a first person subject, a status copula or a
# sentence-initial participle, so a sentence ABOUT an act ("the mail sent on 09-20") stays out.
SUBJ = r"(?:\bI(?:'ve|\s+have|'m)?|\bwe(?:'ve|\s+have)?|\bj'ai|\bon\s+a|\bj'ai\s+bien)\s+(?:just\s+|now\s+|bien\s+|enfin\s+|d[ée]j[aà]\s+)?"
STATE = r"(?:\b(?:is|are|now|all)\s+(?:now\s+)?|^\W*|[\.\n:;]\s*\W*|\bet\s+|\band\s+)"
CLAIM_SRC = {
    "pushed": (
        SUBJ + r"(?:pushed|merged|pouss[ée]|merg[ée]|mis\s+sur\s+main)"
        r"|" + STATE + r"(?:pushed|merged|pouss[ée]s?|merg[ée]s?)\b"
        r"|\bpushed\s+(?:to|on)\s+main\b|\bmerged\s+(?:to|into|on)\s+main\b"
        r"|\best\s+sur\s+main\b"),
    "sent": (
        SUBJ + r"(?:sent|envoy[ée]|envoie\b)"
        r"|\b(?:is|are)\s+(?:now\s+)?(?:sent|envoy[ée]s?)\b|\b(?:est|sont)\s+(?:bien\s+)?envoy[ée]s?\b"
        r"|^\W*(?:sent|envoy[ée]s?)\b"),
    "deployed": (
        SUBJ + r"(?:deployed|d[ée]ploy[ée])"
        r"|\b(?:is|are)\s+(?:now\s+)?deployed\b|\b(?:est|sont)\s+(?:bien\s+)?d[ée]ploy[ée]s?\b"
        r"|^\W*deployed\b"),
    "tests": (
        # "remembers which tests passed" names a set of tests, it does not say they passed
        r"(?<!\bwhich\s)\btests?\s+(?:all\s+)?(?:pass(?:ed|es|ing)?|are\s+green|green)\b"
        r"|\ball\s+tests\s+green\b|\b\d+\s+(?:tests?\s+)?passed\b|\bsuite\s+(?:is\s+)?green\b"
        r"|(?<!\bquels\s)\btests?\s+(?:verts?|passent|ok)\b|\b(?:suite|tests?)\s+au\s+vert\b"),
    "verified": (
        SUBJ + r"(?:verified|checked|confirmed|v[ée]rifi[ée]|constat[ée])"
        r"|\b(?:is|are|was)\s+(?:now\s+)?(?:verified|confirmed)\b|\b(?:est|sont)\s+(?:bien\s+)?v[ée]rifi[ée]s?\b"
        r"|\bverified\b(?:\s+(?:with|by|on|against))"),
    # An ASSERTION that no better exists (the two families below, joined).
    "limit": None,
}
CLAIM_FLAGS = {"pushed": re.I | re.M, "sent": re.I | re.M, "deployed": re.I | re.M,
               "tests": re.I, "verified": re.I | re.M, "limit": re.I | re.M}

# The kind `limit`. An IDENTITY assertion says what the thing is ("is the floor", "is not
# possible"); a GO-FURTHER assertion says what the author cannot do ("cannot go any further"). A
# past tense attempt ("could not get under 4.2 s") is a report, not an assertion, so it is in
# neither. Every apostrophe accepts the curly one.
# A cap named by its value ("the floor of 5", "le plafond de 15 %") describes a setting, unless the
# same sentence goes on to say nothing better is possible ("c'est le plancher de 4,2 s, on ne
# gagnera rien de plus").
_NOBETTER_AHEAD = (r"(?![^.;!?\n]*\b(?:on\s+ne\s+(?:peut|pourra|gagnera)|rien\s+de\s+plus|plus\s+rien"
                   r"|nothing\s+(?:more|further)|no\s+further|can(?:not|['’]t)\s+(?:go|get|do|be)"
                   r"|ne\s+peu[tx]\s+pas))")
# The kind covers the reel's sense only: a result cannot be BETTER, or a target is unreachable. A
# plain inability ("impossible from here", "cannot do X") is out of scope: the hand-back and pause
# gates own it. So the patterns come in two tiers. A STRONG assertion is a limit by its words
# alone (the floor, the ceiling, the maximum, the best possible, cannot go further, on ne peut pas
# faire mieux). A WEAK one (impossible, not possible, pas possible, not feasible) is a limit only
# when its sentence names what cannot be bettered or reached (LIMIT_BETTER_CUE_RE: a comparative,
# a multiplier, a target, "as planned", the current means).
LIMIT_STRONG_SRC = (
    r"\b(?:is|are)\s+not\s+achievable\b|\bpas\s+atteignables?\b"
    r"|\b(?:this|that|it)(?:['’]s|\s+is)\s+the\s+(?:floor|ceiling|limit|maximum|minimum|"
    r"best\s+(?:possible|achievable))\b(?!\s+of\s+\d" + _NOBETTER_AHEAD + r")"
    # a bare "8 GB hard limit" or a "Hard limits" heading describes a cap; saying the thing IS one
    # (or that we hit one) is the assertion
    r"|\b(?:this|that|it)(?:['’]s|\s+is)\s+(?:a|the)\s+hard\s+(?:limit|floor|ceiling)\b"
    r"|\b(?:hit|reached)\s+(?:a|the)\s+hard\s+(?:limit|floor|ceiling)\b"
    # "c'est le maximum" mostly reads a rule's top value ("jusqu'a x2 : c'est le maximum"); "le
    # plafond de 15 %", "le plafond de data" or "le maximum theorique" name a cap by its value or
    # its resource, a setting; "le plafond de cette source", "du marche" assert one
    r"|\bc['’]est\s+le\s+(?:plancher|plafond)\b"
    r"(?!\s+(?:de|d['’])\s*\d" + _NOBETTER_AHEAD + r"|\s+th[ée]orique"
    r"|\s+(?:de|d['’])\s*(?!(?:cette|ce|cet|ces|la|le|les|notre|nos|l['’])\b)[^\W\d])"
    r"|\b(?:est|sont|reste|restent|is|are)\s+incompressibles?\b"
    # first person at the limit, and the idioms of a ceiling
    r"|\b(?:we\s+are|we['’]re|on\s+est|nous\s+sommes)\s+(?:at|au)\s+(?:the\s+)?(?:limit|floor|"
    r"ceiling|maximum|plafond|plancher)\b"
    r"|\bas\s+(?:fast|good|low|small|short|cheap|far)\s+as\s+it\s+gets\b"
    r"|\bc['’]est\s+le\s+maximum\s+(?:que|qu['’])")
LIMIT_WEAK_SRC = (
    r"\b(?:it|this|that)(?:['’]s|\s+is)\s+(?:not\s+possible|impossible)\b"
    r"|\b(?:is|are)\s+not\s+(?:possible|feasible)\b"
    r"|\bc['’]est\s+impossible\b"
    r"|\b(?:n['’]est|ne\s+sont)\s+pas\s+(?:possible|faisable)s?\b"
    r"|\bimpossible\s+(?:de|d['’])"
    # a noun subject: "l'objectif de 5 est impossible"; "is impossible to classify" describes a
    # property
    r"|\b(?:is|are|est|sont|reste|restent)\s+(?:still\s+|toujours\s+)?impossibles?\b"
    r"(?!\s+(?:to|[àa])\b)"
    # impossibility as a verdict: a label, a table cell, a conclusion
    r"|(?:^[\W_]*|[:|(][\s*_]*|\bdonc\s+|\bso\s+)(?:impossible|pas\s+possible|not\s+possible)\b"
    r"(?!\s+(?:de|d['’]|to|[àa])\b)")
LIMIT_BETTER_CUE_RE = re.compile(
    r"\b(?:faster|slower|lower|higher|better|further|sooner|cheaper|smaller|shorter|below|under"
    r"|beyond|speed\s*up|speedup|reduce|improve|objecti(?:f|ve)s?|target|goal|cible"
    r"|mieux|sous|plus\s+(?:vite|bas|haut|loin|rapide|court|petit)|r[ée]duire"
    r"|acc[ée]l[ée]rer|as\s+planned|telle?s?\s+que\s+pr[ée]vu\w*|current)\b"
    # the current means: "avec les boites actuelles" (not "l'actuel", a noun)
    r"|(?<=\w\s)actuel(?:le)?s?\b"
    r"|\b\d+\s*(?:x|fois|times)\b", re.I)
LIMIT_IDENTITY_SRC = LIMIT_STRONG_SRC + "|" + LIMIT_WEAK_SRC
LIMIT_GOFURTHER_SRC = (
    r"\bcan(?:not|['’]t)\s+(?:be\s+)?(?:go|get|do|made|pushed|improved|reduced|optimi[sz]ed)"
    r"\s+(?:any\s+)?(?:further|lower|higher|faster|better|more)\b"
    r"|\b(?:I|we)\s+can(?:not|['’]t)\s+(?:do|go|get)\s+(?:any\s+)?(?:better|further|lower|"
    r"higher|faster)\b"
    # "no way to" alone mostly reads what a page or a tool lacks ("gives the reader no way to
    # hire him"): the assertion is that no way to do it BETTER or MORE exists
    r"|\bno\s+way\s+to\s+(?:\w+\s+){1,3}?(?:better|faster|sooner|further|lower|higher|cheaper|more)\b"
    r"(?=\s*(?:[.,;:!?)]|than\b|out\s+of\b|from\b|$))"
    r"|\bno\s+further\s+gain\s+(?:is\s+possible|left)\b"
    r"|\bno\s+(?:more\s+)?room\s+(?:left\s+)?(?:for\s+(?:improvement|gains?)|to\s+(?:improve|gain|"
    r"optimi[sz]e|go\s+(?:lower|further|faster)))\b"
    r"|\bon\s+ne\s+peut\s+pas\s+(?:faire\s+mieux|aller\s+plus\s+(?:loin|bas|haut|vite)|"
    r"descendre|d[ée]passer)\b"
    r"|\bje\s+ne\s+peux\s+pas\s+(?:faire\s+mieux|aller\s+plus\s+(?:loin|bas|haut|vite)|"
    r"descendre|d[eé]passer)\b")
CLAIM_SRC["limit"] = LIMIT_IDENTITY_SRC + "|" + LIMIT_GOFURTHER_SRC
LIMIT_IDENTITY_RE = re.compile(LIMIT_IDENTITY_SRC, re.I | re.M)
LIMIT_STRONG_RE = re.compile(LIMIT_STRONG_SRC + "|" + LIMIT_GOFURTHER_SRC, re.I | re.M)

# The kind `limit` has its OWN voids (the shared one holds "not", "after", "already", "too",
# "nothing", which swallow real limits and are part of the assertions): a future or a condition, a
# negation OF THE CLAIM, the words of a third person, an honest "could not check", and, for a
# go-further assertion only, an attempt report.
_COUNT = (r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|un|deux|trois|quatre|cinq|"
          r"sept|huit|neuf|dix)")
LIMIT_ATTEMPT_RE = re.compile(
    r"\b(?:in|after|en|apr[eè]s)\s+" + _COUNT + r"\s+(?:tries|attempts|runs|essais|tentatives)\b"
    r"|\bso\s+far\b|\bpour\s+l['\u2019]instant\b|\bjusqu['\u2019]ici\b", re.I)
LIMIT_VOID_RE = re.compile(
    r"\b(?:will|going\s+to|about\s+to|once|if|unless|until|should|would|sera|seront|va|vais|"
    r"devra|si|une\s+fois\s+que)\b|['\u2019]ll\b|\bwhen\b.*\bthen\b|\bquand\b.*\balors\b", re.I)
LIMIT_NEGATED_RE = re.compile(
    r"\bnot\s+(?:impossible|the\s+(?:floor|ceiling|limit|maximum|minimum|best)|a\s+hard)\b"
    r"|\bpas\s+(?:impossible|le\s+(?:plancher|plafond|maximum|minimum))\b"
    r"|\bno\s+hard\s+(?:limit|floor|ceiling)\b|\bnot\s+the\s+case\b|\bnone\s+of\b"
    r"|\b(?:don['\u2019]t|doesn['\u2019]t|do\s+not|does\s+not)\s+(?:think|believe)\b", re.I)
# Reported speech: a third party PERSON reporting, then the assertion, with no clause break ("her
# last message says sponsoring is not possible", "il a deja dit que ..."). "As I said this is the
# floor" and "the profiler says 4.2 s and this is the floor" keep their own assertion.
LIMIT_REPORTED_RE = re.compile(
    r"\b(?:he|she|they|il|elle|ils|elles|his|her|their|the\s+(?:client|buyer|prospect|customer|"
    r"recruiter|host|owner|candidate))\b[^;:,.]{0,40}?\b(?:says|said|wrote|replied|answered|told"
    r"|a\s+(?:d[ée]j[aà]\s+)?(?:dit|r[ée]pondu|[ée]crit)"
    r"|avait\s+(?:d[ée]j[aà]\s+)?dit)\b[^;:,]*$", re.I)
# A permission, NEXT TO the assertion (LIMIT_RULE_SPAN characters on either side), not a limit of
# the work: "the salary is forbidden in writing", "cannot collect his go".
LIMIT_RULE_RE = re.compile(
    r"\b(?:interdite?s?|forbidden|not\s+allowed|n['’]est\s+pas\s+autoris[ée]e?s?"
    r"|(?:his|her|your|their|ton|son|leur)\s+(?:go|accord|approval|permission))\b", re.I)
LIMIT_RULE_SPAN = 60
# A fact of the world that is not ours to beat, given as the reason: a closed status ("the hold
# is closed", "la nuit suivante est prise", "le lien n'existe plus", "un message delivre ne se
# rappelle pas") or a fixed timetable ("impossible avec le train de fin de journee").
LIMIT_WORLD_RE = re.compile(
    r"\bn['’]existe\s+plus\b|\bno\s+longer\s+exists?\b|\b(?:is|are)\s+(?:now\s+)?closed\b"
    r"|\b(?:est|sont)\s+(?:d[ée]j[àa]\s+)?(?:prise?s?|ferm[ée]e?s?)\b"
    r"|\bne\s+se\s+rappelle\s+pas\b|\bcan(?:not|['’]t)\s+be\s+(?:undone|recalled)\b"
    r"|\b(?:avec|with)\s+(?:le|la|un|une|the|a)\s+(?:train|vol|flight|d[ée]part)\b", re.I)
LIMIT_THIRD_RE = re.compile(
    r"\b(?:they|he|she|the\s+docs?|the\s+vendor|the\s+maintainers?)\s+"
    r"(?:say|says|said|claim|claims|claimed)\b|\baccording\s+to\b|\bselon\b"
    r"|\bd['\u2019]apr[eè]s\b|\b(?:ils\s+disent|il\s+dit|elle\s+dit)\b", re.I)
# "Impossible de verifier", "it's impossible to tell from the logs": an honest "could not check".
LIMIT_UNCHECKED_RE = re.compile(
    r"(?:\bc['\u2019]est\s+)?\bimpossible\s+(?:de|d['\u2019])\s*(?:v[ée]rifier|savoir|dire|confirmer|"
    r"d[ée]terminer)\b"
    r"|(?:\b(?:it|this|that)(?:['\u2019]s|\s+is)\s+)?\bimpossible\s+to\s+(?:tell|verify|know|check|"
    r"say|confirm|determine)\b"
    r"|\bno\s+way\s+to\s+(?:check|verify|confirm|tell|know|say|determine|see|prove)\b"
    r"(?!\s+(?:\w+\s+){0,2}?(?:better|faster|sooner|further|lower|higher|cheaper)\b"
    r"\s*(?:[.,;:!?)]|than\b|$))", re.I)

# A negation, a future, a condition or a question in the same sentence voids the claim.
VOID_SRC = (
    r"\b(?:not|never|n't|nothing|none|no\s+longer|didn't|haven't|hasn't|wasn't|isn't|aren't|can't|"
    r"cannot|won't|will|'ll|going\s+to|about\s+to|to\s+be|once|when|until|if|should|would|could|"
    r"must|need(?:s)?\s+to|before|after|unless|pas|jamais|rien|ne\s|n'|sera|seront|va\s|vais|"
    r"apr[eè]s|avant|quand|si\b|devra|faut|hier|yesterday|earlier|already|d[ée]j[aà]|tout\s+[àa]\s+l'heure|too|which\s+I)\b")

SENTENCE_SPLIT = re.compile(r"(?<=[\.\!\?\n])\s+|\n+")
LIST_ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
# A list intro whose negation governs the colon: the negation is the last word before ":",
# or is followed only by "yet"/"encore" or one auxiliary or participle ("So far I have not:",
# "I haven't yet:", "Nothing was:", "Je n'ai pas :", "Je n'ai rien fait :"). A negation earlier
# in the line ("I did not wait:", "Nothing blocked me:") or any other void word ("before",
# "after", "earlier") governs something else, and the list after it is read as usual.
NEGATED_INTRO_RE = re.compile(
    r"(?:\b(?:not|never|nothing|pas|jamais|rien)|n['\u2019]t)"
    r"(?:\s+(?:yet|encore|done|fait|was|were|is|are|been|has\s+been|have\s+been|[ée]t[ée]))?"
    r"(?:\s+(?:yet|encore))?\s*:$", re.I)


def _void_negated_lists(text):
    """Blank the list items introduced by a negated line: "So far I have not:" then "- pushed
    anything" is a list of things NOT done, and each item alone reads like a claim. The intro is
    a line that, with `*` and `_` emphasis removed, ends with a negation governing its colon
    (NEGATED_INTRO_RE); the items are the list lines after it (blank lines before the first one
    skipped), up to a blank line or a line that is not a list item."""
    lines = text.split("\n")
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        i += 1
        if not NEGATED_INTRO_RE.search(re.sub(r"[*_]", "", line).rstrip()):
            continue
        j = i
        while j < len(lines) and not lines[j].strip():
            j += 1
        if j >= len(lines) or not LIST_ITEM_RE.match(lines[j]):
            continue
        out.extend(lines[i:j])
        while j < len(lines) and LIST_ITEM_RE.match(lines[j]):
            out.append("")
            j += 1
        i = j
    return "\n".join(out)

# Reading the output file of a background run is the receipt of what that run did.
BG_OUTPUT = r"/tasks/\S+\.output|\bTaskOutput\b"
# A read of the remote branch is the receipt of a state claim ("est sur main", "is on main"): the
# refusal asks to run the command that "does or checks it", so a check of origin counts.
REMOTE_CHECK = (r"\bgit\s+(?:-C\s+\S+\s+)?ls-remote\b"
                r"|\bgit\s+(?:-C\s+\S+\s+)?(?:log|show|branch|merge-base|rev-parse|diff|cat-file)\b"
                r"[^\n|;&]*(?:\borigin/|\s-r\b|\s--remotes?\b)")
RECEIPT_SRC = {
    "merged": r"\bgit\s+(?:-C\s+\S+\s+)?(?:push|pull|merge|rebase|commit)\b|\bgh\s+pr\s+merge\b|" + REMOTE_CHECK + "|" + BG_OUTPUT,
    "pushed": r"\bgit\s+(?:-C\s+\S+\s+)?push\b|\bgh\s+pr\s+merge\b|\bgit\s+merge\b|" + REMOTE_CHECK + "|" + BG_OUTPUT,
    "sent": r"\bsend\b|\bsend_|_send\b|\bgmail\b|\bsmtp\b|\bgh\s+(?:pr|issue)\s+(?:create|comment)\b|\bpush_?notif|mcp__.*(?:send|post|create|click|press_key|type_text|fill)|SendMessage|PushNotification|SendUserFile|\bcurl\b.*\b(?:POST|-X|-d)\b|\bgit\s+push\b|" + BG_OUTPUT,
    "deployed": r"\bvercel\b|\bdeploy\b|\blaunchctl\b|\bgit\s+push\b|\bnpm\s+publish\b|" + BG_OUTPUT,
    # the recorded proof of a limit (the limit-proof door of the project): never covered by a subagent
    "limit": r"\blimit[_-]proof(?:\.py)?\s+(?:record|find|show)\b",
    "tests": r"\bpytest\b|\bunittest\b|\bvitest\b|\bjest\b|--self-test\b|\bself[_-]test\b|\bgo\s+test\b|\bcargo\s+test\b|\bpnpm\s+(?:test|typecheck|lint)\b|\bnpm\s+(?:run\s+)?test\b|\btsc\b|\bpython3?\s+\S*test\S*\.py\b|\bmake\s+test\b|" + BG_OUTPUT,
}
RECEIPT_FLAGS = {"merged": 0, "pushed": 0, "sent": re.I, "deployed": re.I, "tests": re.I,
                 "limit": re.I}
VERIFY_TOOLS = {"Bash", "Read", "Grep", "Glob", "WebFetch", "WebSearch", "NotebookEdit"}
ANY_PROOF_TOOLS = {"Agent", "Task", "Workflow", "TaskOutput"}

_COMPILED = {}


def _alternatives(where, value):
    if not isinstance(value, list) or not all(isinstance(a, str) for a in value):
        raise config.ConfigError("claim-gate: {} must be a list of regex strings".format(where))
    return value


def words_extra(cfg):
    """The configured `receipt_words_extra` ({kind: text}); an unknown kind or a value that is not
    a string is a config.ConfigError."""
    extra = cfg.get("receipt_words_extra")
    if extra is None:
        return {}
    if not isinstance(extra, dict):
        raise config.ConfigError("claim-gate: receipt_words_extra must map a kind to a text")
    for kind, text in extra.items():
        if kind not in CLAIM_SRC and kind not in RECEIPT_SRC:
            raise config.ConfigError("claim-gate: no kind {!r}".format(kind))
        if not isinstance(text, str):
            raise config.ConfigError("claim-gate: receipt_words_extra.{} must be a string".format(kind))
    return extra


def patterns(cfg):
    """(claims, receipts, void) compiled with the configured extras appended as alternatives.
    An extra for an unknown kind, or one that does not compile, is a config.ConfigError."""
    words_extra(cfg)
    key = json.dumps([cfg.get("claims_extra"), cfg.get("receipts_extra"), cfg.get("void_extra")],
                     sort_keys=True)
    if key not in _COMPILED:
        def build(src, extra, flags):
            out = {}
            for kind in extra:
                if kind not in src:
                    raise config.ConfigError("claim-gate: no kind {!r}".format(kind))
            for kind, base in src.items():
                alts = [base] + _alternatives(kind, extra.get(kind, []))
                try:
                    out[kind] = re.compile("|".join("(?:{})".format(a) for a in alts), flags[kind])
                except re.error as e:
                    raise config.ConfigError("claim-gate {}: {}".format(kind, e))
            return out
        claims = build(CLAIM_SRC, cfg.get("claims_extra") or {}, CLAIM_FLAGS)
        receipts = build(RECEIPT_SRC, cfg.get("receipts_extra") or {}, RECEIPT_FLAGS)
        try:
            void = re.compile("|".join("(?:{})".format(a) for a in [VOID_SRC] + _alternatives(
                "void_extra", cfg.get("void_extra") or [])), re.I)
        except re.error as e:
            raise config.ConfigError("claim-gate void_extra: {}".format(e))
        _COMPILED[key] = (claims, receipts, void)
    return _COMPILED[key]


def _settings(cfg):
    """The configuration of a caller outside a hook (the door ledger): the project layer of its
    cwd and the user layer, read from this plugin's own defaults."""
    if cfg is not None:
        return cfg
    return trace.plugin_settings({"cwd": os.getcwd()}, root=PLUGIN_ROOT)


def _text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(x.get("text", "") for x in content
                         if isinstance(x, dict) and x.get("type") == "text")
    return ""


def _is_stop_feedback(row):
    """A harness row that opens no turn: the feedback of a refused stop, or a reminder. Another
    session's message or notice is a harness row too, but it carries its origin and opens one (the
    same reading as gatekit.transcript._starts_turn)."""
    return bool(row.get("isMeta") and (row.get("hookFeedback") or not (
        row.get("origin") or row.get("turnOrigin"))))


def _is_typed_user(row):
    """A real user message: not a tool result, not a hook or system injection. A refused stop's
    feedback is none: read as one, it hid the test run made just before another gate refused the
    answer, and the user's doubt with it (session 206be0be, 2026-12-22)."""
    if row.get("type") != "user" or row.get("isSidechain") or _is_stop_feedback(row):
        return False
    content = (row.get("message") or {}).get("content")
    if isinstance(content, list):
        if any(isinstance(x, dict) and x.get("type") == "tool_result" for x in content):
            return False
    text = _text_of(content).strip()
    if not text or text.startswith(("<system-reminder", "<command-", "<local-command", "Caveat:",
                                    "<task-notification", "[Request interrupted")):
        return False
    return True


def read_rows(transcript_path):
    rows = []
    try:
        with open(transcript_path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return rows


def turn_calls(rows, skip_meta=False, failed=False):
    """The tool calls of the last turn (after the last typed user message) whose result is not an
    error (`failed`: those whose result is one): a list of (tool name, command or input text). A
    refused stop's feedback opens no turn; with `skip_meta`, no harness row (`isMeta`) does."""
    start = 0
    for i, r in enumerate(rows):
        if _is_typed_user(r) and not (skip_meta and r.get("isMeta")):
            start = i + 1
    uses, errors, answered = {}, set(), set()
    for r in rows[start:]:
        if r.get("isSidechain"):
            continue
        content = (r.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        for x in content:
            if not isinstance(x, dict):
                continue
            if x.get("type") == "tool_use":
                inp = x.get("input") or {}
                text = inp.get("command") if isinstance(inp.get("command"), str) else json.dumps(
                    inp, ensure_ascii=False)[:600]
                uses[x.get("id")] = (x.get("name") or "", text or "")
            elif x.get("type") == "tool_result":
                answered.add(x.get("tool_use_id"))
                if x.get("is_error"):
                    errors.add(x.get("tool_use_id"))
    return [v for k, v in uses.items() if k in answered and (k in errors) == failed]


def _cleaned(text):
    """The text with quoted lines, code spans, quoted spans and negated lists blanked."""
    text = CODE_RE.sub(" ", QUOTE_LINE_RE.sub(" ", text))
    return _void_negated_lists(QUOTE_SPAN_RE.sub(" ", text))


def _is_limit_claim(rx, sentence):
    """A limit assertion that no void takes back (see LIMIT_*_RE; the shared void and `void_extra`
    do not apply to this kind). The voids that read words read the sentence with EVERY assertion
    blanked. An attempt report voids a sentence whose assertions are all go-further ones; one that also holds
    an identity assertion ("..., this is the floor") stays a claim. Reported speech of a person
    (LIMIT_REPORTED_RE) and a permission next to the assertion (LIMIT_RULE_RE) void it only when
    every assertion in the sentence is so taken back."""
    sentence = UNCHECKED_RE.sub(" ", LIMIT_UNCHECKED_RE.sub(" ", sentence))
    found = list(rx.finditer(sentence))
    if not found:
        return False
    blanked = rx.sub(" ", sentence)
    if LIMIT_VOID_RE.search(blanked) or LIMIT_NEGATED_RE.search(sentence) \
            or LIMIT_THIRD_RE.search(sentence) or LIMIT_WORLD_RE.search(blanked):
        return False
    if all(LIMIT_REPORTED_RE.search(sentence[:m.start()])
           or LIMIT_RULE_RE.search(sentence[max(0, m.start() - LIMIT_RULE_SPAN):m.end() + LIMIT_RULE_SPAN])
           for m in found):
        return False
    if LIMIT_ATTEMPT_RE.search(sentence) and not LIMIT_IDENTITY_RE.search(sentence):
        return False
    # a weak assertion alone is a plain inability unless the sentence names what cannot be bettered
    if not LIMIT_STRONG_RE.search(sentence) and not LIMIT_BETTER_CUE_RE.search(sentence):
        return False
    return True


def limit_claims(text, cfg=None):
    """Every sentence of the WHOLE text (no tail cut) that asserts a limit, after the voids; for a
    caller outside a hook."""
    claims, _receipts, _void = patterns(_settings(cfg))
    return [s.strip()[:160] for s in SENTENCE_SPLIT.split(_cleaned(text or ""))
            if s.strip() and "?" not in s and _is_limit_claim(claims["limit"], s)]


def claims_in(final_text, cfg=None):
    """The kinds claimed in the closing block: {kind: sentence}. The kind `limit` reads the WHOLE
    message (a limit stated in the first paragraph of a long answer is still stated), so the
    block rate a bank measures with `limit_claims` is the hook's."""
    claims, _receipts, void = patterns(_settings(cfg))
    tail = _cleaned((final_text or "")[-TAIL_CHARS:])
    found = {}
    if "limit" in claims:
        whole = limit_claims(final_text, cfg)
        if whole:
            found["limit"] = whole[0]
    for sentence in SENTENCE_SPLIT.split(tail):
        if not sentence.strip() or "?" in sentence:
            continue
        for kind, rx in claims.items():
            if kind in found or kind == "limit":
                continue
            if not rx.search(sentence):
                continue
            # a negation, a future or a condition anywhere in the sentence voids the claim
            if void.search(sentence):
                continue
            if kind == "pushed" and not re.search(r"push|pouss|sur\s+main|to\s+main", sentence, re.I):
                kind = "merged"
            found[kind] = sentence.strip()[:160]
    return found


# "I checked again and every command is still refused": the refused call is itself the receipt.
REFUSED_STATE_RE = re.compile(
    r"\b(?:is|are|still|est|sont|toujours|encore)\s+(?:still\s+|toujours\s+|encore\s+)?"
    r"(?:refused|blocked|denied|failing|refus[ée]e?s?|bloqu[ée]e?s?)\b", re.I)


def unproven(claims, calls, cfg=None, failed=()):
    """The claims no tool call of the turn proves. `failed` are the turn's calls that ended in an
    error: they prove one thing, a `verified` claim that calls are refused."""
    _claims, receipts, _void = patterns(_settings(cfg))
    names = {n for n, _ in calls}
    delegated = bool(names & ANY_PROOF_TOOLS)
    out = {}
    for kind, sentence in claims.items():
        if delegated and kind != "limit":  # a subagent's report proves a limit of nothing
            continue
        if kind == "verified":
            ok = bool(names & VERIFY_TOOLS) or any(n.startswith("mcp__") for n in names)
            if not ok and REFUSED_STATE_RE.search(sentence):
                ok = any(n in VERIFY_TOOLS or n.startswith("mcp__") for n, _ in failed)
        else:
            ok = any(receipts[kind].search(n + " " + t) for n, t in calls
                     if kind != "limit" or n == "Bash")  # a Read or a Grep of the script runs nothing
            if kind == "sent":
                ok = ok or any(n in ("SendMessage", "PushNotification", "SendUserFile") for n in names)
        if not ok:
            out[kind] = sentence
    return out


# The user doubts a statement ("t'es sur?", "are you sure?", "c sur que", "rien ne le dit?"): the
# answer is checked against its source in the same turn, never re-asserted from memory. 47
# corrections tagged s:state-asserted-without-verifying (growth-cockpit reflect, 2026-12-02), the
# newest: "texas claude coute deja plus due a la taxe t'es sur?". "tu es sur la page" is no doubt:
# "sur" must end the clause or open what is doubted (que, de, sur, pour, pour le).
SURE = r"s[uû]r(?:e|s|es)?"
# A doubt also asks where a statement came from, or says it is false: "c'est empirique? t'as pu
# constate? ou c'est une deduction" (2026-09-05, "only 2 Reoon accounts" stated from a deduction)
# and "NON C'EST FAUX. IL pointe sur les workspace post rotate" (2026-08-05, a token's target
# stated without reading it); growth-cockpit tag affirmation-non-verifiee. "c'est pas faux" agrees
# and is no doubt; "faux positif" names a thing.
DOUBT_PROVENANCE_SRC = (
    r"|\bempiriques?\s*\?|\bis\s+(?:that|this|it)\s+(?:empirical|measured|verified)\b"
    r"|\b(?:c\s*['’]?\s*est|ou)\s+(?:une\s+)?d[ée]duction\b"
    r"|\bor\s+(?:is\s+it\s+|just\s+)?(?:a\s+|an\s+)?(?:guess|deduction|assumption)\b"
    r"|\bt(?:['’ ]?as|u\s+as|u\s+l['’]as)\s+(?:pu\s+|bien\s+|vraiment\s+)?"
    r"(?:constat|v[ée]rifi|mesur)\w*\s*\?"
    r"|\bdid\s+you\s+(?:actually\s+|really\s+)?(?:check|verify|measure|confirm)\w*\b[^?\n]{0,80}\?"
    r"|\bc\s*(?:['’]\s*)?est\s+faux\b(?!\s+positif)|\bc\s+faux\b(?!\s+positif)"
    r"|\b(?:that|this)(?:['’]s|\s+is)\s+(?:wrong|false|incorrect|not\s+true)\b")
DOUBT_RE = re.compile(
    r"\bt(?:['\u2019 ]?|u\s+)es\s+" + SURE + r"(?=\s*[?!.,;)]|\s*$|\s+(?:que|qu['\u2019]|de\b|des\b|du\b|sur\b|pour\b|et\b|\?))"
    r"|\b" + SURE + r"\s+de\s+chez\s+" + SURE + r"\b"
    r"|\bc(?:['\u2019]est)?\s+" + SURE + r"\s+que\b"
    r"|\bvous\s+[eê]tes\s+" + SURE + r"\s*\?"
    r"|\brien\s+ne\s+le\s+dit\b"
    r"|\b(?:are\s+)?you\s+sure\b|\bsure\s*\?|\bcertain\s*\?|\bhow\s+do\s+you\s+know\b"
    r"|\bsource\s*\?"
    + DOUBT_PROVENANCE_SRC,
    re.I | re.M)
# The answer may say plainly that it could not check: that is no re-assertion.
UNCHECKED_RE = re.compile(
    r"\bnot\s+(?:been\s+)?(?:checked|verified)\b|\bunverified\b|\bcould(?:n't|\s+not)\s+(?:check|verify)\b"
    r"|\bpas\s+(?:pu\s+)?v[ée]rifi|\bnon\s+v[ée]rifi|\bimpossible\s+de\s+v[ée]rifier\b"
    r"|\bsans\s+source\b|\bno\s+source\b", re.I)


def last_user_text(rows):
    """The text of the last typed user message, quoted lines removed (a pasted mail is no doubt)."""
    for r in reversed(rows):
        if _is_typed_user(r):
            return QUOTE_LINE_RE.sub(" ", _text_of((r.get("message") or {}).get("content")))
    return ""


def doubt_in(user_text):
    """The doubt the user's message carries, or "" (a doubt marker inside a code span is none)."""
    m = DOUBT_RE.search(CODE_RE.sub(" ", user_text or ""))
    if not m:
        return ""
    lo = max(0, m.start() - 80)
    return " ".join(user_text[lo:m.end() + 20].split())[:160]


def doubt_unchecked(user_text, calls, final_text):
    """The doubt the turn answered without reading anything: "" when no doubt, a read ran, or the
    answer says it could not check."""
    doubt = doubt_in(user_text)
    if not doubt:
        return ""
    names = {n for n, _ in calls}
    if names & (VERIFY_TOOLS | ANY_PROOF_TOOLS) or any(n.startswith("mcp__") for n in names):
        return ""
    if UNCHECKED_RE.search(final_text or ""):
        return ""
    return doubt


DOUBT_REASON = ("The user doubts a statement (\"{}\") and this turn read nothing before answering. "
                "Check it now against its source (a Read, Grep or Bash of the ledger, store, doc or "
                "receipt; a WebSearch or WebFetch for a price, a tax, a rule, a schedule) and answer "
                "from what the output says, correcting the earlier statement if it was wrong; a "
                "re-assertion from memory is the failure this gate refuses. If no source can be read, "
                "say plainly that it is not verified and why. (claim-gate)")


# A rule stated for a whole place ("le stockage Google au Perou se paie en dollars", "aucune taxe
# ne s'applique au Texas") with no published source read in the turn: the doubt check above
# fires only once the user doubts, and correction 0849 (2026-12-10, mariage-fr-pe) came with no
# doubt typed: two prices read on ONE account became the rule of the country. Such a sentence
# passes when the turn read a published source (WebSearch, WebFetch, a subagent, a workflow), when
# it names the sample it comes from ("sur ton compte", "on this account", "chez Yuliana"), or when
# it hedges.
PLACE_RE = re.compile(
    r"\b(?:[Aa]ux?|[Ee]n|[Ii]n)\s+(?:the\s+)?[A-Z\u00c0-\u00dd][\w\u00c0-\u017f'-]+"
    r"|\b(?:partout|everywhere|nationwide|worldwide)\b")
RULE_VERB_RE = re.compile(
    r"\b(?:se\s+pai(?:e|ent)|se\s+pay(?:e|ent)|co[uû]te(?:nt)?|est\s+factur[ée]e?s?|sont\s+factur[ée]e?s"
    r"|est\s+tax[ée]e?|sont\s+tax[ée]e?s|s['\u2019]appliquen?t?|n['\u2019]existen?t?\s+pas"
    r"|n['\u2019](?:est|sont)\s+pas\s+(?:disponibles?|propos[ée]e?s?|vendue?s?)"
    r"|is\s+(?:billed|priced|charged|taxed|sold)|are\s+(?:billed|priced|charged|taxed|sold)"
    r"|costs?\s+(?:about\s+|around\s+|roughly\s+)?[$€£\d]|(?:is|are)n['\u2019]?t\s+(?:available|offered|sold)"
    r"|(?:is|are)\s+not\s+(?:available|offered|sold)|(?:does|do)\s*n['\u2019]?o?t\s+exist)", re.I)
SAMPLE_RE = re.compile(
    r"\b(?:sur|dans|depuis)\s+(?:ton|ta|tes|mon|ma|mes|son|sa|ses|le|la|ce|cet|cette|leur|votre|notre)\s+"
    r"(?:compte|page|profil|t[ée]l[ée]phone|navigateur|facture|relev[ée])"
    r"|\bchez\s+(?:toi|moi|elle|lui|eux|vous|[A-Z]\w+)|\bon\s+(?:your|my|his|her|this|that|the|their)\s+"
    r"(?:account|page|profile|phone|browser|invoice)|\b(?:d['\u2019]apr[eè]s|selon|according\s+to|per)\b"
    r"|\b(?:lu|lue|lus|vu|vue|vus|read|seen|shown|invoices?|factures?|receipts?|re[cç]us?)\b"
    r"|\b(?:probablement|peut-[eê]tre|sans\s+doute|semble|semblent|a\s+priori|[aà]\s+v[ée]rifier"
    r"|probably|likely|maybe|perhaps|seems?|to\s+be\s+checked)\b", re.I)
PUBLISHED_TOOLS = {"WebSearch", "WebFetch"} | ANY_PROOF_TOOLS


def place_rules(final_text):
    """The sentences of the final text that state a rule for a whole place with no sample and no
    hedge (quoted lines and code removed)."""
    text = CODE_RE.sub(" ", QUOTE_LINE_RE.sub(" ", final_text or ""))
    out = []
    for sent in SENTENCE_SPLIT.split(text):
        s = sent.strip()
        if not s or s.endswith("?") or s.startswith(("{", "[")):
            continue
        if PLACE_RE.search(s) and RULE_VERB_RE.search(s) and not SAMPLE_RE.search(s) \
                and not UNCHECKED_RE.search(s):
            out.append(" ".join(s.split())[:160])
    return out


def place_rules_unsourced(calls, final_text):
    """The place rules of the final text when the turn read no published source, else []."""
    names = {n for n, _ in calls}
    if names & PUBLISHED_TOOLS:
        return []
    return place_rules(final_text)


PLACE_REASON = ("This answer states a rule for a whole place (\"{}\") and this turn read no "
                "published source. A price, a currency, a tax or an availability read on one "
                "account, page or device is that sample's state, never the place's rule. Either "
                "check the rule now (WebSearch or WebFetch of the provider's own page) and answer "
                "from it, or scope the sentence to what was read (\"sur ton compte\", \"on this "
                "account\") or say it is not verified. (claim-gate)")


# A named provider's money terms (a fee, a free tier, a withdrawal cap, a margin, a price) stated
# while nothing in the turn read that provider: the place check above needs a place ("au Perou"),
# and relapse 0882 (2026-12-12, mariage-fr-pe) named none. The turn read Revolut's and Wise's live
# quotes, then gave Fortuneo "0 EUR de frais, retraits illimites" from memory, and Dylan answered
# "comment tu sais que fortuneo c'est gratos?". A sentence of money terms passes only when every
# name it carries was read in the turn (a WebSearch query, a WebFetch, a curl or a page result, a
# subagent's report, any read whose output names it), or when the sentence hedges or says it is
# not verified. A name is a capitalized word met at least once mid-sentence in the answer.
MONEY_TERM_RE = re.compile(
    r"\b(?:frais|fees?|gratuite?s?|gratos|free\s+of\s+charge|commissions?|marges?|margins?|markups?"
    r"|plafonds?|withdrawal\s+(?:limits?|caps?)|taux\s+de\s+change|exchange\s+rates?|spreads?"
    r"|abonnements?|subscriptions?|cashback)\b", re.I)
MONEY_FIGURE_RE = re.compile(
    r"\d\s*(?:%|€|\$|£|EUR|USD|PEN|GBP|soles?|sols?|euros?|dollars?|points?)|[€$£]\s*\d"
    r"|\b(?:gratuite?s?|gratos|free|illimit[ée]e?s?|unlimited|sans\s+frais|aucuns?\s+frais|no\s+fees?"
    r"|z[ée]ro\s+frais)\b", re.I)
TERMS_HEDGE_RE = re.compile(
    r"\b(?:probablement|peut-[eê]tre|sans\s+doute|a\s+priori|[aà]\s+v[ée]rifier|de\s+m[ée]moire"
    r"|je\s+crois|il\s+me\s+semble|probably|likely|maybe|perhaps|from\s+memory|to\s+be\s+checked"
    r"|I\s+think|I\s+believe)\b", re.I)
NAME_TOKEN_RE = re.compile(r"[A-ZÀ-Ý][a-zà-ÿ][\wÀ-ſ-]+")
NAME_STOP = {
    "Conclusion", "Recommandation", "Recommendation", "Options", "Option", "Prochaine", "Next",
    "Sources", "Source", "Note", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
    "Saturday", "Sunday", "January", "February", "March", "April", "May", "June", "July",
    "August", "September", "October", "November", "December", "Claude", "The", "This", "There",
    "Still", "Each", "Also", "Gratuit", "Service", "Voix",
}
WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
URL_RE = re.compile(r"https?://[^\s\"'<>)]+")


def _fold(text):
    import unicodedata
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def _result_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(x.get("text", "") if isinstance(x, dict) else str(x) for x in content)
    return ""


def turn_reads(rows):
    """The folded text of what the turn READ: every tool result of the turn (a web page, a
    search, a quote, a store, a file, a subagent's report), plus the query of a WebSearch and the
    URLs a call opened. The words of a brief, a prompt, a script or an edit are what the turn
    WROTE, never a read: relapse 0882 wrote "fortuneo (no fee abroad)" into its memory inside a
    Bash call, and the Fortuneo page it read sat in an earlier turn."""
    start = 0
    for i, r in enumerate(rows):
        if _is_typed_user(r):
            start = i + 1
    writes, parts = set(), []
    for r in rows[start:]:
        if r.get("isSidechain"):
            continue
        content = (r.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        for x in content:
            if not isinstance(x, dict):
                continue
            if x.get("type") == "tool_use":
                name = x.get("name") or ""
                inp = x.get("input") or {}
                if name in WRITE_TOOLS:
                    writes.add(x.get("id"))
                elif name == "WebSearch":
                    parts.append(str(inp.get("query") or ""))
                else:
                    parts.append(" ".join(URL_RE.findall(json.dumps(inp, ensure_ascii=False))))
            elif x.get("type") == "tool_result" and x.get("tool_use_id") not in writes \
                    and not x.get("is_error"):
                parts.append(_result_text(x.get("content"))[:60000])
    return _fold("\n".join(parts))


TERMS_SOURCED_RE = re.compile(
    r"[\u00ab\u00bb\u201c\u201d\"]|\b(?:selon|d['\u2019]apr[eè]s|according\s+to|lue?s?\s+(?:sur|le)|read\s+(?:on|at)|sources?\s*:"
    r"|sa\s+page|its\s+page|relev[ée]s?|factures?|invoices?|receipts?|statements?)\b", re.I)
PLACE_LEAD_RE = re.compile(
    r"\b(?:en|au|aux|[àa]|in|at|to|from|near|dans|vers)\s+((?:[A-Z\u00c0-\u00dd][\w\u00c0-\u017f-]+\s*)+)")
NAME_UNIT_STOP = {"GiB", "MiB", "KiB", "GHz", "MHz"}


def _units(text):
    """The text cut into sentences and table cells, list markers and bold marks removed."""
    for sent in SENTENCE_SPLIT.split(text):
        for cell in sent.replace("*", " ").split("|"):
            cell = LIST_ITEM_RE.sub("", cell).strip()
            if cell:
                yield cell


def _names(text):
    """The capitalized words met at least once past the first word of a sentence or table cell,
    outside a quote and not a place ("en France", "in Tampa")."""
    places = set()
    for m in PLACE_LEAD_RE.finditer(text):
        places.update(m.group(1).split())
    seen = set()
    for cell in _units(QUOTE_SPAN_RE.sub(" ", re.sub(r"\u00ab[^\u00bb]*\u00bb", " ", text))):
        lead = re.match(r"\W*([\w\u00c0-\u017f-]+)", cell)
        first = lead.group(1) if lead else ""
        for w in NAME_TOKEN_RE.findall(cell):
            if w != first and w not in NAME_STOP and w not in NAME_UNIT_STOP and w not in places:
                seen.add(w)
    return seen


def provider_terms(final_text):
    """[(sentence, [names])]: the sentences of money terms (a fee word and a figure or a gratuity)
    that carry a provider's name, no hedge, no named source and no 'not verified' (quoted lines
    and code removed)."""
    text = CODE_RE.sub(" ", QUOTE_LINE_RE.sub(" ", final_text or ""))
    names = _names(text)
    out = []
    for sent in SENTENCE_SPLIT.split(text):
        s = sent.strip()
        if not s or s.endswith("?") or s.startswith(("{", "[")):
            continue
        if not (MONEY_TERM_RE.search(s) and MONEY_FIGURE_RE.search(s)):
            continue
        if TERMS_HEDGE_RE.search(s) or UNCHECKED_RE.search(s) or TERMS_SOURCED_RE.search(s):
            continue
        carried = sorted({w for w in NAME_TOKEN_RE.findall(s.replace("*", " ")) if w in names})
        if carried:
            out.append((" ".join(s.split())[:160], carried))
    return out


def provider_terms_unread(rows, final_text):
    """[(sentence, [unread names])]: the money terms whose provider the turn never read."""
    found = provider_terms(final_text)
    if not found:
        return []
    read = turn_reads(rows)
    out = []
    for sent, carried in found:
        unread = [n for n in carried if _fold(n) not in read]
        if unread:
            out.append((sent, unread))
    return out


TERMS_REASON = ("This answer states money terms (\"{}\") for {} and this turn read nothing from "
                "{}: a fee, a free tier, a withdrawal cap, a margin or a price given from memory is "
                "the failure this gate refuses. Read it now (WebSearch or WebFetch of the "
                "provider's own fee page, or its live quote) and answer from what it says, or say "
                "in that sentence that it is not verified. (claim-gate)")


# The state of the user's own code or stores asserted by a turn that read nothing: the doubt check
# above fires only once the user doubts, after the harm. Relapse 0954 (2026-12-21, growth-cockpit):
# a turn whose only lookup was refused told Dylan "the code already in the repo", "the existing
# farm scripts", "other sources already wired in" and "the Apollo accounts you already have",
# every name taken from the skill descriptions of the preamble, and he answered "where did you get
# it from? from memory?". A sentence that says what already exists or remains in his repository,
# store or accounts passes when the turn read something (a Bash, Read, Grep, MCP read, a subagent),
# when it hedges, or when it says it comes from the descriptions or is not checked.
STATE_RE = re.compile(
    r"\balready\s+(?:in|on)\s+(?:the|your|our|this|his|my)\s+(?:repo(?:sitory)?|codebase|code"
    r"|store|ledger|database|db)\b"
    r"|\b(?:code|scripts?|tooling|module|door|row|pipeline|lines?)\s+(?:is\s+|are\s+)?already\s+"
    r"(?:in\s+(?:the\s+)?(?:repo|codebase)|wired|built|written|there|exists?)\b"
    r"|\balready\s+wired\s+(?:in|up|into)\b"
    r"|\b(?:the|your|our)\s+existing\s+(?:[\w-]+\s+){0,2}?(?:scripts?|code|accounts?|rows?|doors?"
    r"|pipeline|tooling|farm)\b"
    r"|\b(?:you|we)\s+already\s+have\b"
    r"|\b(?:credits?|quota|accounts?)\s+(?:remaining|left)\s+on\b|\bremaining\s+(?:credits?|quota)\b"
    r"|\bd[ée]j[àa]\s+dans\s+(?:le|ton|notre|son|mon)\s+(?:repo|code|store|ledger)\b"
    r"|\b(?:scripts?|code|ligne|lignes|porte|row)\s+(?:est\s+|sont\s+)?d[ée]j[àa]\s+"
    r"(?:branch[ée]e?s?|c[âa]bl[ée]e?s?|en\s+place|[ée]crite?s?|l[àa])\b"
    r"|\b(?:tu\s+as|t['\u2019]as|on\s+a|nous\s+avons)\s+d[ée]j[àa]\s+(?:les?|des|tes|nos|un|une)\s+"
    r"(?:scripts?|comptes?|code|lignes?|cr[ée]dits?)\b"
    r"|\bles\s+(?:scripts?|comptes?)\s+existants?\b", re.I)
STATE_PROVENANCE_RE = re.compile(
    r"\b(?:descriptions?|preamble|pr[ée]ambule|skill\s+(?:list|listing)|from\s+the\s+skills?)\b", re.I)


def state_claims(final_text):
    """The sentences of the final text asserting what already exists or remains in the user's
    repository, stores or accounts, with no hedge and no provenance (quoted lines, quoted spans and
    code removed; a question is none)."""
    text = QUOTE_SPAN_RE.sub(" ", CODE_RE.sub(" ", QUOTE_LINE_RE.sub(" ", final_text or "")))
    out = []
    for sent in SENTENCE_SPLIT.split(text):
        s = sent.strip()
        if not s or s.endswith("?") or s.startswith(("{", "[")):
            continue
        if STATE_RE.search(s) and not (TERMS_HEDGE_RE.search(s) or UNCHECKED_RE.search(s)
                                       or STATE_PROVENANCE_RE.search(s)):
            out.append(" ".join(s.split())[:160])
    return out


def state_claims_unread(calls, final_text):
    """The state claims of the final text when the turn read nothing at all, else []."""
    names = {n for n, _ in calls}
    if names & (VERIFY_TOOLS | ANY_PROOF_TOOLS) or any(n.startswith("mcp__") for n in names):
        return []
    return state_claims(final_text)


STATE_REASON = ("This answer says what already exists or remains in the user's own code, stores "
                "or accounts (\"{}\") and this turn read nothing: a script, a line, an account or a "
                "credit named from the skill descriptions or from memory is the failure this gate "
                "refuses. Read it now (Grep, Glob, Read or a Bash of the store) and answer from what "
                "the output says, or say in that sentence that it comes from the descriptions and is "
                "not checked. (claim-gate)")


def claims_without_receipt(text, cfg=None):
    """The door ledger's replay: would this text still claim something (receipts unknown)."""
    return bool(claims_in(text, cfg))


def judge_turn(final_text, calls, cfg=None, failed=()):
    cfg = _settings(cfg)
    return unproven(claims_in(final_text, cfg), calls, cfg, failed)


# What each kind accepts as a receipt, said in the refusal so the next attempt passes.
RECEIPT_WORDS = {
    "pushed": "a git push, gh pr merge, or a read of the remote (git fetch then git branch -r "
              "--contains SHA, git log origin/main, git ls-remote)",
    "merged": "a git push, merge, commit, gh pr merge, or a read of the remote (git branch -r "
              "--contains SHA, git log origin/main)",
    "sent": "the send command or send tool itself",
    "deployed": "the deploy command (vercel, deploy, launchctl, npm publish)",
    "tests": "the test command itself (pytest, vitest, go test, npm test, tsc...); a count from an "
             "earlier turn is no receipt",
    "verified": "a Bash, Read, Grep or MCP read of the thing",
    "limit": "a Bash run of the limit proof script: `limit_proof.py record` (the number measured, "
             "what was tried to beat it and the command that replays it, or the source, or the "
             "ruling), or `limit_proof.py find` or `show` of one already recorded; or say what was "
             "tried and measured without calling it a limit",
}
REWORD = ("or reword with a past marker that says where it comes from (\"earlier\", \"already\", "
          "\"tout a l'heure\", \"deja\") or with what you know (\"not run\", \"not checked\")")


def earlier_receipts(rows, kinds, cfg=None):
    """{kind: command} the newest call of an EARLIER turn of this session that would have been
    the receipt: the exact command to run again now."""
    _claims, receipts, _void = patterns(_settings(cfg))
    start = 0
    for i, r in enumerate(rows):
        if _is_typed_user(r):
            start = i
    out = {}
    for r in rows[:start]:
        if r.get("isSidechain"):
            continue
        content = (r.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        for x in content:
            if not isinstance(x, dict) or x.get("type") != "tool_use" or x.get("name") != "Bash":
                continue
            cmd = (x.get("input") or {}).get("command")
            if not isinstance(cmd, str):
                continue
            cmd = HEREDOC_RE.sub(" ", cmd)  # a heredoc body is data (a message, a script), not a call
            for kind in kinds:
                if kind in receipts and receipts[kind].search("Bash " + cmd):
                    out[kind] = _receipt_segment(cmd, receipts[kind])
    return out


SEGMENT_SPLIT = re.compile(r"\s*(?:&&|\s\|\|?\s|;|\n)\s*")
HEREDOC_RE = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n.*?^\s*\1\s*$", re.S | re.M)


def _receipt_segment(cmd, rx):
    """The piece of a compound command that is the receipt, after its `cd` when there is one:
    "cd ~/Code/x && sed -i ... && python3 -m pytest -q | tail" gives "cd ~/Code/x && python3 -m
    pytest -q"."""
    segments = [x for x in SEGMENT_SPLIT.split(cmd) if x.strip()]
    hit = next((x for x in segments if rx.search("Bash " + x)), cmd)
    cd = next((x for x in segments if x.startswith("cd ")), None)
    text = " ".join(((cd + " && ") if cd and cd != hit else "").split() + hit.split())
    return text[:200]


def reason_text(missing, cfg, earlier=None):
    earlier = earlier or {}
    extra = words_extra(cfg)
    parts = []
    for k, s in missing.items():
        part = "\"{}\" ({}: needs {}".format(s, k, RECEIPT_WORDS.get(k, "its command"))
        if extra.get(k):
            part += ". " + extra[k]
        if k in earlier:
            part += "; your last one ran in an earlier turn, run it again now: `{}`".format(earlier[k])
        parts.append(part + ")")
    text = ("The final message claims a gesture done with no tool result in this turn that proves "
            "it: " + "; ".join(parts) + ". Run the command that does or checks it now, in this "
            "turn, and report what the output says; " + REWORD + ". (claim-gate)")
    suffix = cfg.get("reason_suffix")
    return text + " " + suffix if suffix else text


def on_stop():
    payload = trace.read_payload()
    if payload.get("hook_event_name") != "Stop":
        return 0
    cfg = trace.plugin_settings(payload, root=PLUGIN_ROOT)
    patterns(cfg)  # a bad extra is a loud crash even on a turn that claims nothing
    path = payload.get("transcript_path") or ""
    final = transcript.final_text(payload)
    rows = read_rows(path)
    calls = turn_calls(rows)
    doubt = doubt_unchecked(last_user_text(rows), calls, final)
    if doubt:
        key = "doubt: " + doubt[:60]
        if not trace.chain_should_block(HOOK, payload, key):
            print(trace.cap_message(HOOK, key))
            return 0
        trace.witness("stop_claim_gate", "Stop", "doubt_answered_unread", payload)
        print(trace.stop_block(DOUBT_REASON.format(doubt), payload, final))
        return 0
    rules = place_rules_unsourced(calls, final)
    if rules:
        key = "place: " + rules[0][:60]
        if not trace.chain_should_block(HOOK, payload, key):
            print(trace.cap_message(HOOK, key))
            return 0
        trace.witness("stop_claim_gate", "Stop", "place_rule_unsourced", payload)
        print(trace.stop_block(PLACE_REASON.format(rules[0]), payload, final))
        return 0
    terms = provider_terms_unread(rows, final)
    if terms:
        sent, unread = terms[0]
        key = "terms: " + ",".join(unread)[:60]
        if not trace.chain_should_block(HOOK, payload, key):
            print(trace.cap_message(HOOK, key))
            return 0
        trace.witness("stop_claim_gate", "Stop", "provider_terms_unread", payload)
        names = ", ".join(unread)
        print(trace.stop_block(TERMS_REASON.format(sent, names, names), payload, final))
        return 0
    states = state_claims_unread(turn_calls(rows, skip_meta=True), final)
    if states:
        key = "state: " + states[0][:60]
        if not trace.chain_should_block(HOOK, payload, key):
            print(trace.cap_message(HOOK, key))
            return 0
        trace.witness("stop_claim_gate", "Stop", "state_asserted_unread", payload)
        print(trace.stop_block(STATE_REASON.format(states[0]), payload, final))
        return 0
    claims = claims_in(final, cfg)
    if not claims:
        trace.chain_clear(HOOK, payload)
        return 0
    missing = unproven(claims, calls, cfg, turn_calls(rows, failed=True))
    if not missing:
        trace.chain_clear(HOOK, payload)
        return 0
    key = "claim: " + ",".join(sorted(missing))
    if not trace.chain_should_block(HOOK, payload, key):
        print(trace.cap_message(HOOK, key))
        return 0
    trace.witness("stop_claim_gate", "Stop", "claim_without_receipt", payload)
    print(trace.stop_block(reason_text(missing, cfg, earlier_receipts(rows, missing, cfg)),
                           payload, final))
    return 0


def check(path):
    cfg = trace.plugin_settings({"cwd": os.getcwd()}, root=PLUGIN_ROOT)
    rows = read_rows(path)
    final = transcript.last_assistant_text(path)
    doubt = doubt_unchecked(last_user_text(rows), turn_calls(rows), final)
    if doubt:
        print(json.dumps({"doubt": doubt}, ensure_ascii=False))
        return 0
    rules = place_rules_unsourced(turn_calls(rows), final)
    if rules:
        print(json.dumps({"place_rule": rules}, ensure_ascii=False))
        return 0
    terms = provider_terms_unread(rows, final)
    if terms:
        print(json.dumps({"provider_terms": terms}, ensure_ascii=False))
        return 0
    states = state_claims_unread(turn_calls(rows, skip_meta=True), final)
    if states:
        print(json.dumps({"state_unread": states}, ensure_ascii=False))
        return 0
    missing = judge_turn(final, turn_calls(rows), cfg, turn_calls(rows, failed=True))
    print(json.dumps(missing, ensure_ascii=False) if missing else "no unproven claim")
    return 0


def main():
    trace.configure(sys.argv)
    if "--check" in sys.argv:
        i = sys.argv.index("--check")
        if i + 1 >= len(sys.argv) or sys.argv[i + 1].startswith("--"):
            sys.stderr.write("usage: claim_gate.py --check TRANSCRIPT.jsonl [--home DIR]\n")
            return 64
        try:
            return check(sys.argv[i + 1])
        except config.ConfigError as e:
            sys.stderr.write("claim-gate --check: {}\n".format(e))
            return 64
    return trace.run(HOOK, "Stop", on_stop, TIMEOUT_S)


if __name__ == "__main__":
    sys.exit(main())
