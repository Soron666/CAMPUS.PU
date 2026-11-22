# Evaluation reports

Two evaluations of the same benchmark, before and after the benchmark and
metric audit described in `docs/BUILD_REPORT.md` §3.1 and §5.12.

## Before the audit

| file | what it is |
|---|---|
| `eval-gemma3-1b.json` | the full 160-question run with `gemma3:1b`, scored with the defective benchmark and the old metrics |
| `eval-extractive.json` | the extractive baseline on the same defective set |
| `chunk-1.json` … `chunk-4.json` | the four slices the model run was made in |

These are kept because the report quotes their numbers in §4.6, and a
comparison is only meaningful if the "before" is still on disk.

## After the audit

| file | what it is |
|---|---|
| `v3-eval-gemma3-1b.json` | the 160-question run on the corrected benchmark with the corrected metrics |
| `v3-eval-extractive.json` | the extractive baseline on the corrected benchmark |
| `v3-chunk-1.json` … `v3-chunk-4.json` | the four slices of the model run |
| `v3-bangla.json` | the five Bangla questions, re-run after the dense-channel fix (§5.15); merged in ahead of the other slices so its results win |

## After the repetition cut

| file | what it is |
|---|---|
| `v4-eval-gemma3-1b.json` | **the current result** — the same benchmark, on the shipped system, which now cuts a degenerate repetition out of a generated answer (§5.21) |
| `v4-eval-extractive.json` | the extractive baseline on the same system; unchanged, because the extractive provider does not repeat itself |
| `v4-chunk-1.json` … `v4-chunk-4.json` | the four slices of the model run |

The v3 files are kept because §4.6 quotes their numbers, and a
comparison is only meaningful if the "before" is still on disk.

## After the corpus was repaired

| file | what it is |
|---|---|
| `v5-eval-gemma3-1b.json` | the same benchmark, on the shipped system, after the chunker stopped deleting a third of the corpus (§5.23), the duplicate pages were indexed once (§5.25) and the office formats were made readable (§5.26) |
| `v5-eval-extractive.json` | the floor: the same benchmark with no generation model at all, which is the only part of the system that is completely deterministic |
| `v5-chunk-1.json` … `v5-chunk-4.json` | the four slices of the model run |

The corpus is materially different in this run: 84 documents and 536
chunks, against 88 documents and 253 chunks before. The comparison
against v4 is therefore **not** a measurement of one change — the
retrieval surface more than doubled, so the retrieval numbers moved for
a structural reason and not only because the model sampled differently.
§5.22 still applies to the generation figures: they are a sample, and
the run-to-run band is wider than most of the differences.

## After the tables and the menus were read properly

| file | what it is |
|---|---|
| `v6-eval-gemma3-1b.json` | the run before the personal layer was added — the same benchmark, on the shipped system, after the tables are read as tables (§5.30), the site's menus and sidebars are skipped (§5.31), the refusal gate is recalibrated against this corpus (§5.35) and the fallback's specific-term rule is fixed (§5.36) |
| `v6-eval-gemma3-1b-rawgate.json` | the same run with the *old* gate thresholds, kept because it isolates the effect of the corpus change on the gate: the answer rate rose and the refusal rate fell, which is how the recalibration was found (§5.35) |
| `v6-eval-extractive.json` | the floor on the same system |
| `v6-chunk-1.json` … `v6-chunk-4.json` | the four slices of the model run |

The corpus is materially different again: 84 documents and 490 chunks,
with 4.2% less text because what was removed was navigation. The
comparison against v5 is therefore **not** a measurement of one change
either — the passages the model is given are different, because a table
now arrives with its labels instead of as a run of numbers. The
retrieval numbers moved for a structural reason; the generation numbers
are still a sample (§5.22).

## After the personal layer was added

| file | what it is |
|---|---|
| `v8-eval-gemma3-1b.json` | **the current result** — the same benchmark, on the same corpus as v6 (84 documents, 490 chunks), after the prompt began asking for a figure to be copied exactly and kept beside its label, and after the personal layer was added (§5.37 to §5.44) |
| `v7-eval-contaminated-corpus.json` | **not a result.** A run measured against a corpus of 86 documents, because two browser checks had crashed before their own cleanup and left the material they taught the assistant in the corpus. Its refusal rate looks like a large effect and is nothing of the kind. It is kept under this name so that the episode is on the record rather than repeated |

The v8 comparison against v6 is a comparison of one change, because the
corpus is the same one. The honest reading of it is that it is a wash:
recall moved from 0.650 to 0.662 and citation accuracy from 0.713 to
0.731, and both moves are far inside the run-to-run band measured on
identical systems (§5.22). What the prompt change did was make the
instruction unambiguous, not move the system.

The v7 file is worth reading precisely because it is a trap. Two extra
documents in the corpus made more unanswerable questions find
something, and the refusal rate fell from 70% to 55% — which looks
exactly like a recalibration and is nothing of the kind. The browser
check now clears its own leftovers before it runs as well as after it.

## After the reply was made faster

| file | what it is |
|---|---|
| `v9-eval-gemma3-1b.json` | the same benchmark, on the same corpus (84 documents, 490 chunks), after the reply was made faster (§5.45): the model kept in memory between questions, the answer-token cap at 400, and a loop stopped while it is being produced rather than after. **Five** passages were shown to the model |
| `v10-eval-gemma3-1b.json` | **not the shipped configuration.** The same run with **four** passages (§5.48) — a speed experiment that was measured and rejected |
| `v11-eval-gemma3-1b.json` | the four-passage configuration measured again, after the index was made independent of the machine that built it (§5.47). It agrees with v10 on everything that says whether an answer is *right*: refusals 27 of 40 in both, hit rate 0.958 in both, keyword recall 0.608 in both, citation accuracy 0.719 and 0.729 |
| `v12-eval-gemma3-1b.json` | **the shipped result** — the shipped system: five passages, the fast path, and the portable index. Answers 109 of 120 answerable questions, refuses 27 of 40 unanswerable ones, retrieval hit rate 0.958, keyword recall 0.675, citation accuracy 0.700; latency mean 17.3 s, median 17.1 s, worst 56.4 s |
| `v9-eval-machine-slept.json` | **not a result.** The first v9 run, in which the machine went to sleep for 82 minutes in the middle of the benchmark. One question came back with an 87-minute latency and a short, perfectly normal answer, and the Windows event log says why: the system entered Modern Standby at 15:48 and did not come back until 17:10. The run is kept under this name so that the episode is on the record rather than repeated |

The four-passage run is kept because it is the most useful negative
result in this table.  Over the benchmark it looked harmless — one
more refusal, one less answered question, a citation accuracy inside
the noise — and it was **29% faster**.  It was rejected because of the
one question every student asks: with four passages the model quoted
the *total* tuition fee in 7 runs out of 8 and the labelled per-credit
figure in none; with five passages it quoted the labelled per-credit
figure in 8 out of 8.  The benchmark did not catch that, and the
browser check did, because the browser check asks a real question and
looks at the answer (§5.48).

The machine-slept run is instructive because its *median* was already
better than v8's — 13.6 s against 16.4 s — while its mean was three
times worse. A single sleep is enough to make a mean useless, which is
why the benchmark is now run with `diagnostics/keep_awake.py` beside it.

The v9 comparison against v8 is a comparison of one change, because the
corpus is the same one and the prompt is the same one. What moved is
the *time*, not the answer: the generation figures are still a sample
(§5.22), and the latency figure is the number that changed.

The v10 comparison against v9 is also a comparison of one change -- the
number of passages the model is shown -- and it is the only change in
this table that is *not* inside the sampling noise, because it moves the
size of the prompt, which is what the model spends its time reading.
The one quality figure that fell, mean keyword recall, fell because the
answers got shorter (53 words instead of 70), not because they got
wrong: citation accuracy and the refusal rate did not move.

v11 is v10 measured again on the final shipped system, and the pair is
the evidence that the last change -- making the index independent of
the machine that built it -- changed nothing about the answers.

## After the door for files was opened

The upload door does not change the corpus, so it does not have its own
evaluation. It has its own tests (`tests/test_upload.py`), its own
browser check, and its own section in the build report (§5.46).

## Diagnostics

| file | what it is |
|---|---|
| `probe-k4.json` | the latency probe behind §5.11 — prompt evaluation, not generation, is the bottleneck on CPU |
| `smoke-new.json` | a three-question end-to-end check of the answer path |

## Re-scoring

`scripts/rescore_eval.py` recomputes keyword recall and retrieval hit
from a stored report without re-running the model, so a corrected scoring
rule costs minutes instead of an hour of CPU. It works because the report
keeps the full answer text, and because retrieval recall is a property of
the corpus and the question rather than of the generator.
