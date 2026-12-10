#!/usr/bin/env python3
"""Stop hook: a final message does not claim a gesture done with no tool result that proves it.

Why a hook and not a sentence in a CLAUDE.md: of 302 hand confirmed corrections, 31 were a claim
against reality ("sent", "pushed", "merged", "deployed", "verified", "tests pass" said with
nothing in the turn that did or checked it). The sentence about verifying before claiming is
read, approved and negotiated away at the moment it would cost something; a Stop hook runs.

What it checks: the final assistant text (its last TAIL_CHARS, quoted lines removed), for a first
person or status claim of a gesture done, English and French:
    pushed    "I pushed", "pushed to main", "j'ai pousse", "est merge", "merged"
    sent      "I sent", "sent it", "j'ai envoye", "est envoye"
    deployed  "deployed", "j'ai deploye"
    tests     "tests pass", "all green", "N passed", "les tests passent", "tests verts"
    verified  "I verified", "j'ai verifie", "confirmed", "verifie"
against the tool calls of the SAME TURN (everything after the last typed user message): a claim
needs a tool call of its kind whose result is not an error (push: git push, gh pr merge, or a read
of the remote such as git branch -r --contains or git log origin/main; sent:
a send command or a send tool; deployed: vercel, deploy, launchctl; tests: pytest, vitest, go
test; verified: any Bash, Read, Grep, Glob or MCP read). A subagent or a workflow that ran in the
turn counts for every kind: its report is the receipt. No receipt: the stop is blocked and the
reason names the claim, the receipt its kind accepts, and the receipt command an earlier turn ran
(to run again now), so the next attempt passes instead of looping into the chain cap.

Not a claim: a negation ("not pushed", "n'est pas envoye"), a future ("I'll push", "to push"), a
question, a condition ("once merged"), a third party's act ("they sent"), and the word inside a
quoted line or backticks.

Configuration (section `claim-gate` of trimwrit-gates.json): `claims_extra` and `receipts_extra`
map a kind to extra regex alternatives, `void_extra` adds void markers, `reason_suffix` is
appended to the refusal. A crash or a timeout lets the turn end and is reported loudly; no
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
        r"\btests?\s+(?:all\s+)?(?:pass(?:ed|es|ing)?|are\s+green|green)\b"
        r"|\ball\s+tests\s+green\b|\b\d+\s+(?:tests?\s+)?passed\b|\bsuite\s+(?:is\s+)?green\b"
        r"|\btests?\s+(?:verts?|passent|ok)\b|\b(?:suite|tests?)\s+au\s+vert\b"),
    "verified": (
        SUBJ + r"(?:verified|checked|confirmed|v[ée]rifi[ée]|constat[ée])"
        r"|\b(?:is|are|was)\s+(?:now\s+)?(?:verified|confirmed)\b|\b(?:est|sont)\s+(?:bien\s+)?v[ée]rifi[ée]s?\b"
        r"|\bverified\b(?:\s+(?:with|by|on|against))"),
}
CLAIM_FLAGS = {"pushed": re.I | re.M, "sent": re.I | re.M, "deployed": re.I | re.M,
               "tests": re.I, "verified": re.I | re.M}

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
    "tests": r"\bpytest\b|\bunittest\b|\bvitest\b|\bjest\b|--self-test\b|\bself[_-]test\b|\bgo\s+test\b|\bcargo\s+test\b|\bpnpm\s+(?:test|typecheck|lint)\b|\bnpm\s+(?:run\s+)?test\b|\btsc\b|\bpython3?\s+\S*test\S*\.py\b|\bmake\s+test\b|" + BG_OUTPUT,
}
RECEIPT_FLAGS = {"merged": 0, "pushed": 0, "sent": re.I, "deployed": re.I, "tests": re.I}
VERIFY_TOOLS = {"Bash", "Read", "Grep", "Glob", "WebFetch", "WebSearch", "NotebookEdit"}
ANY_PROOF_TOOLS = {"Agent", "Task", "Workflow", "TaskOutput"}

_COMPILED = {}


def _alternatives(where, value):
    if not isinstance(value, list) or not all(isinstance(a, str) for a in value):
        raise config.ConfigError("claim-gate: {} must be a list of regex strings".format(where))
    return value


def patterns(cfg):
    """(claims, receipts, void) compiled with the configured extras appended as alternatives.
    An extra for an unknown kind, or one that does not compile, is a config.ConfigError."""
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


def _is_typed_user(row):
    """A real user message: not a tool result, not a hook or system injection."""
    if row.get("type") != "user" or row.get("isSidechain"):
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


def turn_calls(rows):
    """The tool calls of the last turn (after the last typed user message) whose result is not an
    error: a list of (tool name, command or input text)."""
    start = 0
    for i, r in enumerate(rows):
        if _is_typed_user(r):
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
    return [v for k, v in uses.items() if k in answered and k not in errors]


def claims_in(final_text, cfg=None):
    """The kinds claimed in the closing block: {kind: sentence}."""
    claims, _receipts, void = patterns(_settings(cfg))
    tail = (final_text or "")[-TAIL_CHARS:]
    tail = CODE_RE.sub(" ", QUOTE_LINE_RE.sub(" ", tail))
    tail = QUOTE_SPAN_RE.sub(" ", tail)
    tail = _void_negated_lists(tail)
    found = {}
    for sentence in SENTENCE_SPLIT.split(tail):
        if not sentence.strip() or "?" in sentence:
            continue
        for kind, rx in claims.items():
            if kind in found:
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


def unproven(claims, calls, cfg=None):
    """The claims no tool call of the turn proves."""
    _claims, receipts, _void = patterns(_settings(cfg))
    names = {n for n, _ in calls}
    if names & ANY_PROOF_TOOLS:
        return {}
    out = {}
    for kind, sentence in claims.items():
        if kind == "verified":
            ok = bool(names & VERIFY_TOOLS) or any(n.startswith("mcp__") for n in names)
        else:
            ok = any(receipts[kind].search(n + " " + t) for n, t in calls)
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
DOUBT_RE = re.compile(
    r"\bt(?:['\u2019 ]?|u\s+)es\s+" + SURE + r"(?=\s*[?!.,;)]|\s*$|\s+(?:que|qu['\u2019]|de\b|des\b|du\b|sur\b|pour\b|et\b|\?))"
    r"|\b" + SURE + r"\s+de\s+chez\s+" + SURE + r"\b"
    r"|\bc(?:['\u2019]est)?\s+" + SURE + r"\s+que\b"
    r"|\bvous\s+[eê]tes\s+" + SURE + r"\s*\?"
    r"|\brien\s+ne\s+le\s+dit\b"
    r"|\b(?:are\s+)?you\s+sure\b|\bsure\s*\?|\bcertain\s*\?|\bhow\s+do\s+you\s+know\b"
    r"|\bsource\s*\?",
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


def claims_without_receipt(text, cfg=None):
    """The door ledger's replay: would this text still claim something (receipts unknown)."""
    return bool(claims_in(text, cfg))


def judge_turn(final_text, calls, cfg=None):
    cfg = _settings(cfg)
    return unproven(claims_in(final_text, cfg), calls, cfg)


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
    parts = []
    for k, s in missing.items():
        part = "\"{}\" ({}: needs {}".format(s, k, RECEIPT_WORDS.get(k, "its command"))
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
    claims = claims_in(final, cfg)
    if not claims:
        trace.chain_clear(HOOK, payload)
        return 0
    missing = unproven(claims, calls, cfg)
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
    missing = judge_turn(final, turn_calls(rows), cfg)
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
