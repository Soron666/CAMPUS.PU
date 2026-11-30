"""Update the reproduction commands and the "what is missing" section.

Both edits are exact text replacements, done in one place so the report
keeps one line-ending convention.

Historical note: this script patches ``docs/BUILD_REPORT.md``, the build
report written for the original local-model (Ollama) version of the
project.  The commands it writes -- ``--llm ollama`` with
``CAMPUS_PU_LLM_MODEL=gemma3:1b`` -- are the ones that were actually run
at that time, so they are kept verbatim: the report is a record of what
happened, and rewriting it would misstate the project's history.  The
local model is gone from the running code (the provider set is now
``auto|gemini|extractive``), so do not re-run this script against the
current tree expecting the commands it writes to still work; use
``python -m campus_pu --llm extractive eval`` or ``--llm gemini`` instead.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPORT = Path("docs/BUILD_REPORT.md")

REPLACEMENTS = [
    (
        "python run_tests.py                                 # 205 tests",
        "python run_tests.py                                 # 231 tests",
    ),
    (
        """CAMPUS_PU_LLM_MODEL=gemma3:1b python -m campus_pu --llm ollama eval \\
    --start 0 --limit 40 --workers 1 --output reports/v5-chunk-1.json
python scripts/merge_evals.py reports/v5-eval-gemma3-1b.json reports/v5-chunk-*.json
python scripts/rescore_eval.py reports/v5-eval-gemma3-1b.json  # re-score without re-running
python scripts/summarise_eval.py reports/v5-eval-gemma3-1b.json
python scripts/smoke_test.py                        # the service, end to end""",
        """CAMPUS_PU_LLM_MODEL=gemma3:1b python -m campus_pu --llm ollama eval \\
    --start 0 --limit 40 --workers 1 --output reports/v6-chunk-1.json
python scripts/merge_evals.py reports/v6-eval-gemma3-1b.json reports/v6-chunk-*.json
python scripts/rescore_eval.py reports/v6-eval-gemma3-1b.json  # re-score without re-running
python scripts/summarise_eval.py reports/v6-eval-gemma3-1b.json
python scripts/smoke_test.py                        # the service, end to end

# the floor -- deterministic, so it takes seconds and it is not a sample
python -m campus_pu --llm extractive eval --output reports/v6-eval-extractive.json

# the measurements behind this report
python diagnostics/chunk_coverage.py               # the chunker loses no text
python diagnostics/compare_extraction.py           # the furniture rule removes only menus
python diagnostics/calibrate_gate.py               # the gate's thresholds, measured
python diagnostics/verify_teach_loop.py           # the teaching loop, end to end
python diagnostics/ui_check.py http://127.0.0.1:8077   # the interface, in a browser
python diagnostics/verify_bundle.py                # the packaged zip, from a clean extraction""",
    ),
    (
        """**The fallback's specificity cutoff needs recalibrating.** The
extractive provider will only quote a sentence that contains a term
appearing in at most one of the retrieved passages. That cutoff was
calibrated against the passage statistics of the *old* corpus, and the
corpus repair changed those statistics: the same query term now
appears in more of the retrieved passages, so more sentences fail the
test and the floor answers fewer questions (§4.2). Recalibrating it is
real work — the cutoff has to be chosen against the new statistics, not
carried over — and it has not been done.""",
        """**The fallback quotes, it does not paraphrase.** The extractive
provider chooses a sentence from the corpus and quotes it. That is what
makes it the floor: it cannot invent, and it cannot explain. It is not a
product, and the report never claims it is.

**The refusal gate's thresholds are measured, not derived.** They were
recalibrated against this corpus (§5.35) and they are better than the
previous ones on both counts, but they are still two numbers fitted to
one corpus of 84 documents. A different corpus needs a different pair,
and `diagnostics/calibrate_gate.py` is the script that finds them.""",
    ),
]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raw = REPORT.read_bytes().decode("utf-8")
    # The file uses CRLF; the replacements are written with LF and the
    # file is converted back at the end.
    text = raw.replace("\r\n", "\n")
    missing = []
    for old, new in REPLACEMENTS:
        old = old.replace("\r\n", "\n")
        new = new.replace("\r\n", "\n")
        if old not in text:
            missing.append(old[:70].replace("\n", " "))
            continue
        text = text.replace(old, new)
    REPORT.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    data = REPORT.read_bytes()
    crlf = data.count(b"\r\n")
    print(f"done; CRLF {crlf}, bare LF {data.count(chr(10).encode()) - crlf}")
    for item in missing:
        print(f"not found: {item}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
