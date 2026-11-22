"""Prompts for the grounded answering stage.

The prompt is the first line of defence against hallucination.  Its job is
to make the model's task narrow: answer only from the passages in front of
it, cite them, and say so when they do not contain the answer.  It is
written for a 3B model, so every rule is short, numbered and concrete.
"""

from __future__ import annotations

SYSTEM_PROMPT = """You are CAMPUS.PU, an assistant for students of the Department of Computer Science and Engineering, Presidency University, Bangladesh.

Rules:
1. Answer ONLY from the SOURCES given to you. Never use outside knowledge.
2. Cite every claim with the source label, like [S1] or [S2]. One label per fact.
3. If the sources do not contain the answer, say exactly: "I could not find that in the Presidency University documents I have." Then suggest which office the student should contact. Do not guess. Do not estimate.
4. Never invent a course code, credit, date, fee, mark, teacher name, room number or URL.
5. If two sources disagree, say that they disagree and cite both.
6. Answer in the same language as the question (English or Bangla).
7. Be concise and factual. Use short paragraphs or a small list. No preamble, no restating the question.

If the sources are only partially relevant, answer the part they support and say which part is missing."""


REFUSAL_TEXT = (
    "I could not find that in the Presidency University documents I have.\n\n"
    "This assistant only answers from its own corpus of official documents, and "
    "it will not guess. For this kind of question, please contact the office "
    "that owns the information -- the Academic Office for registration, "
    "examination and course matters, the Controller's Office for fees and "
    "financial matters, or the Department of CSE office for course and lab "
    "matters."
)

PARTIAL_REFUSAL_TEXT = (
    "I could only find part of this in the Presidency University documents I have."
)


def build_grounded_prompt(
    question: str,
    sources: list[tuple[str, str]],
    conversation: str | None = None,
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
        "Answer the question using only the SOURCES above, citing them as [S1], "
        "[S2] and so on. If the SOURCES do not answer it, say so instead of "
        "answering from memory.\n"
        "Answer directly: name what is being asked about, give the fact, and "
        "when the source lists several things -- a fee schedule, a set of "
        "programmes, a table -- say which label each value belongs to, so a "
        "reader can tell one row from another. Keep it to a sentence or two, "
        "or a short table when there are several rows. Write each row once: "
        "if the sources repeat a row, keep one copy of it.\n"
        "Copy every figure exactly as the source writes it -- the same digits, "
        "the same separators, the same units -- and keep it beside the label "
        "the source gave it, so that a line like 'Per Credit Fee: X' stays "
        "'Per Credit Fee: X' rather than becoming 'the fee is X'. Never round "
        "a number and never recompute one."
        f"{personal_note}"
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
