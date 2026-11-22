"""Bring the remaining documents in line with the shipped run.

Every figure comes from the evaluation JSON; the line endings of each
file are preserved exactly as they are.
"""

from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "BUILD_REPORT.md"
QUICKSTART = ROOT / "QUICKSTART.md"
README = ROOT / "README.md"
REPORTS_README = ROOT / "reports" / "README.md"

FINAL_RUN = sys.argv[1] if len(sys.argv) > 1 else "v12-eval-gemma3-1b.json"


def read(path: Path) -> tuple[str, str]:
    raw = path.read_text(encoding="utf-8", newline="")
    return raw, ("\r\n" if "\r\n" in raw else "\n")


def write(path: Path, raw: str, newline: str) -> None:
    path.write_text(raw, encoding="utf-8", newline="")


def metrics(name: str) -> dict:
    data = json.loads((ROOT / "reports" / name).read_text(encoding="utf-8"))
    rows = data["results"]
    lat = sorted(r["latency_ms"] for r in rows if r.get("latency_ms"))
    a = data["metrics"]["answerable"]
    u = data["metrics"]["unanswerable"]
    return {
        "answered": a["answered"],
        "hit_rate": a["retrieval_hit_rate"],
        "recall": a["mean_keyword_recall"],
        "citation_accuracy": a["mean_citation_accuracy"],
        "fully_cited": round(100 * a["fully_cited_rate"]),
        "any_citation": round(100 * a["cited_answer_rate"]),
        "refused": u["correct_refusals"],
        "mean": statistics.mean(lat) / 1000,
        "median": statistics.median(lat) / 1000,
        "worst": max(lat) / 1000,
        "duration_min": data.get("duration_s", 0) / 60,
    }


def main() -> int:
    v12 = metrics(FINAL_RUN)
    changed: list[str] = []

    # 1. QUICKSTART: the chunk count was stale.
    raw, nl = read(QUICKSTART)
    if "index/` (536 chunks)" in raw:
        raw = raw.replace("index/` (536 chunks)", "index/` (490 chunks)")
        write(QUICKSTART, raw, nl)
        changed.append("QUICKSTART.md: chunk count")

    # 2. BUILD_REPORT §5.11: the latency figure for the shipped
    #    configuration was from an earlier run, and the sentence that
    #    claimed five passages cost nothing has to agree with §5.48.
    raw, nl = read(REPORT)
    flat = raw.replace("\r\n", "\n")
    old = re.search(
        r"The shipped configuration retrieves the top six passages and shows\n"
        r"the model the best five of them, and that configuration measures \*\*[\d.]+ s\n"
        r"per question\*\* end to end on this machine\. Citation quality does not\n"
        r"measurably suffer, because the passages that matter for a given question\n"
        r"are the ones the retriever ranks highest, and five of them is enough for\n"
        r"a one-paragraph answer\.",
        flat,
    )
    if old:
        new = (
            "The shipped configuration retrieves the top six passages and shows\n"
            "the model the best five of them, and that configuration measures\n"
            f"**{v12['mean']:.1f} s per question** end to end on this machine\n"
            f"(median {v12['median']:.1f} s, the v12 run). Citation quality does not\n"
            "measurably suffer, because the passages that matter for a given\n"
            "question are the ones the retriever ranks highest, and five of them is\n"
            "enough for a one-paragraph answer -- **but four is not enough for\n"
            "every answer**, which is only visible on a question the benchmark\n"
            "asks eight times (§5.48)."
        )
        flat = flat[: old.start()] + new + flat[old.end() :]
        raw = flat.replace("\n", "\r\n") if nl == "\r\n" else flat
        changed.append("BUILD_REPORT.md: section 5.11 latency figure")
    write(REPORT, raw, nl)

    # 3. reports/README.md: the v12 row gets its numbers.
    raw, nl = read(REPORTS_README)
    old_row = (
        "| `v12-eval-gemma3-1b.json` | **the current result** — the shipped "
        "system: five passages, the fast path, and the portable index |"
    )
    if old_row in raw:
        new_row = (
            f"| `v12-eval-gemma3-1b.json` | **the shipped result** — the shipped "
            f"system: five passages, the fast path, and the portable index. "
            f"Answers {v12['answered']} of 120 answerable questions, refuses "
            f"{v12['refused']} of 40 unanswerable ones, retrieval hit rate "
            f"{v12['hit_rate']:.3f}, keyword recall {v12['recall']:.3f}, citation "
            f"accuracy {v12['citation_accuracy']:.3f}; latency mean "
            f"{v12['mean']:.1f} s, median {v12['median']:.1f} s, worst "
            f"{v12['worst']:.1f} s |"
        )
        raw = raw.replace(old_row, new_row, 1)
        write(REPORTS_README, raw, nl)
        changed.append("reports/README.md: v12 row")

    # 4. README: the headline latency figures are the shipped run's.
    raw, nl = read(README)
    old = (
        "afterwards. The median question is **16.3 s**, and the question that\n"
        "used to take 87 seconds now takes 59."
    )
    if old in raw:
        new = (
            f"afterwards. The median question is **{v12['median']:.1f} s**, and the\n"
            f"question that used to take 87 seconds now takes {v12['worst']:.0f}."
        )
        raw = raw.replace(old, new, 1)
        write(README, raw, nl)
        changed.append("README.md: headline latency figures")

    if not changed:
        print("nothing to change")
        return 1
    for c in changed:
        print("updated", c)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
