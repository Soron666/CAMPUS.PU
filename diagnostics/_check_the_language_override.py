"""What does the answerer do with a language it was told to use?

Prints the parts: the system prompt that is built, whether the
prepared answer carries the language, and whether the refusal follows
it.  It is a read of the code's own behaviour, not a guess.
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
sys.path.insert(0, str(ROOT))


def main() -> int:
    from campus_pu.grounding.answerer import GroundedAssistant, PreparedAnswer
    from campus_pu.retrieval.hybrid import SearchResult

    assistant = object.__new__(GroundedAssistant)
    prepared = PreparedAnswer(
        question="আমার পরবর্তী পরীক্ষা কবে?",
        search=SearchResult(query="x"),
        language="english",
    )
    print("the language on the prepared answer:", repr(prepared.language))
    prompt = assistant._system_prompt(prepared)
    print("the rule in the system prompt:")
    for line in prompt.splitlines():
        if line.strip().startswith("6."):
            print("   ", line.strip())
    print("the refusal is in Bangla:", assistant._answer_in_bangla(prepared))
    ordinary = PreparedAnswer(
        question="আমার পরবর্তী পরীক্ষা কবে?",
        search=SearchResult(query="x"),
    )
    prompt2 = assistant._system_prompt(ordinary)
    for line in prompt2.splitlines():
        if line.strip().startswith("6."):
            print("the ordinary rule: ", line.strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
