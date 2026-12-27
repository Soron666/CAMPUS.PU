"""Tokenisation, normalisation and light stemming for English and Bangla.

The corpus is bilingual: official notices are in English, Bangla notices and
student questions are in Bangla.  A retrieval layer that only understands
English will fail on half the corpus, so the tokenizer handles both scripts.

Design notes
------------
* Stemming is deliberately conservative.  Aggressive stemming on a small
  university corpus hurts more than it helps, because the corpus contains
  many domain terms ("registration", "semester", "credit") whose stems are
  not what a general-purpose stemmer assumes.
* Numbers are kept.  "241000001" and "CSE322" are exactly the tokens a
  student query will contain, so they must survive into the index.
* A word longer than 40 characters is almost always a base64 blob or a
  corrupted PDF extraction, and it is dropped rather than indexed.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Iterable, Iterator

# ----------------------------------------------------------------------
# Script detection
# ----------------------------------------------------------------------

BANGLA_BLOCK = re.compile(r"[\u0980-\u09FF]")
BANGLA_CHARS = re.compile(r"[\u0980-\u09FF]+")

# Latin/alphanumeric words and codes, and Bangla runs.
# A code like "CSE322" has to survive as one token: a student asks about
# it in exactly that form, and a course code split in half matches
# nothing.
#
# "+" is deliberately not a joiner.  "134+6" in a credit table means
# "134 and 6", and joining it would make the number unfindable by a
# keyword that says "134".
_TOKEN_RE = re.compile(
    r"[A-Za-z0-9]+(?:[./][A-Za-z0-9]+)*"
    r"|[\u0980-\u09FF]+"
)

# "3,500" and "3,500" must be the same token, or a fee written with a
# thousands separator will not match the same fee written without one.
_THOUSANDS_COMMA = re.compile(r"(?<=\d),(?=\d{3}\b)")

_MAX_WORD = 40

#: A dotted abbreviation of short parts is one word: "M.Sc", "B.Sc",
#: "Ph.D".  The document writes "M.Sc" and the student writes "msc", and
#: without this the two are different tokens -- so the question is
#: refused for a spelling that is not wrong at all.
#:
#: Only letters, and only short parts, and never a number: "3.5" is a
#: number and joining it would turn a mark into a different mark.
_DOTTED_ABBREVIATION = re.compile(r"^([A-Za-z]{1,3})\.([A-Za-z]{1,3})$")


def _join_dotted(raw: str) -> str:
    """Join a dotted abbreviation into the word the student would type."""

    if "." not in raw:
        return raw
    match = _DOTTED_ABBREVIATION.match(raw)
    if match is None:
        return raw
    return match.group(1) + match.group(2)

# ----------------------------------------------------------------------
# Stop words
# ----------------------------------------------------------------------

ENGLISH_STOPWORDS = frozenset(
    """
    a an the and or but if then than that this these those there here
    is are was were be been being am do does did doing done
    have has had having will would shall should can could may might must
    of in on at by for with about against between into through during
    before after above below to from up down out off over under again
    further once it its it's as such no nor not only own same so too very
    what which who whom whose when where why how all any both each few
    more most other some such
    i me my we our you your he him his she her they them their
    many much give tell please name say says said get gets got
    """.split()
)

BANGLISH_STOPWORDS = frozenset(
    """
    এই ও এবং কিন্তু যদি তাহলে যে যা যার যাদের সেই এটা এটি এর ওটা
    সেটা আমি আমার আমরা আমাদের তুমি তোমার তোমরা সে তার তারা তাদের
    হয় হয়েছে হবে করা করে করেন করেছে থেকে দিয়ে জন্য সঙ্গে সাথে
    এবং কি কী না নাই নয় ছিল ছিলেন নেই আছে আছে থাকে থাকেন হবে
    একটি একটা একটা একজন অনেক কিছু সব সকল প্রতি মধ্যে উপর নিচে
    কোন কোনটি কবে কেন কিভাবে কীভাবে কোথায় কীভাবে লাগে লাগেন লাগবে
    হয়েছিল হয়েছে হচ্ছে থাকবে করতে করেন চায় চান চাই চেয়ে দিয়েছে
    """.split()
)

STOPWORDS = ENGLISH_STOPWORDS | BANGLISH_STOPWORDS

#: Words that say how the question is *put* rather than what it is
#: about, and that a document therefore never answers.
#:
#: They are not stop words -- "fail", "need" and "possible" carry real
#: meaning, and the retriever wants them -- but a document rarely says
#: "happen" or "possible" or "please", and the gate must not refuse a
#: question because the passage does not happen to contain the word
#: "happen".  "What happens if I fail a course?" is a question about
#: failing a course, and "happen" is not a fact.
#:
#: The gate drops these before it counts the coverage; the retriever
#: keeps them.
QUESTION_VERBS = frozenset(
    """
    happen happens happened happening occur occurs occurred
    please plz pls kindly
    tell tells told telling say says said saying
    know knows known knowing mean means meant meaning
    happen would like likes want wants need needs
    possible possible available
    start starts started starting begin begins began beginning
    show shows showed showing list lists listed
    give gives gave giving tell me
    """.split()
)

#: The words every question about a university uses, whatever the
#: subject is.  what, when, how, much, many, who, where, why, which
#: and the like.  They narrow nothing: a passage about the library
#: hours covers what and when without saying anything about hours,
#: so counting them would refuse a question the passage answers.
#: The gate counts them as covered so that the coverage ratio
#: measures the words that actually narrow the question.
GENERIC_QUESTION_WORDS = frozenset(
    '''
    what when where which who whom whose why how
    is are was were be been being am do does did done
    will would shall should can could may might must
    much many more most less least few
    the a an and or but if then of in on at to for from
    it its this that these those there here
    '''.split()
)


#: Words that say **when** a thing is, rather than what it is.
#:
#: "Which exam is next?" is a question about exams and about the dates
#: they fall on -- and no document ever says "next".  The answer is
#: found by comparing the dates in the document with the date of the
#: day, so the word that says *when* is dropped before the coverage is
#: counted: the same rule as the question words, for the same reason.
#:
#: A drop of this kind is only safe because the date of the day is
#: given to the model as well.  Without it the question would be
#: answered with the wrong date, which is worse than a refusal.
ORDER_WORDS = frozenset(
    """
    next latest earliest upcoming soonest previous prior recent recently
    coming following nearest closest last first today tomorrow yesterday
    tonight now soon
    monday tuesday wednesday thursday friday saturday sunday
    """.split()
)

#: Words that say **when** a thing is, rather than what it is.
#:
#: "Which exam is next?" is a question about exams and about the dates
#: they fall on -- and no document ever says "next".  The answer is
#: found by comparing the dates in the document with the date of the
#: day, so the word that says *when* is dropped before the coverage is
#: counted: the same rule as the question words, for the same reason.
#:
#: A drop of this kind is only safe because the date of the day is
#: given to the model as well.  Without it the question would be
#: answered with the wrong date, which is worse than a refusal.
ORDER_WORDS = frozenset(
    """
    next latest earliest upcoming soonest previous prior recent recently
    coming following nearest closest last first today tomorrow yesterday
    tonight now soon
    monday tuesday wednesday thursday friday saturday sunday
    """.split()
)

#: English words that stand for another word in a document.
#:
#: A student asks for the "latest circular" and the university publishes
#: a "Notice".  Those are the same thing, and refusing the question
#: because the two words are not the same letters throws away a notice
#: the corpus holds -- and the notice was the answer.
#:
#: The list is short and it is made of words that a university really
#: uses in one place and a student really uses in the other.  It is not
#: a thesaurus: a pair that could mean different things is left out.
SYNONYMS_EN: dict[str, tuple[str, ...]] = {
    "circular": ("notice", "announcement", "bulletin"),
    "notice": ("circular", "announcement"),
    "announcement": ("notice", "circular"),
    "exam": ("examination",),
    "examination": ("exam",),
    "semester": ("term",),
    "term": ("semester",),
    "fee": ("fees", "tuition"),
    "fees": ("fee", "tuition"),
    "tuition": ("fee", "fees"),
    "grade": ("marks", "score", "result"),
    "marks": ("grade", "score"),
    "result": ("grade", "marks", "results"),
    "results": ("result", "grade", "marks"),
    "scholarship": ("waiver", "financial aid"),
    "waiver": ("scholarship",),
    "teacher": ("instructor", "faculty"),
    "faculty": ("teacher", "instructor"),
    "course": ("subject", "subjects"),
    "subject": ("course", "courses"),
    "due": ("dues", "outstanding", "payable"),
    "dues": ("due", "outstanding"),
    "schedule": ("timetable", "routine"),
    "timetable": ("schedule", "routine"),
    "credit": ("credits", "credit hour", "credit hours"),
    "credits": ("credit", "credit hour", "credit hours"),
    "programme": ("program", "programmes"),
    "program": ("programme", "programmes"),
    "programmes": ("program", "programme"),
    "lecture": ("class", "classes"),
    "class": ("lecture", "lectures"),
    "library": ("reading room",),
    "hospital": ("medical centre", "medical center"),
    "medical": ("medical centre", "medical center"),
}

# ----------------------------------------------------------------------
# Suffix tables
# ----------------------------------------------------------------------

# English stemming follows the shape of Porter's algorithm, step 1 only.
# Step 1 is where the plural and the verb endings live, and it is the
# part that decides whether "courses" and "course" land on the same
# index term.  Later Porter steps are deliberately not applied: they
# strip derivational endings ("ational", "ization") that turn a course
# name into a form no other document in a university corpus uses.
_VOWELS = frozenset("aeiou")

# Step 1a, in order.  The first match wins.
_STEP_1A = (
    ("sses", "ss"),
    ("ies", "i"),
    ("ss", "ss"),
    ("s", ""),
)

# Step 1b, in order.
_STEP_1B = (
    ("eed", "ee"),
    ("ed", ""),
    ("ing", ""),
)

# Step 4, in order -- derivational suffixes that are safe to remove.
_STEP_4 = (
    ("ational", "ate"),
    ("tional", "tion"),
    ("ization", "ize"),
    ("ation", "ate"),
    ("alism", "al"),
    ("iveness", "ive"),
    ("fulness", "ful"),
    ("ousness", "ous"),
    ("aliti", "al"),
    ("iviti", "ive"),
    ("biliti", "ble"),
    ("logi", "log"),
)

# Bangla suffixes, longest first.  These are the nominal endings that
# pluralise or case-mark a word: গুলো (plural), র (genitive), তে
# (locative), কে (accusative) and so on.
_BN_SUFFIXES = (
    "গুলো", "গুলি", "দের", "রা", "টি", "কে", "তে", "ের", "ে", "া", "ি",
    "ী", "ু", "ূ", "না", "তা", "টা", "য়", "ও", "র", "এর",
)

_MIN_STEM_EN = 3
_MIN_STEM_BN = 2

#: English words whose stems the suffix rules cannot bring together.
#:
#: The rule is that every form of one word gets one index term, so that
#: a question and a passage that use different forms of it meet.
#:
#: The ones here are the words a university's own pages and a student's
#: question use in different forms.  "Required Documents at Time of
#: Admission" is a heading the university wrote; "what are the admission
#: requirements?" is the question a student asks.  Without this table the
#: two words are different terms and the passage is never found.
_IRREGULAR_EN = {
    "required": "require",
    "requires": "require",
    "requiring": "require",
    "requirement": "require",
    "requirements": "require",
    "require": "require",
    "requireds": "require",
    "graded": "grade",
    "grades": "grade",
    "grading": "grade",
    "grading": "grade",
    "credits": "credit",
    "credited": "credit",
    "courses": "course",
    "taught": "teach",
    "teaches": "teach",
    "teaching": "teach",
    "children": "child",
    "people": "person",
    "men": "man",
    "women": "woman",
    "feet": "foot",
    "teeth": "tooth",
    "mice": "mouse",
    "geese": "goose",
    "data": "data",
    "criteria": "criterion",
    "analyses": "analysis",
    "policies": "policy",
    "indices": "index",
    "matrices": "matrix",
    "vertices": "vertex",
    "appendices": "appendix",
    # The light stemmer takes "taking" to "tak" and "taken" to "taken",
    # and neither meets "take".  A question about "taking" a course or
    # "what did you take" then failed the gate for want of a letter.
    "taking": "take",
    "takes": "take",
    "taken": "take",
    "taker": "take",
    "making": "make",
    "makes": "make",
    "made": "make",
    "writing": "write",
    "writes": "write",
    "wrote": "write",
    "written": "write",
    "speaking": "speak",
    "speaks": "speak",
    "spoke": "speak",
    "spoken": "speak",
    "giving": "give",
    "gives": "give",
    "gave": "give",
    "given": "give",
    "going": "go",
    "goes": "go",
    "went": "go",
    "gone": "go",
    "being": "be",
    "been": "be",
    "was": "be",
    "were": "be",
    "choosing": "choose",
    "chose": "choose",
    "chosen": "choose",
    "showing": "show",
    "showed": "show",
    "shown": "show",
    "leaving": "leave",
    "left": "leave",
    "leaving": "leave",
    "keeping": "keep",
    "kept": "keep",
    "paying": "pay",
    "pays": "pay",
    "paid": "pay",
    "paying": "pay",
    "putting": "put",
    "puts": "put",
    "setting": "set",
    "sets": "set",
    "meeting": "meet",
    "meets": "meet",
    "met": "meet",
    "sending": "send",
    "sends": "send",
    "sent": "send",
    "building": "build",
    "builds": "build",
    "built": "build",
    "understanding": "understand",
    "understands": "understand",
    "understood": "understand",
}


def _has_vowel(stem: str) -> bool:
    return any(ch in _VOWELS for ch in stem)


def _measure(stem: str) -> int:
    """Porter's m: the number of vowel-consonant sequences in a stem.

    This is what decides whether a trailing silent "e" carries meaning.
    "nine" has m = 1, so the "e" stays and the token is still "nine".
    "regist" has m = 2, so the "e" goes and "register" and "registering"
    become the same index term.
    """

    count = 0
    index = 0
    length = len(stem)

    while index < length and stem[index] not in _VOWELS:
        index += 1
    while index < length:
        while index < length and stem[index] in _VOWELS:
            index += 1
        if index >= length:
            break
        while index < length and stem[index] not in _VOWELS:
            index += 1
        count += 1
    return count


def _strip_english_suffix(word: str) -> str:
    if len(word) <= _MIN_STEM_EN:
        return word

    # The irregular forms first.  The suffix rules cannot bring these
    # together: "required" and "requirements" are the same idea, and
    # Porter's rules leave them as "requir" and "requirement" -- two
    # different index terms.
    #
    # That is not a cosmetic difference.  A student asks "what are the
    # admission requirements?" and the page that answers it is headed
    # "Required Documents at Time of Admission": the question's word
    # ("requirements") and the page's word ("required") have to meet for
    # the passage to be found and for the gate to open on it.  They did
    # not, and the question was refused with the answer sitting in the
    # corpus.
    irregular = _IRREGULAR_EN.get(word)
    if irregular is not None:
        return irregular

    # Step 1a -- plurals.
    for suffix, replacement in _STEP_1A:
        if word.endswith(suffix):
            stem = word[: -len(suffix)] + replacement
            if suffix == "s" and word.endswith(("us", "is")):
                # "campus", "analysis" keep their final s.
                return word
            if suffix == "ss":
                return word
            if len(stem) < _MIN_STEM_EN:
                return word
            word = stem
            break

    # Step 1b -- verb endings.

    # British "-mme" endings.  Porter's step 5a removes the final "e" of
    # "programme" and leaves "program" alone, so the two forms never
    # meet -- and the university corpus uses both.  Dropping the "me"
    # puts them together.  This runs after the plural has been removed,
    # so "programmes" and "programme" both arrive here.
    if word.endswith("mme") and len(word) > 4:
        word = word[:-2]

    for suffix, replacement in _STEP_1B:
        if word.endswith(suffix):
            stem = word[: -len(suffix)]
            if suffix == "eed":
                if len(stem) > _MIN_STEM_EN:
                    word = stem + replacement
                break
            if _has_vowel(stem) and len(stem) >= _MIN_STEM_EN:
                word = stem
            break

    # Step 4 -- a small, safe subset of the derivational suffixes.
    for suffix, replacement in _STEP_4:
        if word.endswith(suffix):
            stem = word[: -len(suffix)] + replacement
            if len(stem) >= _MIN_STEM_EN:
                word = stem
            break

    # Step 5a -- a final silent "e" carries no information in an index
    # term.  Porter's rule removes it only when the stem before it has a
    # measure greater than one, which is what keeps "nine" intact while
    # "register" and "registering" agree.
    if (
        len(word) > _MIN_STEM_EN
        and word.endswith("e")
        and not word.endswith(("ee", "ie"))
        and _measure(word[:-1]) > 1
    ):
        word = word[:-1]

    return word


def _strip_bangla_suffix(word: str) -> str:
    if len(word) <= _MIN_STEM_BN:
        return word
    for suffix in _BN_SUFFIXES:
        if word.endswith(suffix):
            stem = word[: -len(suffix)]
            if len(stem) >= _MIN_STEM_BN:
                return stem
    return word


def normalize(text: str) -> str:
    """NFKC-normalise, lowercase, and collapse whitespace."""

    if not text:
        return []
    text = unicodedata.normalize("NFKC", text)
    text = text.lower()
    # Bangla has a "danda" (।) used as full stop; treat it as whitespace so
    # it does not glue two words together.
    text = text.replace("।", " ").replace("০", "0")
    # "3,500" and "3500" are the same number and must be the same token.
    text = _THOUSANDS_COMMA.sub("", text)
    return re.sub(r"\s+", " ", text).strip()


def strip_accents(text: str) -> str:
    """Remove Latin diacritics so 'résumé' matches 'resume'.

    Only *Latin* diacritics are removed.  Bangla vowel signs are Unicode
    combining marks too, and stripping them destroys the script:
    'হয়েছে' becomes 'হয়েছ', which then matches no stop word and stems
    like a different word.  The Bangla half of the system was quietly
    degraded by this until the tokeniser was checked against it.
    """

    decomposed = unicodedata.normalize("NFD", text)
    out: list[str] = []
    for ch in decomposed:
        if unicodedata.category(ch) == "Mn" and out and _is_latin_base(out[-1]):
            continue
        out.append(ch)
    return "".join(out)


def _is_latin_base(ch: str) -> bool:
    """Is this character a Latin letter that could carry a diacritic?"""

    if "a" <= ch <= "z":
        return True
    code = ord(ch)
    return 0x00C0 <= code <= 0x024F


def stem(word: str) -> str:
    """Light, script-aware stemming."""

    if BANGLA_BLOCK.search(word):
        return _strip_bangla_suffix(word)
    return _strip_english_suffix(word)


def tokenize(text: str, *, stem_words: bool = True, drop_stopwords: bool = False) -> list[str]:
    """Split ``text`` into normalised tokens.

    Parameters
    ----------
    stem_words:
        Apply the light stemmer.  Off when you need the surface form.
    drop_stopwords:
        Remove English and Bangla stop words.
    """

    if not text:
        return []
    text = normalize(strip_accents(text))
    out: list[str] = []
    for raw in _TOKEN_RE.findall(text):
        if len(raw) > _MAX_WORD:
            continue
        if raw.isdigit() and len(raw) > 12:
            # Very long digit runs are noise, but student ids and codes are
            # short, so they are kept.
            continue
        # Stop words are matched on the surface form, before stemming.
        # Stemming first turns "does" into "doe", which no stop-word list
        # would recognise, and the word then survives into the index.
        if drop_stopwords and raw in STOPWORDS:
            continue
        raw = _join_dotted(raw)
        token = stem(raw) if stem_words else raw
        if not token:
            continue
        if drop_stopwords and token in STOPWORDS:
            continue
        out.append(token)
    return out


def content_tokens(text: str) -> list[str]:
    """Tokens that carry meaning: no stop words, no single characters."""

    return [t for t in tokenize(text, drop_stopwords=True) if len(t) > 1]


#: The abbreviated months that a date in the university's own documents
#: ends with: "4 January 27", "18 January 27".
#:
#: The full stop inside one of them is **not** the end of a sentence --
#: and it was, so the sentence was split after "Dec.", the claim lost
#: its citation, and the answer was told that a sentence carried none
#: while the citation beside it was reported as pointing at nothing.
#:
#: Only an abbreviation that a **number** follows is protected: "Dec. 26"
#: is a date, and "the exam is on 4 Dec." is a sentence that ends.
DATE_ABBREVIATION_RE = re.compile(
    r"\b(Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)\.(?=\s*\d)"
)


def sentences(text: str) -> list[str]:
    """Split into sentences, handling English and Bangla terminators."""

    if not text:
        return []
    protected = text.replace("।", "<BANGLA_DANDA>")
    # A date's abbreviated month keeps its full stop: the sentence was
    # split after "Dec." and the claim lost its citation.
    protected = DATE_ABBREVIATION_RE.sub(r"\1<ABBREVIATION_DOT>", protected)
    # Split after an English terminator, after a Bangla danda, or on a
    # blank line.  The danda needs its own alternative because it is not
    # followed by a space in the usual way.
    parts = re.split(
        r"(?<=[.!?])\s+|(?<=<BANGLA_DANDA>)\s+|\n{2,}",
        protected,
    )
    out: list[str] = []
    for part in parts:
        cleaned = (
            part.replace("<BANGLA_DANDA>", "।")
            .replace("<ABBREVIATION_DOT>", ".")
            .strip()
        )
        if cleaned:
            out.append(cleaned)
    return out


def is_bangla(text: str) -> bool:
    """True when the text contains a meaningful amount of Bangla script."""

    if not text:
        return False
    bangla = len(BANGLA_CHARS.findall(text))
    latin = len(re.findall(r"[A-Za-z]+", text))
    if bangla == 0:
        return False
    return bangla >= 2 or bangla * 2 >= latin


def snippet(text: str, limit: int = 220) -> str:
    """Trim ``text`` to ``limit`` characters on a word boundary."""

    text = re.sub(r"\s+", " ", text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    space = cut.rfind(" ")
    if space > limit * 0.6:
        cut = cut[:space]
    return cut.rstrip(" ,;:.।") + "..."


def ngrams(tokens: Iterable[str], n: int) -> Iterator[tuple[str, ...]]:
    """Yield contiguous n-grams from a token stream."""

    window: list[str] = []
    for token in tokens:
        window.append(token)
        if len(window) == n:
            yield tuple(window)
            window.pop(0)
