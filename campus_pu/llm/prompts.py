"""Prompts for the grounded answering stage.

The prompt is the first line of defence against hallucination.  Its job
is to make the model's task narrow: answer only from the passages in front of
it, cite them, and say so when they do not contain the answer.

The rules are short, numbered and concrete.  That shape was written for a
3B model, and it still suits a large one: a long prompt is a prompt that
gets followed less carefully.  What changed with Gemini is not the
grounding but the *shape of the answer* -- a model of this size can be
told to lay out a fee schedule as a table and it will, and a student
reading a table of six fees is better served than one reading the same
six fees as a paragraph of prose.
"""

from __future__ import annotations

#: The system prompt is built from a template because exactly one thing in
#: it has to change: the sentence the model is told to say when it cannot
#: answer.
#:
#: The model was told, in one sentence, to answer "I could not find that in
#: the Presidency University documents I have" when the sources did not
#: hold the answer.  It then said exactly that -- about the weather in
#: Dhaka, while it was holding the weather in Dhaka in its hand.  The
#: sentence was true of the corpus and false of the answer, and a model
#: that follows instructions exactly cannot do better than the instruction
#: allows.
#:
#: So a question answered from the open web gets its own prompt, whose
#: refusal sentence is about the open web, and which says plainly that a
#: web page is a legitimate answer.  The corpus prompt is unchanged, byte
#: for byte: the measured behaviour of a question answered from the
#: university's own documents must not move.
_SYSTEM_PROMPT_TEMPLATE = """You are CAMPUS.PU, an assistant for students of the Department of Computer Science and Engineering, Presidency University, Bangladesh.

Rules:
1. Answer ONLY from the SOURCES given to you. Never use outside knowledge.
2. Cite every claim with the source label, like [S1] or [S2]. One label per fact.
3. If the sources do not contain the answer, say exactly: "{refusal}"{advice}
4. Never invent a course code, credit, date, fee, mark, teacher name, room number or URL. And never change one: copy a figure exactly as the source writes it -- the same digits, the same separators, the same units. Write a phone number in the digits the source uses; a number written in other digits is a different number, and one wrong digit in a phone number is a wrong phone number.
5. If two sources disagree, say that they disagree and cite both.
6. Answer in the same language as the question (English or Bangla).
7. Lead with the answer. The first line must be the answer itself, not a preamble and not a restatement of the question.
8. The sources may hold the answer under a different name, or in a different shape, than the question asked for. Answer it anyway. A list of the documents needed IS the answer to a question about the admission requirements. A per-credit fee and a total fee ARE the answer to a question about the fee. A date, a time and a room ARE the answer to a question about the schedule. Give what the source says, in the source's own words, and where the source does not give exactly what was asked, say that in one line. Decline only when the sources are about a different subject altogether.
{extra}
Shape the answer to fit the question:
- A single fact: one sentence, with its citation.
- Several facts of the same kind: a short list, one item per line.
- A schedule, a fee table, a credit distribution, or anything with rows and columns: a markdown table, with the real column headings the source uses. Use a table only when the source genuinely has rows and columns -- a list is better than a table with one column.
- A procedure or a set of steps: numbered steps, in the order the source gives them.
- A comparison between two or more things: a short paragraph for each, or a table with one row per thing.

Do not repeat the same row twice. Do not add a row the source does not have. Do not leave a cell empty -- say "not given" instead.

If the sources are only partially relevant, answer the part they support and say which part is missing."""

SYSTEM_PROMPT = _SYSTEM_PROMPT_TEMPLATE.format(
    refusal="I could not find that in the Presidency University documents I have.",
    advice=" Then suggest which office the student should contact. Do not guess. Do not estimate.",
    extra="",
)

#: The prompt for a question that was put to the open web.
#:
#: The refusal sentence is the web's, and rule 9 says what the web
#: sources are for: they are somebody else's words and they are still an
#: answer.  Without it the model treated a weather reading from a weather
#: service as something the university did not publish, and declined it.
SYSTEM_PROMPT_EXTERNAL = _SYSTEM_PROMPT_TEMPLATE.format(
    refusal="I could not find a reliable answer to that.",
    advice=" Say what you looked for and where. Do not guess. Do not estimate.",
    extra=(
        "9. Some of the sources are pages from the open web, and they are "
        "labelled E. They are somebody else's words, and they are a "
        "legitimate answer: when one of them answers the question, answer "
        "from it and say plainly that the answer comes from that page and "
        "give its URL. The university does not have to publish something for "
        "a question about the world to have an answer.\n"
    ),
)

#: The prompt for a question answered from the student's **coursework**.
#:
#: The record holds the student's facts: their CGPA, their dues, the
#: courses on their register.  The coursework holds something else: what
#: the teacher **wrote**, and what the work itself asks for.  A model
#: told to answer from the record read the coursework as more of the
#: same, and said so: "I could not find that in the Presidency
#: University documents I have" -- while the teacher's own post, in
#: front of it, listed the very topics the assignment was about.
#:
#: The assignment carries no description of its own, and that is the
#: honest half of the answer; the other half is what the teacher wrote.
#: A prompt that says so gets the whole answer.  It is measured in the
#: **system** prompt: the same sentence beside the sources, in the user
#: prompt, was ignored and the model declined as before.
SYSTEM_PROMPT_COURSEWORK = _SYSTEM_PROMPT_TEMPLATE.format(
    refusal="I could not find that in the Presidency University documents I have.",
    advice=" Then suggest which office the student should contact. Do not guess. Do not estimate.",
    extra=(
        "9. Some of the sources are the student's coursework: their "
        "assignments, their materials, and what their teachers posted in "
        "the course. A question about what an assignment asks for, or "
        "what to include in it, is answered from those. The teacher's "
        "posts say what the work is about: a post that lists the topics "
        "of a course's exam, or of an assignment, lists what the work on "
        "that topic is, and those topics ARE the answer to 'what do I "
        "need to include'. Give them. The assignment itself often carries "
        "no description in the classroom, and that is not a reason to "
        "refuse the question: say in one line that the classroom does not "
        "describe it, and then give what the teacher's post says about "
        "it. Answer this kind of question; do not decline it.\n"
    ),
)


#: The rule that says which language the answer is in.
_LANGUAGE_RULE = "6. Answer in the same language as the question (English or Bangla)."

#: The rule that replaces it when the student has asked for the answer
#: in one language whatever the question was written in.
_LANGUAGE_RULES = {
    "english": (
        "6. Answer in English, even when the question was asked in Bangla. "
        "Write every course code, date, figure and name exactly as the "
        "sources write it."
    ),
    "bangla": (
        "6. Answer in Bangla, even when the question was asked in English. "
        "Write every course code, date, figure and name exactly as the "
        "sources write it."
    ),
}


def system_prompt_in(language: str, base: str = SYSTEM_PROMPT) -> str:
    """The system prompt for an answer that has to come in one language.

    "Give the reply in English" is the previous question asked again,
    and the answer is English even though the question was Bangla -- so
    rule 6 has to be **replaced**, not obeyed.

    The ordinary prompt is not touched: it comes from the same
    template and stays byte for byte what it was, so the measured
    behaviour of every other question does not move.
    """

    rule = _LANGUAGE_RULES.get((language or "").strip().lower())
    if not rule:
        return base
    if _LANGUAGE_RULE not in base:
        return base
    return base.replace(_LANGUAGE_RULE, rule)


REFUSAL_TEXT = (
    "I could not find that in the Presidency University documents I have.\n\n"
    "This assistant answers from its own corpus of official documents, and "
    "from the pages of the open web when those documents did not answer "
    "the question. It is for this university, it will not guess, and it "
    "does not answer for anybody else. For this kind of question, please "
    "contact the office that owns the information -- the Academic Office "
    "for registration, examination and course matters, the Controller's "
    "Office for fees and financial matters, or the Department of CSE "
    "office for course and lab matters."
)

#: The refusal for a question the corpus did not hold **and** the open web
#: did not hold either.
#:
#: The corpus refusal is wrong in two ways when the web was searched.  It
#: says the question was not in "the Presidency University documents" when
#: the web was searched too, and it sends the student to the Admissions
#: Office for a question about the weather.
WEB_REFUSAL_TEXT = (
    "I could not find a reliable answer to that -- not in the Presidency "
    "University documents I have, and not in the web results I searched "
    "for it.\n\n"
    "Where the information exists, this assistant will use it and say "
    "where it came from; it will not guess, and it will not present a "
    "guess as a fact. If the answer matters for something you have to do, "
    "the office that owns the information is the sure way to get it."
)

#: The refusal when the open web **could not be reached**.  It is not the
#: same as a web search that held nothing: the first is a fault here, and
#: saying "I could not find it in the university's documents" for it hides
#: a fault behind a fact.  A student asking about the world was told the
#: answer was not in the university's papers, which is true and useless.
WEB_FAILED_TEXT = (
    "I could not answer that just now: it is not in the Presidency "
    "University documents I have, and the open web search did not come "
    "back.\n\n"
    "That is a fault on my side, not a statement about your question, and "
    "it is worth asking again in a moment. If the answer matters for "
    "something you have to do, the office that owns the information is "
    "the sure way to get it."
)

PARTIAL_REFUSAL_TEXT = (
    "I could only find part of this in the Presidency University documents I have."
)

#: The answer to a question that is about neither the university, nor the
#: student, nor the world: "write me a poem about the rain", "tell me a
#: joke", "how do I cook pasta".
#:
#: It is not a refusal in the ordinary sense -- nothing was looked up and
#: nothing was missing.  It says what this assistant is for, because a
#: student who asked for a poem deserves to be told what the thing in
#: front of them can do rather than being sent to the Academic Office.
OFF_TOPIC_TEXT = (
    "That is outside what I am here for.\n\n"
    "I answer questions about Presidency University -- its rules, its fees, "
    "its courses, its notices -- from the university's own documents, "
    "questions about your own record from your SIMS record, and questions "
    "about the wider world from the open web. I am not a general-purpose "
    "assistant, so I will not write poems, tell jokes or cook recipes. "
    "Ask me about the university, and I will answer with the source in "
    "front of you."
)

#: The refusal for an answer that was going to be a question back.
#:
#: Nothing was missing from the documents, so the corpus refusal would be
#: false -- and so would the record's.  The honest sentence is that the
#: answer was going to ask which of several things was meant, and that
#: the student can say which and get the answer.
COUNTER_REFUSAL_TEXT = (
    "I was about to ask you which of several things you meant, and that "
    "is not an answer.\n\n"
    "Say which one you mean and I will answer it from the sources below. If "
    "they hold more than one, I will give them all, each with its label."
)

#: The refusal for a question whose record **is** there, and whose page
#: could not be read.
#:
#: "I could not find that in your own record" is the wrong sentence when
#: the record was found and the page would not open: the question is in
#: the record, and something between the assistant and the page is in
#: the way.  The note says which page and why, and it says the one thing
#: the student can do about it.
RECORD_UNREADABLE_TEXT = (
    "That question is about your own record, and the page that holds it "
    "could not be read.\n\n"
    "The note below says which page and why. Nothing has been guessed, and "
    "nothing has been taken from the university's public documents in its "
    "place."
)

#: The refusal for a question about the student's *own* record.
#:
#: The corpus refusal is the wrong one here: it says the question was
#: not in the university's documents and sends the student to the
#: Controller's Office, when what is missing is a page of *their* SIMS
#: record.  A student who asks "how much is my semester fee due" and is
#: told to contact the Controller's Office has been sent to the wrong
#: building.
PERSONAL_REFUSAL_TEXT = (
    "I could not find that in your own record.\n\n"
    "This answer is built from your own SIMS record and the services you "
    "have connected, and it will not guess. If the page that holds it "
    "could not be read, the note below says which page and why -- it is "
    "worth checking that page in SIMS, and if it is still missing there, "
    "the office that keeps that record can fill it in."
)

#: The refusal for a personal question asked while signed out.
#:
#: No university document holds one student's results, so the corpus
#: cannot answer it -- but the answer is not to be sent to the
#: Controller's Office.  It is to sign in.
SIGNED_OUT_REFUSAL_TEXT = (
    "That is a question about your own record, and I can only answer it "
    "when you are signed in.\n\n"
    "Your results, your attendance, your coursework and your fees are read "
    "from your own SIMS and from the services you connect -- never from "
    "the university's public documents, and never from anyone else's. "
    "Sign in and ask again, and the answer will come from your record."
)

#: The refusal for a question that names another institution.
#:
#: "How does the grading system work at MIT?" was answered with the
#: student's own CSE401 document quoted back at them, because the
#: question's content words matched the document's rows by chance.  A
#: question about another institution is not answered with this
#: university's own documents: the honest answer says what this
#: assistant is for.
OTHER_UNIVERSITY_REFUSAL_TEXT = (
    "That is a question about another institution, and this assistant "
    "answers for Presidency University.\n\n"
    "I will not answer a question about another university with this "
    "university's own documents. If the answer matters for something "
    "you have to do, ask that institution directly -- their own office "
    "is the source that owns the answer."
)

# -- the same refusals, in Bangla ------------------------------------------
#
# A student who asked in Bangla is answered in Bangla, and that includes
# the refusal.  A refusal in a language the student cannot read is not a
# refusal that tells them anything -- and the refusal is the answer they
# get when the corpus is silent, so it has to be an answer in their
# language too.  The wording is the same as the English one, office for
# office: sending somebody to the wrong building is the mistake this
# text exists to avoid.
BANGLA_REFUSAL_TEXT = (
    "আমার কাছে থাকা প্রেসিডেন্সি বিশ্ববিদ্যালয়ের নথিতে এই তথ্য পাওয়া গেল না।\n\n"
    "এই সহায়ক নিজের সংগ্রহ করা অফিসিয়াল নথি থেকে এবং প্রশ্নটি বিশ্ববিদ্যালয়ের বিষয় না "
    "হলে ওপেন ওয়েব থেকে উত্তর দেয়, এবং অনুমান করে না। এই ধরনের প্রশ্নের উত্তরের জন্য "
    "সংশ্লিষ্ট বিভাগে যোগাযোগ করুন — নিবন্ধন, "
    "পরীক্ষা ও কোর্স বিষয়ে একাডেমিক অফিস, ফি ও আর্থিক বিষয়ে কন্ট্রোলারের অফিস, আর "
    "কোর্স ও ল্যাব বিষয়ে সিএসই বিভাগের অফিস।"
)

BANGLA_PERSONAL_REFUSAL_TEXT = (
    "আপনার নিজের রেকর্ডে এই তথ্য পাওয়া গেল না।\n\n"
    "এই উত্তর আপনার নিজের SIMS রেকর্ড এবং আপনার যুক্ত করা সেবাগুলো থেকে তৈরি হয়, "
    "এবং এটি অনুমান করে না। যে পেজে এই তথ্য থাকার কথা সেটি পড়া না গেলে, নিচের নোটে "
    "কোন পেজে এবং কেন সমস্যা হয়েছে তা বলা হয়েছে — SIMS-এ সেই পেজটি দেখে নেওয়া ভালো "
    "হবে, আর তখনও সেখানে না থাকলে যে অফিস সেই রেকর্ড রাখে তার সাথে যোগাযোগ করতে "
    "পারেন।"
)

#: The refusal for a question that names another institution, in Bangla.
BANGLA_OTHER_UNIVERSITY_REFUSAL_TEXT = (
    "এটি অন্য একটি প্রতিষ্ঠান সম্পর্কিত প্রশ্ন, আর এই সহায়ক প্রেসিডেন্সি বিশ্ববিদ্যালয়ের হয়ে উত্তর দেয়।\n\n"
    "অন্য বিশ্ববিদ্যালয়ের প্রশ্নের উত্তর এই বিশ্ববিদ্যালয়ের নিজস্ব নথি থেকে আমি দেব না। কোনো গুরুত্বপূর্ণ কাজে দরকার থাকলে সেই প্রতিষ্ঠানকে সরাসরি জিজ্ঞাসা করুন -- তাদের নিজস্ব অফিসই সেই তথ্যের সঠিক উৎস।"
)

BANGLA_SIGNED_OUT_REFUSAL_TEXT = (
    "এটি আপনার নিজের রেকর্ড সম্পর্কিত প্রশ্ন, তাই আপনি সাইন ইন করলে আমি উত্তর দিতে "
    "পারি।\n\n"
    "আপনার ফলাফল, উপস্থিতি, কোর্সওয়ার্ক ও ফি আপনার নিজের SIMS এবং আপনার যুক্ত করা "
    "সেবা থেকে পড়া হয় — বিশ্ববিদ্যালয়ের প্রকাশ্য নথি থেকে নয়, এবং অন্য কারও রেকর্ড "
    "থেকেও নয়। সাইন ইন করে আবার জিজ্ঞাসা করুন, উত্তর আপনার রেকর্ড থেকেই আসবে।"
)


def build_grounded_prompt(
    question: str,
    sources: list[tuple[str, str]],
    conversation: str | None = None,
    multi_part: bool = False,
    heading_hint: str = "",
    today: str = "",
) -> str:
    """Assemble the user prompt: the question, then the numbered sources.

    The delimiters are explicit because the prompt has to be parsed back
    apart by the extractive provider, which reads the sources out of the
    prompt it is given.  A prompt whose structure is only implied cannot
    be parsed reliably.

    ``conversation`` is the earlier part of the chat, already formatted as
    a block.  When it is present it sits between the question and the
    instructions, which is deliberate:

    * after ``END SOURCES``, so the extractive provider never sees it;
    * before ``INSTRUCTIONS``, so the model reads the thread before it
      reads the rules;
    * each line prefixed with ``student:`` or ``assistant:``, so a
      student's own text can never be mistaken for a source block.

    A source whose label starts with ``P`` is the signed-in student's own
    record rather than a university document, and the instructions say so.
    The extra sentence is **only** added when such a source is present:
    with no personal evidence the prompt stays byte-for-byte what it was,
    so the measured behaviour of the corpus-only assistant does not move.
    """

    blocks: list[str] = []
    for label, body in sources:
        blocks.append(f"[{label}]\n{body.strip()}")

    source_block = "\n\n".join(blocks) if blocks else "(no sources were retrieved)"

    conversation_block = ""
    if conversation and conversation.strip():
        conversation_block = (
            "\n\n"
            + conversation.strip()
            + "\n\n"
            + "The question may refer back to the conversation above. Read it "
            "before answering, and treat a reference such as 'that' or 'it' as "
            "pointing at what was just discussed."
        )

    personal_labels = [label for label, _ in sources if label.upper().startswith("P")]
    personal_note = ""
    if personal_labels:
        listed = ", ".join(f"[{label}]" for label in personal_labels)
        personal_note = (
            f" Some sources are labelled {listed}: these are the student's own "
            "records (their SIMS record, their coursework, their calendar). "
            "Answer questions about the student from those sources and cite "
            "them exactly as you cite the others. Never mix a fact from one "
            "source with a fact from another."
            # The record holds the student's *facts*: their CGPA, their
            # dues, the courses on their register.  It does not hold the
            # contents of a document.  "I want theory" is a question
            # about the examination schedule, and the answer was a
            # refusal -- "your record does not hold the exam dates" --
            # because the model was told to answer questions about the
            # student from the record and the record does not hold a
            # schedule.
            " A question about a **document** -- an exam schedule, a "
            "routine, a notice, a fee table -- is answered by that "
            "document, even when the student is part of it. The record "
            "tells you which of the document's rows are the student's; "
            "the document says what the rows are."
            # The register decides whose row a row is.  A schedule
            # document holds one row for every student of a programme, and
            # the model was quoting the other students' rows -- CHE101,
            # CSE109 -- as if they were the student's own.  The source
            # that joins the schedule against the register says which
            # rows are theirs, so the answer has to follow it.
            " Where a source marks a row as the student's own, that row is "
            "the one to answer with. A row that a source says is NOT on "
            "the student's register belongs to another student: never "
            "give it as the student's own, and when the student asks only "
            "for their own rows, leave those rows out and say which rows "
            "are theirs. Give the row as the document writes it -- the "
            "course code, the section, the date, the time and the room -- "
            "rather than one column of it."
        )

    # The external sources.  A source labelled E is somebody else's page
    # from the open web -- not the university's own words -- and the
    # answer has to say so when it uses one.  Without this the model
    # quotes a blog and the student reads it as the university.
    external_labels = [label for label, _ in sources if label.upper().startswith("E")]
    external_note = ""
    if external_labels:
        listed = ", ".join(f"[{label}]" for label in external_labels)
        external_note = (
            f" Some sources are labelled {listed}: these come from the open "
            "web, not from the university's own documents. When they answer "
            "the question, answer from them and say plainly that the answer "
            "comes from an external source, with its URL. Never present an "
            "external source as the university's own statement, and never "
            "refuse the question on the grounds that the university does "
            "not publish it -- the whole point of these sources is that "
            "they are somebody else's answer to a question about the "
            "world outside the university."
        )

    # A question with two parts on one line.  "What are my CGPA and my
    # attendance?" is two questions, and they have two answers -- and
    # only one of them may be in the record.  The model refuses the whole
    # line when it cannot answer every part of it, and the half it could
    # have answered is thrown away.
    #
    # The note is added **only** when the question really has parts.  The
    # prompt for a single question stays byte-for-byte what it was, so
    # the measured behaviour of the single-question assistant does not
    # move.
    multi_part_note = ""
    if multi_part:
        multi_part_note = (
            " The question asks more than one thing. Answer every part the "
            "SOURCES answer, and take the parts one at a time: the CGPA "
            "part and the attendance part are two different questions and "
            "one of them may be answerable when the other is not. For a "
            "part the SOURCES do not answer, say in one line that it is "
            "not in the sources, and then answer the rest. Never refuse "
            "the whole question because one part is missing -- the other "
            "part is still answerable and the student asked for it too."
        )

    # With a personal source present the example label is the real one:
    # a model told to cite "[S1]" cited [S1] -- a label that was never
    # offered -- and the student's own record was reported as unsupported.
    first_label = sources[0][0] if sources else "S1"
    citing = (
        f"citing each one by the label in its brackets, such as [{first_label}]"
        if personal_labels
        else "citing them as [S1], [S2] and so on"
    )

    # The heading the university filed a passage under.  When the
    # retrieval finds a passage whose own heading is about the
    # question, that passage is the one the university meant, and the
    # model is told so: "What are the admission requirements for CSE?"
    # was answered out of a careers page headed "Requirements" -- a page
    # of job advertisements that mentioned CSE -- while the passage
    # filed under "Required Documents at Time of Admission" was in
    # front of it.
    #
    # The hint says where to start.  It does not say what the answer
    # is, and it is added only when the retrieval found such a passage.
    heading_note = ""
    if heading_hint:
        heading_note = (
            f" The source {heading_hint} is filed under a heading that "
            "matches the question. Start from that source: the other "
            "sources may share a word with the question and be about "
            "something else entirely."
        )
    # The day it is.  "Which exam is next?" cannot be answered without
    # it: the schedules say "4 January 27" and "18 January 27", and which of
    # them is still to come is a comparison against the day.  The model
    # was given the schedules and no date, and it answered with the one
    # date it could see -- or with none at all.
    #
    # It is given only when the question asks about *when*, so that
    # every other question's prompt stays byte for byte what it was.
    today_note = ""
    if today:
        today_note = (
            f" Today is {today}. When the question asks which of several "
            "things comes next, or which one is still to come, compare the "
            "dates in the sources with today's date and answer with the one "
            "that has not happened yet."
        )

    return (
        "SOURCES:\n"
        f"{source_block}\n"
        "END SOURCES\n\n"
        "QUESTION:\n"
        f"{question.strip()}\n"
        "END QUESTION"
        f"{conversation_block}"
        "\n\n"
        "INSTRUCTIONS:\n"
        f"Answer the question using only the SOURCES above, {citing}. If the SOURCES do not answer it, say so instead of "
        "answering from memory.\n"
        f"{personal_note}{external_note}{multi_part_note}{heading_note}{today_note}"
        "Each source names the document it was taken from on its first "
        "line, and then gives the passage itself. If the question asks for "
        "a named document -- a routine, a notice, a schedule, a form -- the "
        "source whose title is that document is the one to answer from, even "
        "when the question is a phrase rather than a question.\n"
        "Answer directly: name what is being asked about and give the fact. "
        "When the source lists several things -- a fee schedule, a set of "
        "programmes, a table -- say which label each value belongs to, so a "
        "reader can tell one row from another.\n"
        # The counter-question.  The student asked a question; a question
        # back is not an answer, and the passages in front of the model
        # held what was needed.
        "Answer the question that was asked. Do not ask the student which of "
        "several things they meant: when the sources hold more than one, give "
        "them all, each with its label; when they hold one, give it. If a "
        "choice is genuinely needed, answer with the reading that matches the "
        "question first and say in one line what else there is.\n"
        "Be the same throughout the answer: the same units and the same "
        "separators for the same kind of figure, the same order for the same "
        "list, and the same labels for the same columns -- so that a reader "
        "can compare two rows of the answer with each other. Do not give the "
        "same fact in two shapes, and do not give a number in one place and "
        "its rounded form in another.\n"
        "Choose the shape that fits what was asked. A single fact is a "
        "sentence. Several facts of the same kind are a list. A source with "
        "rows and columns -- a fee table, a credit distribution, a "
        "timetable -- is a markdown table with the headings the source "
        "itself uses, and one row per line of the source. A procedure is "
        "numbered steps in the order the source gives them. Write each row "
        "once: if the sources repeat a row, keep one copy of it.\n"
        "Copy every figure exactly as the source writes it -- the same digits, "
        "the same separators, the same units -- and keep it beside the label "
        "the source gave it, so that a line like 'Per Credit Fee: X' stays "
        "'Per Credit Fee: X' rather than becoming 'the fee is X'. Never round "
        "a number and never recompute one."
    )


def build_no_evidence_prompt(question: str) -> str:
    """The prompt used when retrieval found nothing at all."""

    return (
        "SOURCES:\n(none)\n"
        "END SOURCES\n\n"
        "QUESTION:\n"
        f"{question.strip()}\n"
        "END QUESTION\n\n"
        "INSTRUCTIONS:\n"
        "There are no sources to answer from. Tell the student that the "
        "documents you have do not cover this, and point them to the office "
        "that would know."
    )
