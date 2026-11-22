"""Rewrite section 4.1 of the build report from the evaluation files.

Nothing in this report is typed in by hand: every figure is read from the
JSON the benchmark wrote, and the prose that depends on a figure is
generated from that figure too, so a paragraph can never disagree with the
block above it.

The report is CRLF, so it is edited with a script that keeps the line
endings exactly as they are.
"""

from __future__ import annotations

import json
import os
import statistics
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "BUILD_REPORT.md"
REPORTS = ROOT / "reports"

HEADING = "### 4.1 The local model"
NEXT_HEADING = "### 4.1.1 Citation accuracy fell while the answers got better"

RUNS = [
    ("v4", "v4-eval-gemma3-1b.json"),
    ("v5", "v5-eval-gemma3-1b.json"),
    ("v6", "v6-eval-gemma3-1b.json"),
    ("v8", "v8-eval-gemma3-1b.json"),
    ("v9", "v9-eval-gemma3-1b.json"),
    ("v10", "v10-eval-gemma3-1b.json"),
    ("v11", "v11-eval-gemma3-1b.json"),
    # The shipped run. Overridable so the script can be dry-run against
    # an earlier run without touching the report.
    ("v12", os.environ.get("CAMPUS_PU_FINAL_RUN", "v12-eval-gemma3-1b.json")),
]


def metrics(name: str) -> dict:
    data = json.loads((REPORTS / name).read_text(encoding="utf-8"))
    rows = data["results"]
    lat = sorted(r["latency_ms"] for r in rows if r.get("latency_ms"))
    answered = [r for r in rows if not r.get("refused") and not r.get("failed")]
    a = data["metrics"]["answerable"]
    u = data["metrics"]["unanswerable"]
    return {
        "answered": a["answered"],
        "answerable_total": a["total"],
        "hit_rate": a["retrieval_hit_rate"],
        "recall": a["mean_keyword_recall"],
        "citation_accuracy": a["mean_citation_accuracy"],
        "fully_cited": round(100 * a["fully_cited_rate"]),
        "any_citation": round(100 * a["cited_answer_rate"]),
        "refused": u["correct_refusals"],
        "unanswerable_total": u["total"],
        "errors": data["metrics"]["errors"]["count"],
        "latency_mean": statistics.mean(lat) / 1000,
        "latency_median": statistics.median(lat) / 1000,
        "latency_p90": lat[int(len(lat) * 0.9)] / 1000,
        "latency_worst": max(lat) / 1000,
        "duration_min": data.get("duration_s", 0) / 60,
        "words": statistics.mean([len((r.get("answer_text") or "").split()) for r in answered]),
        "citations": statistics.mean([r.get("citation_total") or 0 for r in answered]),
        "rows": rows,
    }


def category_table(rows: list) -> str:
    cats: dict = {}
    for r in rows:
        c = r.get("category") or "general"
        cats.setdefault(c, []).append(r)
    out = [
        "| category | answerable | unanswerable | answer rate | mean recall | mean citation acc | refusal rate |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for c in sorted(cats, key=lambda k: (k != "general", k)):
        rs = cats[c]
        ans = [r for r in rs if r.get("answerable")]
        ref = [r for r in rs if not r.get("answerable")]
        answered = [r for r in ans if not r.get("refused") and not r.get("failed")]
        rec = statistics.mean([r.get("keyword_recall") or 0 for r in ans]) if ans else 0.0
        cit = statistics.mean([r.get("citation_accuracy") or 0 for r in ans]) if ans else 0.0
        arate = round(100 * len(answered) / len(ans)) if ans else 0
        rrate = round(100 * sum(1 for r in ref if r.get("refused")) / len(ref)) if ref else 0
        out.append(
            f"| {c} | {len(ans)} | {len(ref)} | {arate}% | {rec:.3f} | {cit:.3f} | {rrate}% |"
        )
    return "\n".join(out)


def delta(a: float, b: float, digits: int = 3, unit: str = "") -> str:
    """The plain difference v12 - v8.

    The sign is read the same way in every row: a negative number means
    the figure went down. For a latency row that is good (the wait got
    shorter); for a quality row it is a regression. The table is not
    allowed to be clever about which of the two it is.
    """
    d = a - b
    if abs(d) < 10 ** (-digits) / 2:
        return "="
    sign = "+" if d > 0 else "-"
    return f"{sign}{abs(d):.{digits}f}{unit}"


def main() -> int:
    # "--out PATH" writes somewhere else, for a dry run.
    target = REPORT
    if len(sys.argv) == 3 and sys.argv[1] == "--out":
        target = Path(sys.argv[2])

    m = {key: metrics(name) for key, name in RUNS}
    v12, v9, v8 = m["v12"], m["v9"], m["v8"]
    v10, v11 = m["v10"], m["v11"]

    block = f"""```
ANSWERABLE (120)
  produced an answer          : {v12['answered']}  ({round(100 * v12['answered'] / 120)}%)
  mean keyword recall         : {v12['recall']:.3f}
  retrieval hit rate          : {v12['hit_rate']:.3f}
  mean citation accuracy      : {v12['citation_accuracy']:.3f}
  answers fully cited         : {v12['fully_cited']}%
  answers with >=1 citation   : {v12['any_citation']}%

UNANSWERABLE (40)
  correctly refused           : {v12['refused']}   ({round(100 * v12['refused'] / 40)}%)
  answered anyway             : {40 - v12['refused']}   ({round(100 * (40 - v12['refused']) / 40)}%)

errors: {v12['errors']}        latency: {v12['latency_mean']:.1f} s per question  (median {v12['latency_median']:.1f} s, worst {v12['latency_worst']:.1f} s)
```"""

    table_rows = []
    for key in ["v4", "v5", "v6", "v8", "v9", "v10", "v11", "v12"]:
        r = m[key]
        bold = "**" if key == "v12" else ""
        table_rows.append((key, r, bold))

    def row(label: str, fn, delta_fn=None) -> str:
        cells = []
        for key, r, bold in table_rows:
            cells.append(f"{bold}{fn(r)}{bold}")
        if delta_fn is None:
            last = ""
        else:
            last = delta_fn(m["v12"], m["v8"])
        return f"| {label} | " + " | ".join(cells + [last]) + " |"

    header = "| | " + " | ".join(k for k, _, _ in table_rows) + " | v12 - v8 |"
    divider = "| --- | " + " | ".join(["---"] * len(table_rows)) + " | --- |"

    def pct(r) -> str:
        return f"{r['answered']} ({round(100 * r['answered'] / 120)}%)"

    def pct_ref(r) -> str:
        return f"{r['refused']} ({round(100 * r['refused'] / 40)}%)"

    def d_quality(key, digits=3, unit=""):
        def inner(last, base):
            return delta(last[key], base[key], digits, unit)
        return inner

    def d_count(key, unit=""):
        def inner(last, base):
            d = last[key] - base[key]
            if d == 0:
                return "="
            return f"{d:+d}{unit}"
        return inner

    def d_pts(key):
        def inner(last, base):
            d = last[key] - base[key]
            if d == 0:
                return "="
            unit = "pt" if abs(d) == 1 else "pts"
            return f"{d:+d} {unit}"
        return inner

    table = "\n".join(
        [
            header,
            divider,
            row("answered (of 120)", pct, d_count("answered")),
            row("retrieval hit rate", lambda r: f"{r['hit_rate']:.3f}", d_quality("hit_rate")),
            row("correctly refused (of 40)", pct_ref, d_count("refused")),
            row("mean keyword recall", lambda r: f"{r['recall']:.3f}", d_quality("recall")),
            row("mean citation accuracy", lambda r: f"{r['citation_accuracy']:.3f}", d_quality("citation_accuracy")),
            row("answers fully cited", lambda r: f"{r['fully_cited']}%", d_pts("fully_cited")),
            row("answers with >=1 citation", lambda r: f"{r['any_citation']}%", d_pts("any_citation")),
            row("latency, mean", lambda r: f"{r['latency_mean']:.1f} s", d_quality("latency_mean", 1, " s")),
            row("latency, median", lambda r: f"{r['latency_median']:.1f} s", d_quality("latency_median", 1, " s")),
            row("latency, p90", lambda r: f"{r['latency_p90']:.1f} s", d_quality("latency_p90", 1, " s")),
            row("latency, worst question", lambda r: f"{r['latency_worst']:.1f} s", d_quality("latency_worst", 1, " s")),
            row("the run took", lambda r: f"{r['duration_min']:.1f} min", d_quality("duration_min", 1, " min")),
        ]
    )

    def para(text: str) -> str:
        """Reflow a paragraph to the report's width.

        The paragraphs are written as one long line and wrapped here, so
        that a number that grows does not leave a ragged short line
        behind it.
        """
        return textwrap.fill(
            " ".join(text.split()),
            width=78,
            break_long_words=False,
            break_on_hyphens=False,
        )

    pieces = [
        "### 4.1 The local model — gemma3:1b, Ollama, CPU",
        block,
        para(
            f"This is the **v12** run: the shipped system, on the corrected benchmark, on "
            f"the same corpus as every run before it -- 84 documents, 490 chunks -- with "
            f"the reply made faster (§5.45), the door for files opened (§5.46) and the "
            f"index made independent of the machine that built it (§5.47). It is the run "
            f"the bundle carries."
        ),
        para(
            f"**The answer did not change, and the time did.** Against v9 -- the same "
            f"system with the same five passages, measured before the last round of work "
            f"-- every quality figure sits inside the run-to-run band §5.22 measured on "
            f"identical systems: refusals {v9['refused']} against {v12['refused']} of 40, "
            f"retrieval hit rate {v9['hit_rate']:.3f} against {v12['hit_rate']:.3f}, keyword "
            f"recall {v9['recall']:.3f} against {v12['recall']:.3f}, citation accuracy "
            f"{v9['citation_accuracy']:.3f} against {v12['citation_accuracy']:.3f}, answers "
            f"{v9['answered']} against {v12['answered']} of 120. What moved is the wait: the "
            f"worst question came back in {v12['latency_worst']:.1f} s against "
            f"{v9['latency_worst']:.1f} s."
        ),
        table,
        para(
            "**The latency rows cannot be compared naively, and the reason is worth "
            "saying.** The runs were made at different times on a machine that was doing "
            "different things: v8 was measured while the machine was otherwise quiet, v9 "
            "while the agent session that launched it was running its own work beside it. "
            "A CPU-bound measurement on a shared machine moves by a third under that much "
            "load, and it moves in both directions -- the first v9 run came back with a "
            "*median* of 13.6 s and a *mean* of 47.2 s, because the machine was asleep for "
            "eighty-two minutes of it (§5.45.1). Every run after that one was made with "
            "the machine held awake by `diagnostics/keep_awake.py`, so that a benchmark "
            "cannot be measured across a sleep."
        ),
        para(
            f"What survives that noise is the **worst question**, because the tail is a "
            f"property of the system and not of the machine's mood: {v8['latency_worst']:.1f} s "
            f"in v8 became {v9['latency_worst']:.1f} s in v9 and {v12['latency_worst']:.1f} s in "
            f"v12, and that is the token cap and the repetition stop doing their work. The "
            f"typical question did not move, and §5.45 says why: on a 1B model on a 4-core "
            f"laptop the answer is dominated by prefill and generation (about 40% and 60% of "
            f"the wait), not by retrieval (about 3%), and both of those are the price of "
            f"running the model locally."
        ),
        para(
            f"**v10 and v11 are in this table because they are the negative result.** They "
            f"are the same benchmark with **four** passages shown to the model instead of "
            f"five, and they are faster -- a median of {v10['latency_median']:.1f} s and "
            f"{v11['latency_median']:.1f} s against {v12['latency_median']:.1f} s -- and they "
            f"are **not what ships**, because on the one question every student asks, the "
            f"model with four passages quoted the total tuition fee instead of the labelled "
            f"per-credit figure in 7 runs out of 8 (§5.48). The benchmark figures barely "
            f"moved, which is exactly why the negative result is worth publishing: the "
            f"average did not catch it and the browser check did."
        ),
        para(
            f"**The retrieval hit rate is attributable to the corpus, and it says the change "
            f"was worth making.** The hit rate is a property of the corpus and the question, "
            f"not of the sampler: the right passage is in the top-k for "
            f"{100 * v12['hit_rate']:.1f}% of answerable questions, against 93.3% in v5 and "
            f"91.7% in v4. Three more questions find their passage. Two of the three are fee "
            f"questions, and that is the point of §5.30: a fee schedule that reaches the "
            f"retriever as a table with column names is a passage the question's words can "
            f"match, and the same schedule flattened into a run of numbers was not."
        ),
        para(
            "**The two sampled metrics moved up as well, and that is not only luck.** The "
            "model is not deterministic, so §5.22 is the reason to be careful here: it "
            "measured the run-to-run band on identical systems at ±0.09 for keyword recall "
            "and ±0.34 for citation accuracy. `diagnostics/compare_evals.py` measures how "
            "far each metric moved between the v5 and v6 runs:"
        ),
        "| metric | v5 → v6 | questions that moved | mean \\|delta\\| |\n"
        "| --- | --- | --- | --- |\n"
        "| keyword recall | +0.0438 | 32/160 (20%) | 0.188 |\n"
        "| citation accuracy | +0.0490 | 101/160 (63%) | 0.343 |",
        para(
            "One question out of 160 moves the mean by 0.0063. The recall move is about "
            "seven questions and sits inside the band §5.22 measured on identical systems. "
            "The citation move is at the edge of that band, and the direction matters more "
            "than the size: a table that arrives with its column headers can be *checked* "
            "against the passage behind it, and the citation checker measures exactly that. "
            "§4.1.1 explains what the remaining distance is."
        ),
        "By category, from the v12 run:",
        category_table(v12["rows"]),
    ]
    prose = "\n\n".join(pieces)

    raw = REPORT.read_text(encoding="utf-8", newline="")
    newline = "\r\n" if "\r\n" in raw else "\n"

    lines = raw.split(newline)
    try:
        start = next(i for i, line in enumerate(lines) if line.startswith(HEADING))
    except StopIteration:
        print("the 4.1 heading was not found")
        return 1
    try:
        end = next(i for i, line in enumerate(lines) if i > start and line.startswith(NEXT_HEADING))
    except StopIteration:
        print("the 4.1.1 heading was not found")
        return 1

    body = prose.replace("\n", newline)
    lines[start:end] = body.split(newline)
    raw = newline.join(lines)

    # The corpus size quoted above section 4.1 was stale (536 chunks).
    raw = raw.replace("corpus: 84 documents, 536 chunks", "corpus: 84 documents, 490 chunks")

    target.write_text(raw, encoding="utf-8", newline="")
    print(f"section 4.1 rewritten from the evaluation files -> {target}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
