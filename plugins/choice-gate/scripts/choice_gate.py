#!/usr/bin/env python3
"""A choice the user stated in a session is applied, and stays applied after a compaction.

Why a hook and not a sentence in a CLAUDE.md (lesson s:session-feedback-dropped-not-applied,
eleven corrections from 2026-09-26 to 2026-11-20 in two projects): a long session builds a list
(a shopping list, a game polish pass, a day plan) over dozens of prompts and several compactions.
The user states a choice ("je pense prendre les assortiment de noix lidl", "Remove champomy",
"riesling + pinot noir"), the summary of the next compaction drops it, and a later version of the
list comes back with it undone. The user then repeats himself: "on a encore bcp de noix de cagout
alors quej ai dit un melange de tout?", "on prefera aldi pour les bouteilles que carrefour.
riselsing + pino noir i said". Nothing in the context carried his words any more.

Four hooks, one script:

- UserPromptSubmit (`--prompt`): every clause of a typed prompt that states a choice (a
  preference, an exclusion, a pick, a must, a repeat) is appended verbatim to a per-session
  ledger outside the context. A prompt that repeats an earlier choice ("i said", "j'ai dit", "on
  avait dit", "like i told you") gets the whole ledger back as context, and arms the Stop check
  below for this turn.
- SessionStart after a compaction or a resume (`--session`): the ledger is handed back verbatim,
  so the summary cannot be the only memory of what the user chose.
- Stop: the final message is refused when (a) a line keeps something the user excluded in this
  session ("Remove champomy", "pas de pack de coca cherry", "aldi pour les bouteilles que
  carrefour") with no removal word on that line, or (b) the user just repeated a choice and the
  answer names under half of the words of what he repeated, or (c) the user asked that the pick
  cover all his needs ("with all our feature") and the answer settles on a candidate it says
  lacks one, never saying a search for one that covers everything found none. After three blocks in a row the turn
  ends (gatekit chain cap). A SubagentStop is ignored.
- PreToolUse on a file edit (`--tool`): while a typed order that the work goes through a subagent
  stands ("SOUS AGENT, JE TAVAIS DIT SOUS AGENT QUAND IMPLEM DAILY", lesson
  explicit-instruction-not-followed), the main session's edit is denied (`deferred:
  subagent-ordered`); a subagent's own call carries `agent_id` and passes; his later words lift it.
"""
import difflib
import hashlib
import json
import os
import re
import sys
import unicodedata

PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PLUGIN_ROOT)
from gatekit import trace, transcript  # noqa: E402

HOOK = "stop_choice_gate.py"
TIMEOUT_S = 8
CLAUSE_MAX = 400
CONTEXT_MAX = 6000
INSIST_WORDS = 4
TERM_WORDS = 3
TYPED_MAX = 2500
ITEM_WORDS = 5
NOUN_BEFORE = {"de", "du", "le", "la", "les", "des", "un", "une", "the", "a", "taux"}
POSSESSIVE = {"ton", "ta", "tes", "mon", "ma", "mes", "son", "sa", "ses", "notre", "votre",
              "leur", "your", "my", "his", "her", "their", "our"}

NOT_A_PROMPT = ("<task-notification>", "<local-command", "<system-reminder>",
                "This session is being continued", "[Request interrupted",
                "Stop hook feedback:", "Base directory for this skill:", "<command-",
                "Another Claude session sent a message")

STOP = set("""
a au aux avec ce ces cet cette c ca dans de des du en et est il ils je j la le les l leur lui ma
mais me mes mon ne nous on ou par pas pour qu que qui sa se ses son sur ta te tes ton tu un une
vous y d s n m t elle elles eux tout tous toute toutes tres bien bon bcp aussi alors encore juste
fait faire peut etre plus moins comme quand si non oui ok ouais deja sinon peu genre truc trucs
the an and or of to in on for with is are be it this that these those you your my me we our
not no but so as at by from just also still then than very too before after again yes
said told dit avait ai great good nice were was had have
depuis debut start beginning since cmme demande demander asked
""".split())

CHOICE_SRC = (
    r"\b(?:prefer\w*|plutot|instead|rather|on prend|je prend\w*|prend\w*|on part sur|"
    r"on reste sur|reste sur|garde\w*|keep|use|utilise\w*|uniquement|only|toujours|tjr|"
    r"jamais|never|always|pas de|pas d'|sans|remove|drop|retire\w*|enleve\w*|supprime\w*|"
    r"vire\w*|kill|ajoute\w*|add|mets?|met|doi[st]|doivent|must|should|il faut|faut|"
    r"je veux|veut|want|j'aimerais|jaimerais|ideal\w*|mini\w*|max\w*|je pense|j'ai en tete|"
    r"on compte|compte pour|on se dit|non|wrong|pas bon|ca me va pas|remplace\w*|replace\w*)\b")
REPEAT_SRC = (
    r"(?:\b(?:i said|as i said|like i said|i told you|told you|i already said|"
    r"je\s+t\s*'?\s*(?:ai|avais)\s+(?:deja\s+)?(?:dit|demande\w*)|i asked(?: you)?|as i asked|"
    r"on\s+(?:l\s*'?\s*)?avait\s+(?:pas\s+|aussi\s+|deja\s+)?dit|on\s+a\s+dit|deja\s+dit)"
    r"|(?:\b|(?<=qu)|(?<=que))j\s*'?\s*ai\s+(?:deja\s+)?dit)\b")
REMOVE_SRC = (
    r"(?:\b(?:remove|drop|retire[rz]?|enleve[rz]?|supprime[rz]?|vire[rz]?)\s+"
    r"|(?:^|[,;:!]\s*|\bnon\s*,?\s*)(?:pas\s+de|pas\s+d'|sans|no|jamais\s+de)\s+)"
    r"(?P<t>[^.;:!?\n=]+)")
PREFER_SRC = (
    r"\b(?:prefer\w*|plutot)\b(?P<scope>[^.;!?\n]{0,80}?)\bque\s+"
    r"(?:le |la |les |l'|chez |du |des |de )?(?P<t>[^.;:!?,\n=]+)"
    r"|\b(?:plutot que|instead of|rather than)\s+(?:the |le |la |les |l'|du |des )?"
    r"(?P<t2>[^.;:!?,\n=]+)")
REMOVAL_CTX_SRC = (
    r"\b(?:retir\w*|enlev\w*|supprim\w*|sort\w*|remove\w*|dropp?\w*|plus de|plus aucun\w*|"
    r"la place|en moins|avant|before|etait|avai\w*|was|deleted|cut|vs|versus|compare\w*|que (?:la|le|les|l')|"
    r"sans|pas de|pas d'|aucun\w*|no|not|without|instead|au lieu|remplac\w*|replac\w*|"
    r"exclu\w*|plutot que|rather than|ni)\b")

# A search the user asked to cover ALL his needs ("pick the most trendy/hipster with all our
# feature", 2026-12-17), and the answer that settles on a candidate it says lacks one of them
# ("l'outil choisi ne maquille pas l'empreinte ... elle attend ton choix entre deux outils"),
# never saying a search for one that covers everything found none. Dylan's next words: "cherche
# un outil qui repond a tout. cmme je t'ai demander depuis le debut" (lesson
# s:session-feedback-dropped-not-applied, correction 0917).
ALL_REQ_SRC = (
    r"\b(?:with|avec)\s+(?:all|toutes?|tous)\s+(?:our|nos|les|mes|my|the)\s+"
    r"(?:features?|fonctionnalites?|besoins?|criteres?|needs?|requirements?)\b"
    r"|\b(?:all|toutes?)\s+(?:our|nos|mes|my)\s+"
    r"(?:features?|fonctionnalites?|besoins?|criteres?|needs?|requirements?)\b"
    r"|\b(?:repond\w*|reponde|couvr\w*|covers?|handles?|does)\s+(?:a\s+)?(?:tout|everything)\b"
    r"|\b(?:qui|that|which)\s+(?:fait|does)\s+(?:tout|everything)\b")
PICK_LINE_SRC = (
    r"^\W*(?:pick|choix|reco\w*|recommand\w*|recommended|options?\s*\d*|quick win|gain rapide|"
    r"long (?:term|terme)|conclusion|\d+\s*[.)])\b"
    r"|\b(?:recommended|recommande|je retiens|i pick|the pick is|my pick|mon choix|"
    r"ton choix entre|your pick between)\b")
GAP_SRC = (
    r"\b(?:sans|without|lacks?|lacking|missing|manque\w*|does\s*n[o']?t|doesn'?t|do not)\b"
    r"|\bne\s+(?:\w+\s+){1,2}pas\b|\bn'\w+\s+(?:\w+\s+)?pas\b")
FULFILS_SRC = (r"\b(?:remplit|rempli|meets|fulfils?|fulfills?|satisf\w*|couvre|covers|coche|"
               r"checks every|repond a (?:tout|ton|ta|tes))\b")
NONE_COVERS_SRC = (
    r"\b(?:aucun\w*|none|no\s+(?:\w+\s+)?(?:tool|candidate|option|outil))\b[^.\n]{0,80}"
    r"\b(?:couvr\w*|covers?|fait\s+tout|does\s+(?:it\s+)?all|repond\w*\s+a\s+tout|reuni\w*|"
    r"has\s+(?:them\s+)?all|meets?\s+all|all\s+(?:of\s+)?(?:our|the|your|these)|"
    r"tout\s+a\s+la\s+fois|tous\s+(?:nos|les|tes)|toutes\s+(?:nos|les|tes))")

# A claim, in the answer, of what the user wants, plans, said or asked (lesson
# s:assumed-dylan-plan-never-stated). A conditional ("si tu veux", "if you want") or a question
# claims nothing.
ATTRIB_SRC = (
    r"\b(?:tu\s+(?:veux|voulais|souhaites|comptes|prevois|envisages|preferes|"
    r"(?:as|avais)\s+(?:dit|demande|mentionne|prevu|choisi|decide|evoque|parle\s+de)|"
    r"penses\s+(?:changer|prendre|aller|faire|partir|garder|annuler|deplacer|inviter))|"
    r"vous\s+(?:voulez|comptez|prevoyez|souhaitez)|"
    r"(?:ton|votre)\s+(?:plan|idee|souhait|choix)\s+(?:de|d')|"
    r"you\s+(?:want|wanted|plan|planned|intend|mentioned|said|asked\s+(?:for|to)|prefer|"
    r"decided|chose|are\s+planning)|your\s+(?:plan|idea|request|wish)\s+to)\b")
NOT_A_CLAIM_SRC = (r"(?:\b(?:si|s'il|if|whether|est-ce que|quand|des que|comme|when|whenever|"
                   r"as|do|does|did)\s+(?:\w+\s+)?$)")
# The user disputing a premise the answer put on him: "jai pas penser changer de jorus", "je lui
# ai jamais demander", "t'as vu ca d'ou?", "i never said".
DISPUTE_VERB = (r"(?:dit|demande\w*|pense\w*|parle|prevu|voulu|propose|accepte|choisi|"
                r"decide|envisage|compte|invite)")
DISPUTE_SRC = (
    r"\b(?:j\s*'?\s*ai\s+(?:jamais|pas|rien)\s+" + DISPUTE_VERB +
    r"|je\s+(?:lui|leur|t|te|vous|l)\s*'?\s*(?:ai|avais)\s+(?:jamais|pas)\s+" + DISPUTE_VERB +
    r"|(?:t\s*'?\s*as|tu\s+as)\s+vu\s+(?:ca|ça)\s+(?:d\s*'?\s*ou|ou)"
    r"|d\s*'?\s*ou\s+tu\s+(?:sors|tiens|as\s+vu)|tu\s+sors\s+(?:ca|ça)\s+d\s*'?\s*ou"
    r"|qui\s+(?:t\s*'?\s*a|a)\s+dit|c\s*'?\s*est\s+qui\s+qui\s+a\s+dit"
    r"|i\s+(?:never|didn'?t|did\s+not)\s+(?:say|said|ask|asked|plan|planned|want|wanted|"
    r"mention|mentioned)|where\s+did\s+you\s+get\s+(?:that|this)|who\s+said)\b")
# A line taking the premise back.
RETRACT_SRC = (
    r"\b(?:pardon|desole\w*|excuse\w*|je\s+retire|j\s*'?\s*(?:ai|avais)\s+(?:suppose|cru|"
    r"imagine|invente|mal\s+compris|mal\s+lu)|mal\s+compris|mal\s+lu|mon\s+erreur|"
    r"erreur\s+de\s+ma\s+part|tu\s+n\s*'?\s*(?:as|avais)\s+(?:jamais|pas|rien)\s+\w+|"
    r"(?:rien|aucun\w*)\s+ne\s+(?:change|bouge)|ne\s+change\s+pas|aucun\s+changement|"
    r"je\s+n\s*'?\s*aurais\s+pas|my\s+mistake|my\s+bad|sorry|i\s+assumed|i\s+misread|"
    r"i\s+misunderstood|you\s+(?:never|didn'?t|did\s+not)\s+\w+|nothing\s+changes)\b")
# A typed order that the work goes through a subagent (lesson explicit-instruction-not-followed,
# growth-cockpit correction 2026-09-01: "SOUS AGENT, JE TAVAIS DIT SOUS AGENT QUAND IMPLEM
# DAILY"). The clause opens on the word, or a verb or a preposition hands the work to it.
SUBAGENT = r"(?:sous[- ]?agents?|sub[- ]?agents?)"
SUBAGENT_ORDER_SRC = (
    r"^\W*" + SUBAGENT + r"\b"
    r"|\b(?:utilise\w*|use|using|par|via|avec|with|through|en|dans|pop\w*|lance\w*|"
    r"dispatch\w*|delegu\w*|delegate\w*|spawn\w*|passe\w*\s+par|dit|said|told\s+you)\s+"
    r"(?:(?:un|une|des|le|les|a|an|de|du|ton|tes|to|use|nouveau|nouveaux|new|fresh)\s+){0,3}"
    + SUBAGENT + r"\b")
# The same clause takes it back when it negates it, or when a later clause hands the work back
# to the session ("c'est toi qui corrige", "relance pas les sous agent", "do it yourself").
SUBAGENT_NEG_SRC = (r"\b(?:pas|jamais|never|no|not|don'?t|stop|sans|without|arrete\w*|"
                    r"plus\s+de|aucun\w*)\b")
SUBAGENT_REVOKE_SRC = (
    r"\b(?:toi[- ]meme|c\s*'?\s*est\s+toi\s+qui|fais[- ]le\s+toi|fais\s+(?:le|la|les|ca)\s+"
    r"(?:toi|ici|directement)|do\s+it\s+yourself|yourself|toi\s+directement|"
    r"dans\s+cette\s+session|in\s+this\s+session)\b")
SUBAGENT_RE = re.compile(r"\b" + SUBAGENT + r"\b")
SUBAGENT_ORDER = re.compile(SUBAGENT_ORDER_SRC)
SUBAGENT_NEG = re.compile(SUBAGENT_NEG_SRC)
SUBAGENT_REVOKE = re.compile(SUBAGENT_REVOKE_SRC)
QUESTION_OPEN = re.compile(r"^\W*(?:pourquoi|pk|why|t\s*'?\s*as|tu\s+as|did|do|est-ce|is|are|"
                           r"was|were|qui|who|combien|how)\b")
EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")

QUESTION_STOP = set("""
quoi autre autres devait doit prendre peut faut combien comment pourquoi quel quelle quels
quelles vaut mieux crois pense what how where when which why should would could
""".split())

CHOICE = re.compile(CHOICE_SRC)
ALL_REQ = re.compile(ALL_REQ_SRC)
PICK_LINE = re.compile(PICK_LINE_SRC)
GAP = re.compile(GAP_SRC)
FULFILS = re.compile(FULFILS_SRC)
NONE_COVERS = re.compile(NONE_COVERS_SRC)
ATTRIB = re.compile(ATTRIB_SRC)
NOT_A_CLAIM = re.compile(NOT_A_CLAIM_SRC)
DISPUTE = re.compile(DISPUTE_SRC)
RETRACT = re.compile(RETRACT_SRC)
REPEAT = re.compile(REPEAT_SRC)
REMOVE = re.compile(REMOVE_SRC)
PREFER = re.compile(PREFER_SRC)
REMOVAL_CTX = re.compile(REMOVAL_CTX_SRC)
ARROW_NO = re.compile(r"^\s*(?:non|no|nope|pas|remove|retire|enleve)\b|\bnon\s*\.?\s*$")
LISTED = re.compile(r"^\s*(?:[-*|>]|\d)|\d")
WORD = re.compile(r"[a-z0-9][a-z0-9'-]*")
SPLIT_ITEMS = re.compile(r",|\bni\b|\bet\b|\band\b|\bou\b|\bor\b|\+")


def fold(text):
    """Lowercase, accents stripped, curly apostrophes made straight."""
    text = (text or "").replace("’", "'").replace("‘", "'").lower()
    return "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c))


def words(text):
    return [w.strip("'-") for w in WORD.findall(fold(text)) if w.strip("'-")]


def significant(text, cap=None):
    out = [w for w in words(text) if len(w) >= 3 and w not in STOP and not w.isdigit()]
    return out[:cap] if cap else out


def clauses(prompt):
    parts = re.split(r"(?<=[.!?])\s+|\n+", prompt or "")
    return [" ".join(p.split())[:CLAUSE_MAX] for p in parts if p.strip()]


def is_typed(prompt):
    """A prompt the user typed: not harness text, and not a machine brief or a paste (a headless
    worker's prompt runs to thousands of characters; his longest correction is 1,399)."""
    return bool((prompt or "").strip()) and len(prompt) <= TYPED_MAX \
        and not prompt.lstrip().startswith(NOT_A_PROMPT)


def is_choice(clause):
    f = fold(clause)
    return bool(CHOICE.search(f) or REPEAT.search(f))


def subagent_stance(clause):
    """'order' when a typed clause hands the work to a subagent, 'revoke' when it hands it back
    to the session or negates a subagent, None when it says neither (a question rules nothing)."""
    f = fold(clause).strip()
    if "?" in f or QUESTION_OPEN.search(f):
        return None
    if SUBAGENT_REVOKE.search(f):
        return "revoke"
    m = SUBAGENT_RE.search(f)
    if not m:
        return None
    if SUBAGENT_NEG.search(" ".join(f[:m.start()].split()[-4:])):
        return "revoke"
    return "order" if SUBAGENT_ORDER.search(f) else None


def standing_subagent_order(entries):
    """The latest typed clause ordering a subagent, unless a later clause took it back."""
    standing = None
    for e in entries:
        stance = subagent_stance(e.get("text") or "")
        if stance == "order":
            standing = e
        elif stance == "revoke":
            standing = None
    return standing


def choice_clauses(prompt):
    """The clauses of a typed prompt that state a choice, verbatim."""
    if not is_typed(prompt):
        return []
    return [c for c in clauses(prompt) if is_choice(c)]


def exclusions(clause):
    """[{"words": [...], "ctx": [...]}] the clause excludes: "remove X", "pas de X", "sans X",
    "X => non", "X plutot que Y" (Y), "prefer X pour Z que Y" (Y, only on a line naming Z). A
    segment that asks a question rules nothing."""
    out = []

    def add(raw, ctx, last_only=False):
        """The item named first (or last, for "X => non"), and the short items listed after it
        ("champomy, hedgehog"): an item of more than ITEM_WORDS words is a sentence, no item."""
        items = [i for i in SPLIT_ITEMS.split(raw) if significant(i)]
        picked = items[-1:] if last_only else items[:1] + [
            i for i in items[1:4] if len(words(i)) <= 2]
        for item in picked:
            if len(words(item)) <= ITEM_WORDS:
                out.append({"words": significant(item, TERM_WORDS), "ctx": ctx})

    if re.match(r"\s*(?:pk|pq|pourquoi|why)\b", fold(clause)):
        return []  # "PK RETIRE LES CARTE": a complaint about a removal, no order to remove
    segments = re.split(r"=>|->", fold(clause))
    for i, seg in enumerate(segments):
        question = seg.rstrip().endswith("?")
        if question:
            continue
        for m in REMOVE.finditer(seg):
            before = words(seg[:m.start()])[-1:]
            if before and before[0] in NOUN_BEFORE:
                continue  # "le taux de drop", "un drop": a noun, no order
            if seg[m.end():m.end() + 1] == "?" or \
                    (words(m.group("t"))[:1] and words(m.group("t"))[0] in POSSESSIVE):
                continue  # "(si il drop dofus?)", "sans ton choix": no item excluded
            add(m.group("t"), [])
        for m in PREFER.finditer(seg):
            if m.group("t"):
                add(m.group("t"), significant(m.group("scope"))[1:])  # first word: the pick
            elif m.group("t2"):
                add(m.group("t2"), [])
        if i and ARROW_NO.search(seg):
            add(segments[i - 1], [], last_only=True)
    return out


def insist_words(prompt):
    """The words of what a prompt repeats ("riselsing + pino noir i said" -> riselsing, pino,
    noir), with the clause, or ([], None) when it repeats nothing."""
    if not is_typed(prompt):
        return [], None
    cs = clauses(prompt)
    for i, c in enumerate(cs):
        f = fold(c)
        m = REPEAT.search(f)
        if not m:
            continue
        after = significant(re.split(r"=>|->|[,;(]", f[m.end():])[0])
        before = significant(re.split(r"=>|->|[,;)]", f[:m.start()])[-1])
        picked = after[:INSIST_WORDS] if after else before[-INSIST_WORDS:]
        if not picked and i:
            # "cherche un outil qui repond a tout. cmme je t'ai demander depuis le debut": the
            # marker stands alone, what he repeats is the clause before it. Its words are an
            # ask, not an item a list must name ("coche tout" answers "repond a tout"), so the
            # ledger goes back as context and no word check is armed.
            return [], cs[i - 1] + " " + c
        if picked:
            return picked, c
    return [], None


def dispute(prompt):
    """(disputed clause, question words) when a typed prompt says the answer put on the user a
    plan or a statement he never made ("jai pas penser changer de jorus"), else (None, []). The
    question words are those of what he actually asks (his last other clause, a question first):
    the next answer has to answer it."""
    if not is_typed(prompt):
        return None, []
    cs = clauses(prompt)
    hit = next((c for c in cs if DISPUTE.search(fold(c))), None)
    if not hit:
        return None, []
    rest = [c for c in cs if c is not hit and not DISPUTE.search(fold(c))]
    asked = [c for c in rest if c.rstrip().endswith("?")] or rest
    ws = [w for w in significant(asked[-1]) if w not in QUESTION_STOP][:INSIST_WORDS] \
        if asked else []
    return hit, ws


def claims(final_text):
    """[(sentence, claimed words)]: each sentence of the answer that says what the user wants,
    plans, said or asked, with the words of what it puts on him. A conditional or a question
    claims nothing."""
    out = []
    for sent in re.split(r"(?<=[.!?:])\s+|\n+", final_text or ""):
        f = fold(sent)
        if f.rstrip().endswith("?") or '"' in f or "«" in f:
            continue  # a question asks; a quote carries its own source
        for m in ATTRIB.finditer(f):
            if NOT_A_CLAIM.search(f[:m.start()][-30:]):
                continue
            ws = significant(re.split(r"[,;(]", f[m.end():])[0], ITEM_WORDS)
            if len(ws) >= 2:
                out.append((sent.strip(), ws))
    return out


def unstated_claim(final_text, entries):
    """(sentence, words the user never typed) of the first claim the session ledger does not
    carry (under half of its words in anything he typed), or None. With no typed prompt on
    record (a headless worker, a session older than the plugin) nothing is judged."""
    said = [w for e in entries for w in words(e.get("text") or "")]
    if not said:
        return None
    for sent, ws in claims(final_text):
        missing = [w for w in ws if not _typed(said, w)]
        if len(ws) - len(missing) < (len(ws) + 1) // 2:
            return sent, missing
    return None


def requirement_of_all(entries):
    """The clause where the user asked that the pick cover all his needs, or None."""
    for e in entries:
        if ALL_REQ.search(fold(e.get("text") or "")):
            return e.get("text")
    return None


def gap_picked(final_text):
    """The line of the answer that picks or offers a candidate while saying it lacks something,
    or None. A line saying the pick covers the need, and an answer saying the search found no
    candidate that covers everything, are no gap."""
    f = fold(final_text)
    if NONE_COVERS.search(f):
        return None
    for line in (final_text or "").splitlines():
        fl = fold(line)
        if PICK_LINE.search(fl) and GAP.search(fl) and not FULFILS.search(fl):
            return line.strip()
    return None


# -- storage ----------------------------------------------------------------------------------

def _key(session_id):
    return hashlib.sha256((session_id or "no-id").encode("utf-8")).hexdigest()[:16]


def ledger_path(session_id):
    return os.path.join(trace.data_dir(), "choices", _key(session_id) + ".jsonl")


def insist_path(session_id):
    return os.path.join(trace.data_dir(), "choices", _key(session_id) + ".insist.json")


def read_ledger(session_id):
    return trace.read_jsonl(ledger_path(session_id))


def append_ledger(session_id, texts):
    """Every clause of a typed prompt, flagged `choice` when it states one: the choices are
    handed back, every clause can take an exclusion back ("9 bouteilles de vin?" after "pas de
    bouteilles")."""
    if not texts:
        return
    trace.append_jsonl(ledger_path(session_id),
                       [{"at": trace.now_iso(), "text": t, "choice": is_choice(t)}
                        for t in texts])


def set_insist(session_id, ws, clause):
    path = insist_path(session_id)
    if not ws:
        try:
            os.remove(path)
        except OSError:
            pass
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"words": ws, "clause": clause}, fh, ensure_ascii=False)


def dispute_path(session_id):
    return os.path.join(trace.data_dir(), "choices", _key(session_id) + ".dispute.json")


def set_dispute(session_id, clause, ws):
    path = dispute_path(session_id)
    if not clause:
        try:
            os.remove(path)
        except OSError:
            pass
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"clause": clause, "words": ws}, fh, ensure_ascii=False)


def read_dispute(session_id):
    try:
        with open(dispute_path(session_id), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def read_insist(session_id):
    try:
        with open(insist_path(session_id), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


# -- judging ----------------------------------------------------------------------------------

def live_exclusions(entries):
    """The exclusions of the ledger still standing: one the user named again later outside an
    exclusion (he took it back) is dropped. Each carries the clause that ruled it."""
    live = []
    for e in entries:
        text = e.get("text") or ""
        own = exclusions(text) if e.get("choice", True) else []
        tokens = words(text)
        own_terms = [x["words"] for x in own]
        live = [x for x in live
                if x["words"] in own_terms or not all(_has(tokens, w) for w in x["words"])]
        for x in own:
            live.append(dict(x, clause=text))
    return live


def _has(tokens, w):
    """`w` among the tokens, or a plural or a singular of it ("bouteille", "bouteilles"); never
    a longer word that merely starts the same ("fami" is not "familiers", "archi" not "arche")."""
    return any(t == w or (t.startswith(w) and len(t) - len(w) <= 2) or
               (len(t) >= 4 and w.startswith(t) and len(w) - len(t) <= 1) for t in tokens)


def _near(tokens, w):
    if _has(tokens, w):
        return True
    return any(abs(len(t) - len(w)) <= 3 and
               difflib.SequenceMatcher(None, t, w).ratio() >= 0.75 for t in tokens)


def _typed(tokens, w):
    """`w` among what the user typed, a plural or a typo of it ("jorus" for "jours"); a short
    word is never matched on a near spelling ("jour" is not "pour")."""
    return _has(tokens, w) or (len(w) >= 5 and any(
        abs(len(t) - len(w)) <= 2 and difflib.SequenceMatcher(None, t, w).ratio() >= 0.8
        for t in tokens))


def kept_exclusion(final_text, live):
    """(exclusion, line) of the first line of the final message that keeps something the user
    excluded, or None. Only a line that lists (a bullet, a table row, a quantity or a price) can
    keep an item; a line with a removal word ("retire", "sans", "plus de", "instead") is a line
    saying it went."""
    for line in (final_text or "").splitlines():
        f = fold(line)
        if not f.strip() or REMOVAL_CTX.search(f) or not LISTED.search(f):
            continue
        tokens = words(f)
        for x in live:
            if all(_has(tokens, w) for w in x["words"]) and \
                    (not x["ctx"] or any(_has(tokens, c) for c in x["ctx"])):
                return x, line.strip()
    return None


def insist_unapplied(final_text, insist):
    """The repeated words the final message does not name, when it names under half of them."""
    if not insist or not insist.get("words"):
        return []
    tokens = words(final_text)
    missing = [w for w in insist["words"] if not _near(tokens, w)]
    need = (len(insist["words"]) + 1) // 2
    return missing if len(insist["words"]) - len(missing) < need else []


def ledger_context(entries):
    lines, size = [], 0
    for e in reversed([e for e in entries if e.get("choice", True)]):
        line = "- {} \"{}\"".format((e.get("at") or "")[:16], e.get("text") or "")
        if size + len(line) > CONTEXT_MAX:
            break
        lines.append(line)
        size += len(line)
    return ("choice-gate: the choices the user stated in this session, verbatim, oldest first. A "
            "later one on the same item overrides an earlier one; a summary may have dropped "
            "them, this ledger did not. Every list, plan or version you produce applies each "
            "one still standing:\n" + "\n".join(reversed(lines)))


# -- hooks ------------------------------------------------------------------------------------

def on_prompt():
    payload = trace.read_payload()
    trace.plugin_settings(payload, root=PLUGIN_ROOT)
    prompt = payload.get("prompt") or ""
    if not is_typed(prompt):
        return 0
    sid = trace.session_key(payload)
    append_ledger(sid, clauses(prompt))
    ws, clause = insist_words(prompt)
    set_insist(sid, ws, clause)
    disputed, asked = dispute(prompt)
    set_dispute(sid, disputed, asked)
    if disputed:
        context = ("choice-gate: the user says the last answer put on him a plan or a statement "
                   "he never made (\"{}\"). Take it back in one line, then answer only what he "
                   "asks now, from what he typed (the ledger below), never from a plan you "
                   "inferred.\n\n{}").format(disputed, ledger_context(read_ledger(sid)))
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                                 "additionalContext": context}},
                         ensure_ascii=False))
    elif clause:
        context = ("choice-gate: the user is repeating a choice he already stated (\"{}\"): an "
                   "earlier answer dropped it. Apply it in full now, and every other choice "
                   "below, and say in the answer what changed for it.\n\n{}").format(
                       clause, ledger_context(read_ledger(sid)))
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                                 "additionalContext": context}},
                         ensure_ascii=False))
    return 0


def on_session():
    payload = trace.read_payload()
    trace.plugin_settings(payload, root=PLUGIN_ROOT)
    if payload.get("source") not in ("compact", "resume"):
        return 0
    entries = read_ledger(trace.session_key(payload))
    if any(e.get("choice", True) for e in entries):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                 "additionalContext": ledger_context(entries)}},
                         ensure_ascii=False))
    return 0


def judge(final_text, entries, insist, disputed=None):
    """(reason class, reason) of a refusal, or None."""
    if disputed:
        if not RETRACT.search(fold(final_text)):
            return "disputed_premise_kept", (
                "The user just said the last answer put on him something he never said or "
                "planned (\"{}\"). Take that premise back in one plain line first, then answer "
                "what he asks, from his own words only. (choice-gate)").format(
                    disputed["clause"])
        tokens = words(final_text)
        ws = disputed.get("words") or []
        if ws and not any(_near(tokens, w) for w in ws):
            return "disputed_question_unanswered", (
                "The user disputed a premise and asked something else (about {}); the answer "
                "does not address it. Answer his actual question. (choice-gate)").format(
                    ", ".join(ws))
    claim = unstated_claim(final_text, entries)
    if claim:
        sent, missing = claim
        return "unstated_plan_claimed", (
            "The final message puts on the user a plan, a wish or a statement he never typed in "
            "this session: \"{}\" ({} appear in none of his messages). Answer the question he "
            "asked, from his own words; if you infer a plan, ask him instead of stating it, or "
            "quote where he said it. (choice-gate)").format(sent[:200], ", ".join(missing))
    need = requirement_of_all(entries)
    gap = need and gap_picked(final_text)
    if gap:
        return "requirement_gap_picked", (
            "The user asked for one that covers all his needs (\"{}\"), and the answer settles "
            "on, or asks him to choose between, candidates it says fall short: \"{}\". Search "
            "further for one that covers everything (or a combination that does) and test it, "
            "then answer; if the search finds none, say so plainly, naming the candidates "
            "checked and what each lacks. (choice-gate)").format(need[:200], gap[:200])
    hit = kept_exclusion(final_text, live_exclusions(entries))
    if hit:
        x, line = hit
        return "excluded_choice_kept", (
            "The final message keeps what the user excluded in this session: the line \"{}\" "
            "names \"{}\", and the user said \"{}\". Apply his choice in the list, plan or page "
            "itself (every copy of it), then answer again. If he took it back later, quote "
            "where. (choice-gate)").format(line[:200], " ".join(x["words"]), x["clause"])
    missing = insist_unapplied(final_text, insist)
    if missing:
        return "repeated_choice_unapplied", (
            "The user just repeated a choice he had already stated (\"{}\") and the answer does "
            "not name it ({} missing). Apply exactly what he said, everywhere it applies, and "
            "say what changed for it. (choice-gate)").format(insist["clause"],
                                                             ", ".join(missing))
    return None


def on_stop():
    payload = trace.read_payload()
    if payload.get("hook_event_name") != "Stop":
        return 0
    cfg = trace.plugin_settings(payload, root=PLUGIN_ROOT)
    sid = trace.session_key(payload)
    text = transcript.final_text(payload)
    verdict = judge(text, read_ledger(sid), read_insist(sid), read_dispute(sid))
    if not verdict:
        trace.chain_clear(HOOK, payload)
        return 0
    kind, reason = verdict
    if not trace.chain_should_block(HOOK, payload, kind):
        print(trace.cap_message(HOOK, kind))
        return 0
    trace.witness("stop_choice_gate", "Stop", kind, payload)
    suffix = cfg.get("reason_suffix")
    print(trace.stop_block(reason + (" " + suffix if suffix else ""), payload, text))
    return 0


def subagent_order_refusal(payload, entries):
    """The deny reason when the main session edits a file while the user's order that the work
    goes through a subagent still stands, else None. A call from inside a subagent carries
    `agent_id` and always passes."""
    if payload.get("agent_id") or payload.get("tool_name") not in EDIT_TOOLS:
        return None
    order = standing_subagent_order(entries)
    if not order:
        return None
    path = (payload.get("tool_input") or {}).get("file_path") or "a file"
    return ("deferred: subagent-ordered. The user ordered in this session that this work goes "
            "through a subagent (\"{}\", {}), and the main session is about to edit {} itself. "
            "Dispatch it with an Agent call (subagent_type, model, effort) carrying the brief, and "
            "keep this session on what he asked. Only his own later words lift the order (\"fais-le "
            "toi\", \"do it yourself\", \"pas de sous agent\"). (choice-gate)").format(
                order.get("text", "")[:200], (order.get("at") or "")[:16], path)


def on_tool():
    payload = trace.read_payload()
    trace.plugin_settings(payload, root=PLUGIN_ROOT)
    reason = subagent_order_refusal(payload, read_ledger(trace.session_key(payload)))
    if not reason:
        return 0
    trace.witness("pretool_choice_gate", "PreToolUse", "subagent_ordered", payload)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}},
                     ensure_ascii=False))
    return 0


def main():
    trace.configure(sys.argv)
    if "--tool" in sys.argv:
        return trace.run(HOOK, "PreToolUse", on_tool, TIMEOUT_S)
    if "--prompt" in sys.argv:
        return trace.run(HOOK, "UserPromptSubmit", on_prompt, TIMEOUT_S)
    if "--session" in sys.argv:
        return trace.run(HOOK, "SessionStart", on_session, TIMEOUT_S)
    return trace.run(HOOK, "Stop", on_stop, TIMEOUT_S)


if __name__ == "__main__":
    sys.exit(main())
