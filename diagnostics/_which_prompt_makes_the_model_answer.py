"""Which shape of prompt makes the model answer instead of copying?

The Pathao question was answered with the classroom passage copied out
verbatim.  The passage held the answer -- the teacher's syllabus post
lists the Pathao topics -- but the model reproduced the passage instead
of writing the answer.

This tries several shapes of the same evidence against the same model
and prints what each one answered, so the choice is made on evidence
and not on a hunch:

  V0  the prompt as it is today
  V1  the same passages, with the instruction not to reproduce a passage
  V2  the passages split -- the coursework on its own, each post on its own
  V3  both

The classroom is read from the **kept copy**, not live: a second
process pulling the live classroom at the same time as the service
makes the reading fail, and a failed reading is not evidence.

Run it with the live virtual environment, the same one the service uses:

    "C:\\Users\\Rasel-HR\\Desktop\\CAMPUS.PU (7)\\CAMPUS.PU\\.venv\\Scripts\\python.exe" ^
        diagnostics\\_which_prompt_makes_the_model_answer.py
"""

from __future__ import annotations

import pathlib
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

from campus_pu import llm_settings  # noqa: E402
from campus_pu.api.accounts import Accounts  # noqa: E402
from campus_pu.config import Settings  # noqa: E402
from campus_pu.llm import build_provider  # noqa: E402
from campus_pu.llm.prompts import build_grounded_prompt  # noqa: E402
from campus_pu import personal as personal_layer  # noqa: E402

STUDENT = "241337037@student.presidency.edu.bd"
QUESTION = (
    "What do I need to include in the Assignment on Pathao's Web "
    "Technologies for 263 CSE403.17 Internet and Web Technologies?"
)

#: The extra rule that V1 and V3 carry.
NO_COPYING = (
    "\n\nDo not reproduce a passage. A passage that lists many things -- "
    "several assignments, several posts -- is not the answer: pick the "
    "parts of it that answer the question and write the answer. If the "
    "thing asked about has no description of its own, say that in one "
    "line and then give what the source does say about it."
)

#: A note about the coursework sources.
COURSEWORK_NOTE = (
    "\n\nSome sources are the student's **coursework**: their assignments, "
    "their materials, and what their teachers posted in the course. A "
    "question about what an assignment asks for, or what to include in "
    "it, is answered from those. The teacher's posts often say what the "
    "work is about -- a post that lists the topics of a course's exam "
    "tells the student what the work on that topic is. If the work "
    "itself carries no description, say that in one line and then give "
    "what the teacher's post says about it; do not decline the whole "
    "question because that one line is missing."
)

#: The system prompt the service sends today.
SYSTEM = (
    "You are CAMPUS.PU, an assistant for students of the Department of "
    "Computer Science and Engineering, Presidency University, Bangladesh.\n\n"
    "Rules:\n"
    "1. Answer ONLY from the SOURCES given to you. Never use outside "
    "knowledge.\n"
    "2. Cite every claim with the source label, like [S1] or [S2]. One "
    "label per fact.\n"
    "3. If the sources do not contain the answer, say exactly: \"I could "
    "not find that in the Presidency University documents I have.\" Then "
    "suggest which office the student should contact. Do not guess. Do not "
    "estimate.\n"
    "4. Never invent a course code, credit, date, fee, mark, teacher "
    "name, room number or URL. And never change one: copy a figure "
    "exactly as the source writes it -- the same digits, the same "
    "separators, the same units.\n"
    "5. If two sources disagree, say that they disagree and cite both.\n"
    "6. Answer in the same language as the question (English or Bangla).\n"
    "7. Lead with the answer. The first line must be the answer itself, "
    "not a preamble and not a restatement of the question.\n"
    "8. The sources may hold the answer under a different name, or in a "
    "different shape, than the question asked for. Answer it anyway. A "
    "list of the documents needed IS the answer to a question about the "
    "admission requirements. A per-credit fee and a total fee ARE the "
    "answer to a question about the fee. A date, a time and a room ARE "
    "the answer to a question about the schedule. Give what the source "
    "says, in the source's own words, and where the source does not give "
    "exactly what was asked, say that in one line. Decline only when the "
    "sources are about a different subject altogether.\n\n"
    "Shape the answer to fit the question:\n"
    "- A single fact: one sentence, with its citation.\n"
    "- Several facts of the same kind: a short list, one item per line.\n"
    "- A schedule, a fee table, a credit distribution, or anything with "
    "rows and columns: a markdown table, with the real column headings "
    "the source uses.\n"
    "- A procedure or a set of steps: numbered steps, in the order the "
    "source gives them.\n"
    "- A comparison between two or more things: a short paragraph for "
    "each, or a table with one row per thing.\n\n"
    "Do not repeat the same row twice. Do not add a row the source does "
    "not have. Do not leave a cell empty -- say \"not given\" instead.\n\n"
    "If the sources are only partially relevant, answer the part they "
    "support and say which part is missing."
)


def the_record(settings) -> list[tuple[str, str, str]]:
    """The student's own passages, with the classroom read until it works.

    The live classroom read fails now and then, and a failed reading is
    not evidence -- so it is tried again until it holds the coursework.
    """

    accounts = Accounts(settings, {})
    user = accounts.store.get_user_by_email(STUDENT)
    resolver = accounts.resolver(user)

    original = personal_layer.PersonalResolver._live_record

    def live_record(self, key):
        for _attempt in range(6):
            record = original(self, key)
            if key != "classroom" or (record or {}).get("courses"):
                return record
            time.sleep(1.5)
        return record

    personal_layer.PersonalResolver._live_record = live_record
    try:
        context = resolver.collect(QUESTION, [])
    finally:
        personal_layer.PersonalResolver._live_record = original
    return [(source.label, source.title, source.text) for source in context.sources]


def split_passages(passages: list[tuple[str, str, str]]) -> list[tuple[str, str]]:
    """The classroom passage split into the coursework and each post."""

    out: list[tuple[str, str]] = []
    for label, title, text in passages:
        if title != "Your Google Classroom":
            out.append((label, text))
            continue
        head, _, rest = text.partition("\n")
        coursework: list[str] = [head]
        posts: list[str] = []
        current: list[str] = []
        for line in rest.split("\n"):
            if line.startswith("Post:"):
                if current:
                    posts.append("\n".join(current))
                current = [line]
            elif current:
                current.append(line)
            else:
                coursework.append(line)
        if current:
            posts.append("\n".join(current))
        out.append((label, "\n".join(coursework)))
        for index, post in enumerate(posts, start=1):
            out.append((f"{label}.{index}", post))
    return out


def narrow_passages(passages: list[tuple[str, str, str]]) -> list[tuple[str, str]]:
    """The classroom passage narrowed to the work the question names.

    The question names a course and a piece of work in it.  The passage
    keeps the course, the work, and the posts that mention the work --
    and leaves out everything else: the other courses, the other work,
    the other posts.
    """

    out: list[tuple[str, str]] = []
    for label, title, text in passages:
        if title != "Your Google Classroom":
            out.append((label, text))
            continue
        head, _, rest = text.partition("\n")
        lines = rest.split("\n")
        courses: list[list[str]] = []
        current: list[str] = []
        for line in lines:
            if line.startswith("Course: "):
                if current:
                    courses.append(current)
                current = [line]
            else:
                current.append(line)
        if current:
            courses.append(current)

        asked = {
            word.strip(".,?!:;\"'()[]")
            for word in QUESTION.lower().replace("'", "'").split()
        }
        asked = {word for word in asked if len(word) > 2}

        def mentions(text: str) -> bool:
            lowered = text.lower()
            return any(word in lowered for word in ("pathao",))

        kept: list[str] = []
        for course in courses:
            name = course[0]
            if not ("cse403" in name.lower() or "263" in name.lower()):
                continue
            kept.append(name)
            works: list[str] = []
            posts: list[list[str]] = []
            current_post: list[str] = []
            for line in course[1:]:
                if line.startswith("Post:"):
                    if current_post:
                        posts.append(current_post)
                    current_post = [line]
                elif current_post:
                    current_post.append(line)
                else:
                    works.append(line)
            if current_post:
                posts.append(current_post)
            for work in works:
                if mentions(work) or "assignment" in work.lower():
                    kept.append(work)
            for post in posts:
                if mentions("\n".join(post)):
                    kept.extend(post)
        out.append((label, "\n".join([head] + kept)))
    return out


def main() -> int:
    settings = Settings.from_env()
    # The saved key has to be put in use before the provider is built,
    # or the provider is the offline one and every answer is a quote.
    llm_settings.apply(settings)
    provider = build_provider(settings)
    passages = the_record(settings)

    print("== the provider ==")
    print("provider:", type(provider).__name__, "| model:", getattr(provider, "model", ""))
    print()
    print("== the passages as they are today ==")
    for label, title, text in passages:
        print(f" - {label} | {title} | {len(text)} chars")
    print()

    base = [(label, text) for label, _title, text in passages]
    split = split_passages(passages)
    narrow = narrow_passages(passages)

    print("== the narrowed classroom passage, in full ==")
    for label, text in narrow:
        if "Classroom" in text[:60]:
            print(text)
    print()
    for label, text in base:
        if label == "P5" or "Classroom" in text[:60]:
            print(text)
    print()

    variants = {
        "V0 the prompt as it is today": (base, SYSTEM),
        "V1 with the rule against copying": (base, SYSTEM + NO_COPYING),
        "V2 the passages split": (split, SYSTEM),
        "V3 both": (split, SYSTEM + NO_COPYING),
        "V4 the passage narrowed to the work": (narrow, SYSTEM),
        "V5 narrowed, with the rule": (narrow, SYSTEM + NO_COPYING),
        "V6 with the note about the coursework": (base, SYSTEM + COURSEWORK_NOTE),
        "V7 narrowed, with the coursework note": (
            narrow,
            SYSTEM + COURSEWORK_NOTE,
        ),
        "V8 narrowed, with both notes": (
            narrow,
            SYSTEM + COURSEWORK_NOTE + NO_COPYING,
        ),
    }

    for name, (sources, system_text) in variants.items():
        print("=" * 72)
        print("##", name)
        print("=" * 72)
        prompt = build_grounded_prompt(QUESTION, sources)
        result = provider.generate(
            prompt, system=system_text, temperature=0.2, max_tokens=1200
        )
        print("ok:", result.ok, "| provider:", result.provider, "| model:", result.model)
        if result.error:
            print("error:", result.error[:300])
        print(result.text[:2200])
        print()

    # -- where the note goes ------------------------------------------------
    #
    # The note in the **system** prompt worked (V6).  The note in the
    # **user** prompt -- the one beside the sources -- is where the
    # house keeps the other notes about the sources, so it is measured
    # too, and so is both together.
    print("=" * 72)
    print("## V9 the note in the user prompt, beside the sources")
    print("=" * 72)
    prompt = build_grounded_prompt(QUESTION, base) + "\n" + COURSEWORK_NOTE
    result = provider.generate(
        prompt, system=SYSTEM, temperature=0.2, max_tokens=1200
    )
    print("ok:", result.ok, "| model:", result.model)
    print(result.text[:2200])
    print()

    print("=" * 72)
    print("## V10 the note in both prompts")
    print("=" * 72)
    prompt = build_grounded_prompt(QUESTION, base) + "\n" + COURSEWORK_NOTE
    result = provider.generate(
        prompt, system=SYSTEM + COURSEWORK_NOTE, temperature=0.2, max_tokens=1200
    )
    print("ok:", result.ok, "| model:", result.model)
    print(result.text[:2200])
    print()

    # -- and the same question three times, to see it is not a fluke -----
    for attempt in range(3):
        print("=" * 72)
        print(f"## V6 again, attempt {attempt + 1}")
        print("=" * 72)
        prompt = build_grounded_prompt(QUESTION, base)
        result = provider.generate(
            prompt, system=SYSTEM + COURSEWORK_NOTE, temperature=0.2, max_tokens=1200
        )
        print("ok:", result.ok, "| model:", result.model)
        print(result.text[:2200])
        print()

    # -- the other flash-lite models the key can use ----------------------
    from campus_pu.llm.http_providers import GeminiProvider, gemini_keys

    keys = gemini_keys()
    prompt = build_grounded_prompt(QUESTION, base)
    for model in ("gemini-3.1-flash-lite", "gemini-3.5-flash-lite"):
        print("=" * 72)
        print("## the same prompt, model", model)
        print("=" * 72)
        other = GeminiProvider(model=model, api_key=keys[0] if keys else "")
        result = other.generate(
            prompt, system=SYSTEM + COURSEWORK_NOTE, temperature=0.2, max_tokens=1200
        )
        print("ok:", result.ok, "| model:", result.model)
        if result.error:
            print("error:", result.error[:300])
        print(result.text[:2200])
        print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
