"""Replies to greetings, in the same shape as every other answer.

A student who types "hi" is not asking a question, and the honest answer to
"hi" is not "I could not find that in the Presidency University documents I
have."  That sentence is the refusal for a question the corpus cannot
answer, and a greeting is not a question -- it is the start of a
conversation.  Refusing it makes the assistant look broken, and it is the
first thing a student tries.

So greetings are recognised here, before any retrieval happens, and are
answered from a fixed template.  Three rules keep this safe:

1. The reply contains **no facts about the university**.  It says what the
   assistant can be asked, never what the university is.  A greeting has no
   evidence behind it and must not pretend to have any.
2. The greeting must be the **whole message**.  "hi, what is the fee for
   CSE322?" is a real question with a greeting stuck to the front of it,
   and it goes down the normal path like any other question.
3. The reply is **structured**, the same way every other answer is: a
   sentence for the greeting itself and a list of what the student can ask
   about.  Not a wall of prose, and not bullet points pretending to be
   findings.

Nothing here is allowed to be slow.  A greeting is answered without a
retrieval, without a model call and without touching the network, so "hi"
comes back in the time it takes to draw a button.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

#: The punctuation that is stripped from the ends of a message before it is
#: matched.  "Hello!" and "hello." and "(hi)" are all the same greeting.
_EDGE_PUNCTUATION = " \t\r\n.,!?:;\"'()[]{}<>~…"

#: A message that is a greeting and nothing else.  Anything longer is a
#: question that happens to open with a greeting.
_WHITESPACE = re.compile(r"\s+")


@dataclass(frozen=True)
class Greeting:
    """One recognised greeting, and what kind of greeting it is."""

    #: "hello", "how_are_you", "thanks" or "bye".
    kind: str
    #: The message as it was matched, lower-cased and trimmed.
    matched: str
    #: True when the student wrote in Bangla.  The project answers in the
    #: language of the question, and that rule does not stop at greetings.
    bangla: bool = False


#: The greetings, grouped by the kind of reply they get.  The reply is
#: written for the kind, not for the phrase, so "salam" and "assalamu
#: alaikum" are answered in the same words.
GREETINGS: dict[str, tuple[str, ...]] = {
    "hello": (
        "hi",
        "hii",
        "hiii",
        "hiya",
        "hey",
        "heya",
        "hello",
        "helo",
        "hi there",
        "hello there",
        "hey there",
        "greetings",
        "good morning",
        "good afternoon",
        "good evening",
        "salam",
        "salaam",
        "assalamu alaikum",
        "assalamualaikum",
        "আসসালামু আলাইকুম",
        "আসসালামুআলাইকুম",
        "সালাম",
        "শুভ সকাল",
        "শুভ সন্ধ্যা",
        "হ্যালো",
        "হেলো",
    ),
    "help": (
        "help",
        "who are you",
        "what are you",
        "what can you do",
        "what can you do for me",
        "what can i ask",
        "what can i ask you",
        "how can you help me",
        "তুমি কে",
        "আপনি কে",
        "তুমি কী করতে পারো",
    ),
    "how_are_you": (
        "how are you",
        "how are you doing",
        "how are you today",
        "how's it going",
        "hows it going",
        "how r u",
    ),
    "thanks": (
        "thanks",
        "thank you",
        "thankyou",
        "thanks a lot",
        "many thanks",
        "thx",
        "ধন্যবাদ",
        "ধন্যবাদ জানাতে",
    ),
    "bye": (
        "bye",
        "goodbye",
        "good bye",
        "see you",
        "see you later",
        "cya",
        "বিদায়",
    ),
}

#: Any character that is not an English letter and not a Bangla letter.
#: Used to tell the two languages apart when the message has no other
#: clue, because the reply has to come back in the same language.
_BANGLA = re.compile(r"[\u0980-\u09FF]")


def normalise(text: str) -> str:
    """The message as it is matched: trimmed, unpunctuated, one space."""

    cleaned = (text or "").strip().lower()
    cleaned = re.sub(r"[.,!?;:]+", " ", cleaned)
    cleaned = cleaned.strip(_EDGE_PUNCTUATION)
    return _WHITESPACE.sub(" ", cleaned)


def detect_greeting(text: str) -> Greeting | None:
    """Is this whole message a greeting?

    The match has to be the entire message.  That is what keeps "hi, what
    is the fee for CSE322?" out of this path: it is a question with a
    greeting in front of it, and it deserves the full retrieval and the
    full answer.
    """

    cleaned = normalise(text)
    if not cleaned:
        return None

    for kind, phrases in GREETINGS.items():
        for phrase in phrases:
            if cleaned == phrase:
                return Greeting(
                    kind=kind,
                    matched=cleaned,
                    bangla=bool(_BANGLA.search(cleaned)),
                )

    # Natural openers often combine two greetings: "Hi, how are you?"
    # or even "Hi, hello, how are you doing?".  Strip only whole leading
    # greeting phrases, then accept the remainder only when it is one of
    # the known how-are-you forms.  A real question after the greeting is
    # still sent through normal retrieval.
    remainder = cleaned
    used_greeting = False
    hello_phrases = sorted(GREETINGS["hello"], key=len, reverse=True)
    for _ in range(4):
        if used_greeting and remainder in GREETINGS["how_are_you"]:
            return Greeting(
                kind="how_are_you",
                matched=cleaned,
                bangla=bool(_BANGLA.search(cleaned)),
            )
        opener = next(
            (phrase for phrase in hello_phrases
             if remainder == phrase or remainder.startswith(phrase + " ")),
            None,
        )
        if opener is None or remainder == opener:
            break
        remainder = remainder[len(opener):].strip()
        used_greeting = True

    if used_greeting and remainder in GREETINGS["how_are_you"]:
        return Greeting(
            kind="how_are_you",
            matched=cleaned,
            bangla=bool(_BANGLA.search(cleaned)),
        )
    return None


#: What the assistant can be asked about.  Every item names a subject the
#: corpus really holds -- there are documents for the CSE curriculum, for
#: admissions, for the Controller of Examinations, for the library and for
#: student affairs -- so the list is a promise the corpus can keep rather
#: than a list of things the assistant wishes it could do.
CAPABILITIES: tuple[tuple[str, str], ...] = (
    (
        "Courses, credits and the curriculum",
        "what the department offers, and what each course carries",
    ),
    (
        "Fees",
        "per-credit and semester fees, and the office that owns them",
    ),
    (
        "Admissions and examinations",
        "eligibility, the rules, schedules and results",
    ),
    (
        "The library, student affairs and campus life",
        "the services, the contacts, and how the offices work",
    ),
    (
        "Your own record",
        "your SIMS results, Classroom coursework and WhatsApp messages, when you are signed in",
    ),
)


def _capability_list() -> str:
    """The list of subjects, as markdown bullets."""

    return "\n".join(
        f"- **{title}** -- {detail}" for title, detail in CAPABILITIES
    )


def greeting_reply(greeting: Greeting) -> str:
    """The reply to a greeting.

    Short, structured and free of facts about the university.  A greeting
    gets a greeting's worth of words: one sentence and a list of what the
    student can ask about.  Anything longer would be padding, and anything
    that stated a fact would be a claim with nothing behind it.
    """

    if greeting.kind == "thanks":
        if greeting.bangla:
            return "স্বাগতম। পরের প্রশ্নটি করুন।"
        return "You are welcome. Ask me the next one."

    if greeting.kind == "bye":
        if greeting.bangla:
            return "বিদায়। প্রয়োজন হলে যেকোনো সময় ফিরে আসুন।"
        return "Goodbye. Come back with a question whenever you need one."

    if greeting.kind == "how_are_you":
        if greeting.bangla:
            return (
                "আমি ভালো আছি, ধন্যবাদ। বিশ্ববিদ্যালয়ের নথি তৈরি আছে, আমি প্রস্তুত।\n\n"
                "আপনি জিজ্ঞাসা করতে পারেন:\n\n"
                "- **কোর্স, ক্রেডিট ও কারিকুলাম** -- বিভাগে কী কী কোর্স আছে এবং প্রতিটি কোর্সে কত ক্রেডিট\n"
                "- **ফি** -- প্রতি ক্রেডিট ও সেমিস্টারের ফি, এবং কোন অফিস তা দেখে\n"
                "- **ভর্তি ও পরীক্ষা** -- যোগ্যতা, নিয়ম, সময়সূচি ও ফলাফল\n"
                "- **লাইব্রেরি, স্টুডেন্ট অ্যাফেয়ার্স ও ক্যাম্পাস** -- সেবা, যোগাযোগ ও অফিসের কাজের ধরন\n"
                "- **আপনার নিজের রেকর্ড** -- সাইন ইন করলে আপনার SIMS ফল, Classroom কাজ ও WhatsApp বার্তা"
            )
        return (
            "I am doing well, thanks for asking -- and I am ready to help.\n\n"
            "Ask me about:\n\n" + _capability_list()
        )

    if greeting.bangla:
        return (
            "হ্যালো। আমি CAMPUS.PU -- প্রেসিডেন্সি বিশ্ববিদ্যালয়ের কম্পিউটার সায়েন্স "
            "অ্যান্ড ইঞ্জিনিয়ারিং বিভাগের সহকারী।\n\n"
            "আমি বিশ্ববিদ্যালয়ের নিজস্ব নথি থেকে উত্তর দিই, এবং প্রতিটি তথ্যের উৎস "
            "দেখিয়ে দিই। আপনি জিজ্ঞাসা করতে পারেন:\n\n"
            "- **কোর্স, ক্রেডিট ও কারিকুলাম** -- বিভাগে কী কী কোর্স আছে এবং প্রতিটি কোর্সে কত ক্রেডিট\n"
            "- **ফি** -- প্রতি ক্রেডিট ও সেমিস্টারের ফি, এবং কোন অফিস তা দেখে\n"
            "- **ভর্তি ও পরীক্ষা** -- যোগ্যতা, নিয়ম, সময়সূচি ও ফলাফল\n"
            "- **লাইব্রেরি, স্টুডেন্ট অ্যাফেয়ার্স ও ক্যাম্পাস** -- সেবা, যোগাযোগ ও অফিসের কাজের ধরন\n"
            "- **আপনার নিজের রেকর্ড** -- সাইন ইন করলে আপনার SIMS ফল, Classroom কাজ ও WhatsApp বার্তা"
        )

    return (
        "Hello. I am CAMPUS.PU, the assistant for the Department of Computer Science "
        "and Engineering, Presidency University.\n\n"
        "I answer from the university's own documents, and I show where each fact "
        "came from. Ask me about:\n\n" + _capability_list()
    )
