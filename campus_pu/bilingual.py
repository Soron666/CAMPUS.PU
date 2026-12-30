"""A question asked in Bangla is a question asked in English.

Half the students who use CAMPUS.PU ask in Bangla.  The corpus is
mostly English, so a Bangla question has to be read in two languages at
once: the student writes "পরীক্ষার ফি কত টাকা?" and the document that
answers it says "Exam Fee".  Read only in Bangla, the question matches
the corpus's Bangla pages and nothing else; read only in English, the
student's own words are gone.

So the question is read twice.  The first reading is the question as
written, and it is what the student is answered about.  The second
reading is the same question in English, and it is what the corpus is
searched with.

**The glossary comes first.**  The terms a university student asks
about -- fee, exam, result, attendance, credit, admission,
scholarship -- are a closed set, and the corpus itself is full of them
in both languages.  A curated list of them turns "পরীক্ষার ফি কত টাকা?"
into "exam fee how much money" without a model call, without a network
round trip, and without the question leaving the machine.

**The model is the fallback.**  A question the glossary does not cover
-- one that turns on a phrase rather than a term -- is translated by
the model that will answer it anyway.  One extra call, and it only
happens for the questions the glossary cannot read.

**The answer is in the student's language.**  Whatever language the
question was written in, the answer is written back in it, because a
student who asked in Bangla should be answered in Bangla.

The glossary is keyed on the *surface* forms the corpus actually
contains -- "ফি", "ফর্ম", "ভর্তির", "পরীক্ষায়" -- and each entry
lists the English words that stand for it.  A Bangla word is matched
after the light Bangla stemmer has run, so "ভর্তির" and "ভর্তি" are
the same word.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable

from .textproc import BANGLA_BLOCK, BANGLA_CHARS, is_bangla, stem, tokenize

#: The Bangla words a university student asks about, and the English
#: words that stand for them.
#:
#: The keys are the surface forms the corpus itself uses.  The values
#: are several words because one Bangla word often means a phrase in
#: English: "ফি" is a fee, and the document says "fee" or "tuition
#: fee" or "per credit fee", and the retrieval has to be able to reach
#: any of them.
#:
#: The list is short on purpose.  It holds the terms of a university,
#: not a dictionary, and a term that is not here is a term the model
#: fallback reads instead.
GLOSSARY: dict[str, tuple[str, ...]] = {
    # -- money ---------------------------------------------------------
    "ফি": ("fee",),
    "ফির": ("fee",),
    "ফের": ("fee",),
    "টিউশন": ("tuition",),
    "টাকা": ("money", "tk", "taka", "fee"),
    "টাকার": ("money", "tk", "taka"),
    "দাম": ("price", "fee", "cost"),
    "পেমেন্ট": ("payment",),
    "খরচ": ("cost", "expense"),
    "বেতন": ("salary",),
    "বিনামূল্যে": ("free",),
    # -- marks and results ---------------------------------------------
    "ফল": ("result",),
    "ফলাফল": ("result", "result"),
    "রেজাল্ট": ("result", "marks"),
    "রেজাল্টের": ("result", "marks"),
    "মার্কশিট": ("marksheet", "transcript"),
    "নম্বর": ("number", "marks"),
    "গ্রেড": ("grade",),
    "সিজিপিএ": ("cgpa", "gpa"),
    "জিপিএ": ("gpa",),
    "ক্রেডিট": ("credit",),
    "ক্রেডিটের": ("credit",),
    "পাস": ("pass",),
    "ফেল": ("fail",),
    # -- attendance ----------------------------------------------------
    "উপস্থিতি": ("attendance",),
    "উপস্থিতির": ("attendance",),
    "উপস্থিত": ("attendance",),
    "অনুপস্থিতি": ("absent", "absence"),
    "ছুটি": ("leave",),
    "ছুটির": ("leave",),
    # -- study ---------------------------------------------------------
    "পরীক্ষা": ("exam", "examination"),
    "পরীক্ষায়": ("exam", "examination"),
    "পরীক্ষার": ("exam", "examination"),
    "পরীক্ষার্কী": ("examiner",),
    "প্রশ্ন": ("question",),
    "প্রশ্নপত্র": ("question", "paper"),
    "উত্তর": ("answer",),
    "কোর্স": ("course",),
    "কোর্সের": ("course",),
    "বিষয়": ("subject", "course"),
    "বিষয়ে": ("subject", "course"),
    "রেজিস্ট্রেশন": ("registration", "register"),
    "রেজিস্টার": ("register",),
    "অ্যাসাইনমেন্ট": ("assignment",),
    "হোমওয়ার্ক": ("homework",),
    "সাবমিশন": ("submission",),
    "ডেডলাইন": ("deadline",),
    "ক্লাসরুম": ("classroom",),
    "হোয়াটসঅ্যাপ": ("whatsapp",),
    "এক্সাম": ("exam",),
    "ল্যাব": ("lab",),
    "ল্যাবরেটরি": ("laboratory",),
    "ডিস্ট্রিবিউশন": ("distribution",),
    "সিলেবাস": ("syllabus", "curriculum"),
    "কারিকুলাম": ("curriculum",),
    "সেমিস্টার": ("semester",),
    "সেমিস্টা": ("semester",),
    "শিডিউল": ("schedule",),
    "রুটিন": ("schedule", "routine"),
    "ক্লাস": ("class",),
    "কেমন": ("how",),
    "কয়": ("how", "many"),
    "টিম": ("team",),
    "গ্রুপ": ("group",),
    "সেশন": ("session",),
    "কোচিং": ("coaching",),
    "স্টাডি": ("study",),
    "পড়াশোনা": ("study",),
    "পড়াশোনার": ("study",),
    "গবেষণা": ("research",),
    "প্রকাশনা": ("publication",),
    "থিসিস": ("thesis",),
    "প্রজেক্ট": ("project",),
    # -- admission -----------------------------------------------------
    "ভর্তি": ("admission", "admit"),
    "ভর্তিতে": ("admission", "admit"),
    "ভর্তির": ("admission", "admit"),
    "এডমিশন": ("admission",),
    "আবেদন": ("application",),
    "আবেদনের": ("application",),
    "আবেদনে": ("application",),
    "যোগ্যতা": ("eligibility", "qualification"),
    "যোগ্যতার": ("eligibility", "qualification"),
    "যোগ্য": ("eligible",),
    "শিক্ষাগত": ("academic",),
    "শিক্ষা": ("education", "academic"),
    "স্কলারশিপ": ("scholarship",),
    "স্টাইপেন্ড": ("stipend",),
    "সিট": ("seat",),
    "ফেস্ট": ("fest",),
    "উদ্বোধন": ("inauguration",),
    # -- the university ------------------------------------------------
    "বিশ্ববিদ্যালয়": ("university",),
    "বিশ্ববিদ্যাল": ("university",),
    "ইউনিভার্সিটি": ("university",),
    "ইউনিভার্সি": ("university",),
    "ইউনিভার্": ("university",),
    "প্রেসিডেন্সি": ("presidency",),
    "প্রেসিডেন্স": ("presidency",),
    "ক্যাম্পাস": ("campus",),
    "বিভাগ": ("department",),
    "বিভাগভেদে": ("department",),
    "বিভাগের": ("department",),
    "ফ্যাকাল্টি": ("faculty",),
    "ফ্যাকাল্": ("faculty",),
    "অধ্যাপক": ("professor", "teacher"),
    "শিক্ষক": ("teacher", "instructor"),
    "শিক্ষকমণ্ডলী": ("faculty",),
    "শিক্ষার্থী": ("student",),
    "শিক্ষার্থীদের": ("student",),
    "অধ্যাপকমণ্ডল": ("faculty",),
    "অফিস": ("office",),
    "ডকুমেন্ট": ("document",),
    "ফর্ম": ("form",),
    "ফর্মে": ("form",),
    "রিজিউম": ("resume", "cv"),
    "পোর্টফোলিও": ("portfolio",),
    # -- services and life ---------------------------------------------
    "হোস্টেল": ("hostel", "hall"),
    "ডাইনিং": ("dining",),
    "ক্যান্টিন": ("canteen",),
    "লাইব্রেরি": ("library",),
    "লাইব্রের": ("library",),
    "ট্রান্সপোর্ট": ("transport",),
    "বাস": ("bus", "transport"),
    "হটলাইন": ("hotline",),
    "কাউন্সেলিং": ("counselling", "counseling"),
    "কাউন্সেলর": ("counsellor", "counselor"),
    "ইন্টার্নশিপ": ("internship",),
    "ইন্টার্নশিপের": ("internship",),
    "প্লেসমেন্ট": ("placement",),
    "প্লেসমেন্টের": ("placement",),
    "ক্যারিয়ার": ("career",),
    "রিক্রুটমেন্ট": ("recruitment",),
    "রিলেভেন্ট": ("relvent",),
    "চাকরি": ("job",),
    "চাকরির": ("job",),
    "নেটওয়ার্কিং": ("networking",),
    "সার্টিফিকেট": ("certificate",),
    "সনদ": ("certificate",),
    "স্বনামধন্য": ("renowned",),
    "মেধা": ("merit",),
    "মেধাভিত্তিক": ("merit",),
    "অভিজ্ঞতা": ("experience",),
    "অভিজ্ঞতার": ("experience",),
    "অভিজ্ঞ": ("experienced",),
    "সুযোগ": ("opportunity",),
    "সুবিধা": ("facility", "benefit"),
    # -- health and contact ----------------------------------------------
    # These are the words a student reaches for when something has
    # happened, and they are the words the corpus uses when it says
    # "Medical Center".  They were missing, and a word the glossary
    # does not know is a word the model has to be asked about -- which
    # is a question whose answer changes from one call to the next, and
    # a question that cannot be asked at all when there is no model.
    # The glossary is the reliable layer, so the common words belong
    # here.
    "মেডিকেল": ("medical",),
    "সেন্টার": ("centre", "center"),
    "সেন্টারের": ("centre", "center"),
    "সেন্টারে": ("centre", "center"),
    "হাসপাতাল": ("hospital",),
    "ডাক্তার": ("doctor",),
    "চিকিৎসা": ("treatment", "medical"),
    "স্বাস্থ্য": ("health",),
    "জরুরি": ("emergency", "urgent"),
    "জরুরী": ("emergency", "urgent"),
    "যোগাযোগ": ("contact",),
    "ঠিকানা": ("address",),
    "ইমেইল": ("email",),
    # -- events ---------------------------------------------------------
    "ইভেন্ট": ("event",),
    "নোটিশ": ("notice",),
    "দিবস": ("day",),
    "আয়োজন": ("event", "organized"),
    "আয়োজিত": ("organized",),
    "আয়োজ": ("event",),
    "অনুষ্ঠিত": ("held",),
    "আলোচনা": ("discussion",),
    "আলোচনায়": ("discussion",),
    "সভা": ("meeting",),
    "সভায়": ("meeting",),
    "সম্মানে": ("honour", "honor"),
    "মাতৃভাষা": ("mother", "language"),
    "মাতৃভাষার": ("mother", "language"),
    "শহীদ": ("martyr",),
    "আন্তর্জাতিক": ("international",),
    "রবীন্দ্রনাথ": ("rabindranath",),
    "বিজ্ঞান": ("science",),
    "ইঞ্জিনিয়ারিং": ("engineering",),
    # -- when and how --------------------------------------------------
    "তারিখ": ("date",),
    "সময়": ("time",),
    "মেয়াদ": ("deadline",),
    "সময়সূচি": ("schedule",),
    "কত": ("how", "many", "much"),
    "কবে": ("when",),
    "কোথায়": ("where",),
    "কেন": ("why",),
    "কীভাবে": ("how",),
    "কীভাব": ("how",),
    "কোন": ("which",),
    "কোনো": ("which",),
}

#: The English prompt that asks the model for a translation.  It asks
#: for the question alone, with no answer, because a translation that
#: carries an answer in it would put words in the student's mouth that
#: they never said -- and the gate would then judge those words.
TRANSLATE_PROMPT = """Translate the following question from Bangla into English.

Rules:
- Output ONLY the English translation. No preamble, no quotes, no explanation.
- Keep every technical term the question uses (course codes, subject names, document names).
- Keep the question a question. Do not answer it, do not add information that is not in it.
- If the question is already in English, output it unchanged."""

#: The prompt that asks the model for a word-by-word gloss.
#:
#: A whole-sentence translation cannot be used to judge the gate.  The
#: gate asks, for every word the student wrote, "does the passage say
#: this?"  -- and a sentence translation has no way of saying which
#: English word stands for which Bangla word.  A gloss does: one line
#: per word, so the alignment is there to be used.
#:
#: It is also cheaper to trust.  A gloss is a list of words, and a
#: hallucinated word in a list is visible and harmless; a hallucinated
#: word in a sentence translation is a meaning the student never
#: asked about.
GLOSS_PROMPT = """For each word of the following Bangla question, give its English meaning.

Rules:
- Output ONE line per word of the question, in the same order.
- Each line must have the form: <bangla word> = <english word>, <english word>
- Give the plain meaning of the word, not a translation of the whole sentence.
- If a word is already English, give it back unchanged.
- Give at least one English word for every Bangla word. Use a comma to separate several.
- Output nothing else: no preamble, no numbering, no explanation."""

#: Below this share of the question the glossary can read, the model is
#: asked for the words the glossary does not have.  The glossary is
#: tried first because it is free and offline; the model is asked only
#: for the questions it cannot read.
MIN_GLOSSARY_COVERAGE = 0.75

#: The question words, in the order a Bangla question puts them.  They
#: matter because a question with no question word is not a question,
#: and the glossary alone cannot tell.
_BANGLA_QUESTION_WORDS = (
    "কি", "কী", "কিভাবে", "কীভাবে", "কেন", "কবে", "কোথায়", "কত",
    "কোন", "কোনো", "কোনটা", "কোনটার", "কতটা", "কতো",
)

#: A bounded set of common Banglish spellings.  It is deliberately not
#: a general transliterator: only these student-domain forms are expanded,
#: and they are used for retrieval, never as evidence or answer text.
BANGLISH_GLOSSARY: dict[str, tuple[str, ...]] = {
    "porikkha": ("exam", "examination"),
    "porikkhar": ("exam", "examination"),
    "porikkhay": ("exam", "examination"),
    "parikkha": ("exam", "examination"),
    "parikkhar": ("exam", "examination"),
    "vorti": ("admission", "enrollment"),
    "vortir": ("admission", "enrollment"),
    "bhorti": ("admission", "enrollment"),
    "bhortir": ("admission", "enrollment"),
    "bivag": ("department",),
    "bibhag": ("department",),
}
_BANGLISH_QUESTION_WORDS = (
    "koto", "kobe", "ki", "kee", "kon", "konta", "kivabe", "keno", "kothay",
)

#: The same words, public.  They are the words a question is built
#: around, and a question that is made of nothing else is a question
#: about the subject it names rather than a question about the student.
QUESTION_WORDS = frozenset((*_BANGLA_QUESTION_WORDS, *_BANGLISH_QUESTION_WORDS))

#: The same words, stemmed.  The light stemmer takes "কোনটা" to
#: "কোনট", and a question word has to be recognised either way.
QUESTION_STEMS = frozenset(stem(word) for word in QUESTION_WORDS)


def is_question_word(token: str) -> bool:
    """Is this content word a question word rather than a subject word?

    "কত" ("how much") says how the question is *put*, not what it is
    about, and no document answers "how much".  The English side gets
    this for free: the stopword list takes "what" and "how" out of the
    content, so an English question is never held to them.  A Bangla
    question has to be told the same rule, or it is refused by a
    passage that never says "how much" -- a refusal that has nothing to
    do with whether the corpus holds the answer.
    """

    return token.lower() in QUESTION_WORDS or stem(token) in QUESTION_STEMS

_BANGLA_RUN = re.compile(r"[\u0980-\u09FF]+")


def is_banglish_question(text: str) -> bool:
    """Does the text contain a known romanised Bangla term or question word?

    This is only a trigger for the bounded local glossary.  Unknown
    spellings are left untouched and still have to pass the evidence gate.
    """

    words = set(re.findall(r"[a-z]+", (text or "").lower()))
    return bool(words & (set(BANGLISH_GLOSSARY) | set(_BANGLISH_QUESTION_WORDS)))


def is_bangla_question(text: str) -> bool:
    """Is this question written in Bangla?

    A question that mixes the two scripts counts as Bangla when the
    Bangla is a real part of it, because a student who writes "ফি
    কত" wants the fee answer whatever script the rest of their
    question came in.
    """

    if not text:
        return False
    bangla = len(_BANGLA_RUN.findall(text))
    if not bangla:
        return False
    return bangla >= 2


def looks_like_question(text: str) -> bool:
    """Does this text ask something?

    A student who types a phrase rather than a question -- "cse322
    exam date" -- means the same thing, and the answerer treats it the
    same way.
    """

    lowered = text.lower()
    for word in _BANGLA_QUESTION_WORDS:
        if word in lowered:
            return True
    return "?" in text or "?" in lowered


#: The words that ask for the last answer again, in another language.
#: "Give reply in English" is not a new question -- it is the previous
#: question asked again -- and it used to be answered with "I could not
#: find that in the Presidency University documents I have", which is
#: the one answer that helps nobody.
_REPLAY_STOPWORDS = frozenset(
    """
    give gives giving show shows reply replies answering answer answers
    respond response responding say says saying tell tells telling repeat
    repeats repeating write writes writing replay again same once more
    me my our us please it its that this these those the a an in into to
    of on and can could would will shall you your we do does is are was
    were want need like only translated translation version
    """.split()
)

#: The same words in Bangla.
_REPLAY_STOPWORDS_BANGLA = frozenset(
    """
    দিন দিয়ে দেওয়া দিবে বলুন বলো বলে উত্তর করুন করো করে আবার একই
    পুনরায় ভাবে ভাবেই জানান জানাতে দিবেন দেন আগের আগে গতকালের
    """.split()
)

#: The languages an answer can be asked for.
_REPLAY_LANGUAGES = {
    "english": "english",
    "bangla": "bangla",
    "bengali": "bangla",
    "bangal": "bangla",
}


def replay_language(question: str) -> str:
    """The language the student wants the **last** answer in.

    "Give the reply in English" is not a question about the university
    or about the student: it is a request for the previous answer, in
    the other language.  It used to be refused with "I could not find
    that in the Presidency University documents I have" -- the one
    answer that helps nobody.

    It returns "english", "bangla" or "" (no replay was asked for).

    It is deliberately strict.  A question that merely **mentions** a
    language -- "what does the syllabus say in English?" -- is a
    question, and it is answered as one.  So a replay request has to
    say nothing else: every word of it is a word of the request.
    """

    text = (question or "").strip()
    if not text or "?" in text:
        return ""

    language = ""
    for word in re.findall(r"[a-z]+", text.lower()):
        if word in _REPLAY_LANGUAGES:
            language = _REPLAY_LANGUAGES[word]
    for word in re.findall(r"[\u0980-\u09FF]+", text):
        if word.startswith("ইংরেজি"):
            language = "english"
        elif word.startswith("বাংলা"):
            language = "bangla"
    if not language:
        return ""

    leftover: list[str] = []
    for word in re.findall(r"[a-z]+", text.lower()):
        if word in _REPLAY_STOPWORDS or word in _REPLAY_LANGUAGES:
            continue
        leftover.append(word)
    for word in re.findall(r"[\u0980-\u09FF]+", text):
        if word in _REPLAY_STOPWORDS_BANGLA:
            continue
        if word.startswith("ইংরেজি"):
            continue
        if word.startswith("বাংলা"):
            continue
        leftover.append(word)
    if leftover:
        return ""
    return language


def _key_variants(word: str) -> list[str]:
    """The forms one Bangla word may appear in.

    The corpus writes "ভর্তি", "ভর্তির", "ভর্তিতে" and the student
    writes all three.  The light Bangla stemmer takes them to one
    stem, so the glossary is keyed on the stem and the stem of each
    key is what is looked up.
    """

    out = [word]
    stemmed = stem(word)
    if stemmed != word:
        out.append(stemmed)
    return out


def _build_index() -> dict[str, tuple[str, ...]]:
    """The glossary, keyed on the stem of every form of every word."""

    index: dict[str, tuple[str, ...]] = {}
    for word, english in GLOSSARY.items():
        for variant in _key_variants(word):
            index.setdefault(variant, english)
    return index


_INDEX = _build_index()


def glossary_terms(text: str) -> list[str]:
    """The English words a Bangla text stands for.

    The words come out in the order they appear, and a word the
    glossary does not know contributes nothing: the point of the
    glossary is to add the English the corpus holds, and a word it
    cannot read is left to the model.
    """

    if not text:
        return []

    out: list[str] = []
    seen: set[str] = set()
    for raw in _BANGLA_RUN.findall(text):
        key = stem(raw)
        english = _INDEX.get(raw) or _INDEX.get(key)
        if not english:
            continue
        for word in english:
            if word not in seen:
                seen.add(word)
                out.append(word)
    return out


def bangla_groups(text: str) -> dict[str, list[str]]:
    """Which English words also count as covering a Bangla word.

    This is the gate's half of the translation.  A student who writes
    "পরীক্ষার ফি" has asked about the exam fee, and a passage that
    says "exam fee" has answered it -- so the English words count as
    covering the Bangla ones.

    It is a group and not a replacement because the gate must still
    judge the student's own words: a word the glossary cannot read is
    a word the passage has to hold *in Bangla* to cover it, and a
    question made entirely of words the glossary does not know is
    refused rather than waved through.
    """

    groups: dict[str, list[str]] = {}
    for raw in _BANGLA_RUN.findall(text):
        key = stem(raw)
        english = _INDEX.get(raw) or _INDEX.get(key)
        if not english:
            continue
        # The key is the stem, because that is what the gate sees: the
        # gate's content words come from the tokeniser, which stems.
        # Keying on the surface form would leave the gate looking for a
        # group it cannot find.
        existing = groups.setdefault(key, [])
        for word in english:
            if word not in existing:
                existing.append(word)
    return groups


def banglish_groups(text: str) -> dict[str, list[str]]:
    """Map known romanised Bangla words to English evidence terms.

    The original words remain in the query.  These groups only let the
    retriever search and judge their explicitly listed equivalents.
    """

    groups: dict[str, list[str]] = {}
    for raw in re.findall(r"[a-z]+", (text or "").lower()):
        english = BANGLISH_GLOSSARY.get(raw) or BANGLISH_GLOSSARY.get(stem(raw))
        if not english:
            continue
        key = stem(raw)
        values = groups.setdefault(key, [])
        for word in english:
            if word not in values:
                values.append(word)
    return groups


def glossary_coverage(text: str) -> float:
    """How much of a Bangla text the glossary can read.

    It is the share of the text's *content* words that the glossary
    knows.  A question the glossary reads well does not need the
    model; a question it cannot read at all does.
    """

    content = [
        t for t in tokenize(text, drop_stopwords=True) if BANGLA_CHARS.match(t)
    ]
    if not content:
        return 1.0
    known = 0
    for raw in _BANGLA_RUN.findall(text):
        key = stem(raw)
        if _INDEX.get(raw) or _INDEX.get(key):
            known += 1
    return min(1.0, known / max(1, len(content)))


def english_reading(text: str) -> str:
    """The question in English, as far as the glossary can read it.

    This is what the retrieval searches with.  It is *not* what the
    answer is about: the answer is about the question the student
    asked, in the language they asked it.
    """

    terms = glossary_terms(text)
    for values in banglish_groups(text).values():
        for word in values:
            if word not in terms:
                terms.append(word)
    if not terms:
        return text
    return text + " " + " ".join(terms)


@dataclass
class Translation:
    """The outcome of reading a question in two languages."""

    #: The question as the student wrote it.
    original: str = ""
    #: The question in English, for the retrieval to search with.
    english: str = ""
    #: Was the English read by the glossary, or by the model?
    by_model: bool = False
    #: Why there is no English reading, when there is not one.
    reason: str = ""

    @property
    def usable(self) -> bool:
        """Is there an English reading to search with?"""

        return bool(self.english.strip())


def from_glossary(question: str) -> Translation:
    """Read a question with the glossary alone."""

    english = glossary_terms(question)
    return Translation(
        original=question,
        english=" ".join(english),
        by_model=False,
        reason="" if english else "the glossary does not cover this question",
    )


def build_translation_prompt(question: str) -> str:
    """The prompt that asks the model to read a question in English."""

    return (
        f"{TRANSLATE_PROMPT}\n\n"
        "QUESTION:\n"
        f"{question.strip()}\n"
        "END QUESTION"
    )


def parse_translation(text: str, question: str) -> Translation:
    """Read the model's answer as a translation.

    The model's reply is trimmed of the quotes and preambles a model
    adds when told to translate, and the question is kept as the
    original.  A reply that is empty is not a translation: saying so
    is better than searching with nothing.
    """

    cleaned = (text or "").strip()
    for prefix in ("Translation:", "translation:", "English:", "english:"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :].strip()
    cleaned = cleaned.strip("`").strip()
    if cleaned.startswith('"') and cleaned.endswith('"') and len(cleaned) > 1:
        cleaned = cleaned[1:-1].strip()

    if not cleaned:
        return Translation(
            original=question,
            english="",
            by_model=True,
            reason="the model returned no translation",
        )

    return Translation(original=question, english=cleaned, by_model=True)


def english_gate_terms(question: str) -> list[str]:
    """The English words a gate should judge a Bangla question against.

    A gate that judged the Bangla words of the question against an
    English passage would refuse every Bangla question in the corpus,
    because "পরীক্ষা" is not in a document that says "exam".  So the
    gate judges the English reading of the question instead -- the
    same words, said in the language the documents are written in.
    """

    return glossary_terms(question)


# ---------------------------------------------------------------------------
# the model's gloss
# ---------------------------------------------------------------------------

#: A line of a gloss: the Bangla word, then "=", then the English.
_GLOSS_LINE = re.compile(r"([^=\n]{1,40}?)\s*=\s*(.+)")

#: A number in front of the word, which a model adds when it is told to
#: number its output.  The numbering is stripped rather than trusted.
_GLOSS_NUMBER = re.compile(r"^\s*\d+\s*[.)]\s*")


def build_gloss_prompt(question: str) -> str:
    """The prompt that asks the model to gloss the question word by word."""

    return (
        f"{GLOSS_PROMPT}\n\n"
        "QUESTION:\n"
        f"{question.strip()}\n"
        "END QUESTION"
    )


def parse_gloss(text: str) -> dict[str, list[str]]:
    """Read the model's gloss as groups of English words.

    The key is the *stem* of the Bangla word, because that is the form
    the gate's content words take.  A line that cannot be read -- no
    "=", an empty right-hand side, a word that is not Bangla at all --
    is dropped rather than guessed at: a wrong gloss is a wrong
    translation, and a wrong translation is an answer about a question
    the student did not ask.
    """

    groups: dict[str, list[str]] = {}
    for line in (text or "").splitlines():
        match = _GLOSS_LINE.search(line)
        if not match:
            continue
        left = _GLOSS_NUMBER.sub("", match.group(1)).strip()
        right = match.group(2).strip()
        if not left or not right:
            continue
        if not BANGLA_CHARS.search(left):
            # The line is not about a Bangla word.  It may be a header
            # ("Bangla = English") or a stray remark.
            continue
        words = []
        for part in right.split(","):
            word = part.strip().strip(".\"'").lower()
            if not word or not word.replace("-", "").replace(" ", "").isalpha():
                continue
            if word not in words:
                words.append(word)
        if not words:
            continue
        key = stem(left)
        existing = groups.setdefault(key, [])
        for word in words:
            if word not in existing:
                existing.append(word)
    return groups


def merge_groups(
    base: dict[str, list[str]], extra: dict[str, list[str]]
) -> dict[str, list[str]]:
    """Two sets of groups, one after the other.

    The glossary's words come first: they are the checked ones, and a
    word the model offers as well does not displace the glossary's
    reading of it -- it joins it.
    """

    merged: dict[str, list[str]] = {}
    for source in (base, extra):
        for key, words in source.items():
            existing = merged.setdefault(key, [])
            for word in words:
                if word not in existing:
                    existing.append(word)
    return merged


def english_words(groups: dict[str, list[str]]) -> list[str]:
    """Every English word in a set of groups, in order and without repeats."""

    out: list[str] = []
    for words in groups.values():
        for word in words:
            if word not in out:
                out.append(word)
    return out


def reading_from_groups(question: str, groups: dict[str, list[str]]) -> str:
    """The question with the English reading of it added.

    Both are kept.  The Bangla is what the student wrote, and it reaches
    the Bangla pages of the corpus; the English is what the English
    pages are written in.  A question read in only one of them finds
    only half the answer.
    """

    words = english_words(groups)
    if not words:
        return question
    return f"{question} {' '.join(words)}"


def unknown_words(question: str, groups: dict[str, list[str]]) -> list[str]:
    """The Bangla words the groups do not cover.

    These are the words the model is asked about, and they are also the
    words the gate cannot excuse: a passage that does not say anything
    about them does not answer the question, however well it covers the
    rest of it.
    """

    out: list[str] = []
    for raw in _BANGLA_RUN.findall(question):
        key = stem(raw)
        if key in groups:
            continue
        if key not in out:
            out.append(key)
    return out
