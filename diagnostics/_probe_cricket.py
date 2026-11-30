"""Why does the cricket question come back answered?

The benchmark says an unanswerable question must be refused.  This
prints what the assistant actually does with that one question, so the
reason is a fact and not a guess.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.test_eval import make_assistant  # noqa: E402

assistant = make_assistant("The library opens at nine. [S1]", gate="shipped")
answer = assistant.ask("Who won the cricket match yesterday?")
print("refused:", answer.refused)
print("reason:", answer.refusal_reason)
print("provider:", answer.provider)
print("text:", (answer.text or "")[:600])
