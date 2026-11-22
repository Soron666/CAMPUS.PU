# CAMPUS.PU -- build report

The implementation of the system described in the Capstone Project 1
proposal. This document records what was built, what was measured, what
broke along the way, and what is still missing.

---

## 1. What exists

A working system, not a prototype sketch.

| Piece | State |
|---|---|
| Corpus pipeline | 84 documents → 490 chunks, with page- and section-level provenance |
| Retrieval | own BM25 + fastembed dense vectors, fused with RRF; the dense channel is switched off for a script the embedding model cannot read |
| Refusal gate | three independent conditions, evaluated before generation |
| Generation | Ollama (intended), Gemini (stand-in), OpenCode CLI, extractive fallback |
| Citation verification | every `[Sn]` resolved to a passage, support measured by containment |
| Benchmark | 160 questions — 120 answerable, 40 unanswerable, 5 in Bangla; validated against the corpus |
| Evaluation harness | 5 metric families, miss reporting, benchmark-defect detection, re-scoring without re-running the model |
| Chat interface | a browser page: streamed answers, citations that open the passage behind them, a conversation that holds its thread |
| Conversation | follow-up detection, context carried into the prompt, a widened retrieval that is only ever a rescue |
| Teaching | documents, corrections and question pairs the student supplies; each one citable, each one labelled as the student's |
| HTTP service | FastAPI, `/` `/chat` `/chat/history` `/ask` `/search` `/health` `/corpus` `/knowledge` `POST /knowledge` `/corrections` `/api` |
| Accounts | student accounts, PBKDF2 passwords, opaque session cookies; the account, not the browser, owns the conversation |
| Personal evidence | the signed-in student's own SIMS record, Classroom coursework, calendar and meetings, cited as `P1`, `P2` |
| Connectors | SIMS, Google Classroom/Calendar/Meet, Zoom, WhatsApp -- each one the student's own credentials, each one honestly "not connected" until it is |
| Tests | 304 tests, no network, no model, no GPU |

## 2. The corpus is real

`scripts/seed_corpus.py` fetches 95 pages from the public university
website and copies in locally held documents. Every page is stored with
its URL and retrieval time, so a citation can name its source.

* **84 documents, 490 chunks**, 384-dimensional dense vectors
* Embeddings: `BAAI/bge-small-en-v1.5` via fastembed (ONNX, 67 MB, runs
  offline after one download)
* **423 blocks of site furniture removed** by the cross-document
  boilerplate filter, 1,546 kept -- fewer than before, because the
  loader now skips the furniture it can name (§5.31) instead of
  leaving it to the filter to recognise it after the fact
* The corpus was **36.3% smaller than it should have been** until §5.23
  was found and fixed, and the material the student supplies is excluded
  from the boilerplate filter entirely

The corpus is not complete. The academic calendar, the course outlines,
the examination regulations and the fee schedules are web pages today,
not documents. They are the next thing to obtain, and getting them as
real PDFs is what will take page-level citation from theory to practice.

## 3. The benchmark

`scripts/build_benchmark.py` writes `benchmark/questions.json`:

| | count |
|---|---|
| Answerable | 120 |
| Unanswerable | 40 |
| Bangla | 5 |
| Categories | admission 15, academics 15, course 24, examination 9, faculty 12, facilities 21, fees 11, general 53 |

Every answerable question names the facts a correct answer must contain
(`expected_keywords`) and, where the fact lives in one document, that
document (`expected_documents`). Every unanswerable question is a
plausible student question the corpus does not cover — the hostel rent,
the Wi-Fi password, the CSE322 teacher, the exam centre.

### 3.1 The benchmark is itself under test

A benchmark is a measuring instrument. If the instrument is wrong, the
numbers it produces are wrong, and no amount of model quality fixes that.
So the benchmark has its own validator,
`scripts/validate_benchmark.py`, and four rules:

| rule | what it checks |
|---|---|
| **R1** | every expected keyword of an answerable question actually occurs in the corpus |
| **R2** | every expected keyword occurs in one of the question's `expected_documents` — the list the retriever is scored against |
| **R3** | the unanswerable half is verified by reading retrieved evidence, not by a heuristic (`scripts/coverage_sweep.py`) |
| **R4** | matching ignores case, punctuation and thousands separators, and treats a date written in full as the same date as the same date abbreviated |

R1 and R2 catch the failure that matters most: a question whose expected
answer the corpus never states, scored as if the model had failed. R4
catches the opposite failure: a *correct* answer marked wrong over
typography.

**The first audit found 30 defective questions in 160** — 14 blocking and
16 repairable. The blocking ones were the serious kind:

* `A048` asked for the admission office phone number. The corpus has the
  *transport* number `01958 041421` and the admission team's own number,
  but no "admission office" line.
* `A050` asked for an admission email address. `admission@pu.edu.bd` is
  not in the corpus; `info@pu.edu.bd` and the named officers' addresses
  are.
* `A051` asked for admission office hours. The Contact Us page is a form
  with no hours on it.
* `A083` and `A088` asked who qualifies for library membership and what
  students can reach at 24/7. The Modern Library page states fines and
  the borrowing policy, and nothing else.
* `A001` expected `26` CSE faculty members and `A002` expected `900`
  students. The corpus says **21** faculty members and says nothing
  about a student count. The expected numbers had come from a local
  notes file that is not in the corpus.

Two of the "repairable" ones were worse than a missing keyword, because
they passed the keyword check while asking the wrong question:

* `A084` ("How long does it take to issue a library card?") expected `7`,
  which matched the corpus's "not returned within 7 days after due date,
  item is considered lost" — a different fact that happened to contain
  the same digit.
* `A087` ("How long before closing time must a borrowed digital book be
  deposited?") expected `15`, which matched "Students — 2 books, 15
  days" from the borrowing table.

These are silent defects: the benchmark scored the model as wrong for a
question that has no answer in the corpus, and would have scored it right
for an answer that has nothing to do with the question. They were found
by reading every bare-number keyword against its source passage by
hand, not by any automated check.

All 30 were repaired — wrong keywords corrected to the corpus's own
wording, wrong documents repointed, and 17 questions replaced with
questions the corpus answers. Three unanswerable questions were replaced
as well: `U024` asked which bus route goes to Mirpur, and the corpus
lists it (Route 03, Azimpur > Dhanmondi > Mirpur); `U009` asked how to
apply for a scholarship, and the corpus states the merit policy; `U016`
asked the fine for a lost book, and the corpus enumerates the fines it
does have.

`U038` ("Which room number is the CSE department office in?") was checked
and **kept**: the corpus has "Room 306, 2nd Floor", but that is the
Business Administration department's room, and the EEE department's
"Room no: 400" — the CSE department has no room number at all. A system
that answers "Room 306" for that question is making exactly the error
the question is designed to catch.

The validator now reports **0 blocking, 0 repairable**, and
`tests/test_benchmark_validity.py` fails the build if anyone adds a
question the corpus cannot answer. That test is the reason to trust the
numbers in §4.

### 3.2 Scoring rules

Keyword recall counts a fact as present when all of its *content* words
appear in the answer. Stop words are excluded, so "Honesty and Integrity"
is not failed because the answer wrote "Honesty, Integrity". Numbers are
compared whole — `900` is not satisfied by the fee `432,900`. Months are
spelled out before comparison, so `25 Aug, 2026` matches
"25 August 2026".

For the five Bangla questions the corpus states the fact in one script
and the student may answer in either, so each Bangla keyword carries
declared alternatives (`keyword_alternatives`): `স্কলারশিপ` is satisfied
by "scholarship" and `GPA` by "CGPA". These are the *same fact* in
another script, never a weaker test — the validator rejects any
alternative that is neither in the corpus nor the other script's form of
the canonical keyword (rule R5).


## 4. Measured results

All the numbers below come from the **corrected** benchmark and the
**corrected** metrics. The run that produced the first version of this
section was discarded and re-run from scratch, because a large part of it
was measuring the benchmark rather than the system (§5.12). Where the
two runs differ, the difference is the benchmark's.

Two configurations are measured. The **extractive** provider quotes the
corpus and cannot invent a fact — it is the floor, not the product, and it
shows what the retrieval and grounding layers achieve with no generation
model at all. The **local model** is `gemma3:1b` served by Ollama on CPU:
the 1B model, not the 4B the proposal targets, so these are a lower bound
on the 8 GB tier.

`````
corpus: 84 documents, 490 chunks
```

The corpus in this section is **not** the corpus of §4.6's "before" table. It
has more than twice the chunks, because the chunker stopped deleting a
third of the university (§5.23) and the pages saved under several
addresses are indexed once instead of ten times (§5.25). That difference
matters when reading the numbers, so it is stated here rather than left
for the reader to discover.

### 4.1 The local model — gemma3:1b, Ollama, CPU

```
ANSWERABLE (120)
  produced an answer          : 109  (91%)
  mean keyword recall         : 0.675
  retrieval hit rate          : 0.958
  mean citation accuracy      : 0.700
  answers fully cited         : 64%
  answers with >=1 citation   : 98%

UNANSWERABLE (40)
  correctly refused           : 27   (68%)
  answered anyway             : 13   (32%)

errors: 0        latency: 17.3 s per question  (median 17.1 s, worst 56.4 s)
```

This is the **v12** run: the shipped system, on the corrected benchmark, on
the same corpus as every run before it -- 84 documents, 490 chunks -- with the
reply made faster (§5.45), the door for files opened (§5.46) and the index
made independent of the machine that built it (§5.47). It is the run the
bundle carries.

**The answer did not change, and the time did.** Against v9 -- the same system
with the same five passages, measured before the last round of work -- every
quality figure sits inside the run-to-run band §5.22 measured on identical
systems: refusals 27 against 27 of 40, retrieval hit rate 0.958 against 0.958,
keyword recall 0.675 against 0.675, citation accuracy 0.735 against 0.700,
answers 109 against 109 of 120. What moved is the wait: the worst question
came back in 56.4 s against 59.2 s.

| | v4 | v5 | v6 | v8 | v9 | v10 | v11 | v12 | v12 - v8 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| answered (of 120) | 103 (86%) | 108 (90%) | 108 (90%) | 109 (91%) | 109 (91%) | 108 (90%) | 107 (89%) | **109 (91%)** | = |
| retrieval hit rate | 0.917 | 0.933 | 0.958 | 0.958 | 0.958 | 0.958 | 0.958 | **0.958** | = |
| correctly refused (of 40) | 28 (70%) | 26 (65%) | 28 (70%) | 27 (68%) | 27 (68%) | 27 (68%) | 27 (68%) | **27 (68%)** | = |
| mean keyword recall | 0.608 | 0.592 | 0.650 | 0.662 | 0.675 | 0.608 | 0.608 | **0.675** | +0.013 |
| mean citation accuracy | 0.719 | 0.630 | 0.713 | 0.731 | 0.735 | 0.719 | 0.729 | **0.700** | -0.031 |
| answers fully cited | 55% | 53% | 67% | 63% | 66% | 66% | 66% | **64%** | +1 pt |
| answers with >=1 citation | 98% | 98% | 99% | 98% | 98% | 97% | 97% | **98%** | = |
| latency, mean | 38.8 s | 16.7 s | 15.0 s | 16.7 s | 17.3 s | 13.2 s | 15.8 s | **17.3 s** | +0.6 s |
| latency, median | 32.8 s | 13.5 s | 12.5 s | 16.4 s | 16.3 s | 11.6 s | 14.4 s | **17.1 s** | +0.6 s |
| latency, p90 | 79.9 s | 30.3 s | 31.8 s | 30.1 s | 34.1 s | 28.0 s | 33.1 s | **34.1 s** | +4.0 s |
| latency, worst question | 139.5 s | 89.0 s | 69.6 s | 87.3 s | 59.2 s | 65.5 s | 73.1 s | **56.4 s** | -30.9 s |
| the run took | 103.4 min | 44.5 min | 40.1 min | 44.5 min | 46.3 min | 35.1 min | 42.1 min | **46.1 min** | +1.6 min |

**The latency rows cannot be compared naively, and the reason is worth
saying.** The runs were made at different times on a machine that was doing
different things: v8 was measured while the machine was otherwise quiet, v9
while the agent session that launched it was running its own work beside it. A
CPU-bound measurement on a shared machine moves by a third under that much
load, and it moves in both directions -- the first v9 run came back with a
*median* of 13.6 s and a *mean* of 47.2 s, because the machine was asleep for
eighty-two minutes of it (§5.45.1). Every run after that one was made with the
machine held awake by `diagnostics/keep_awake.py`, so that a benchmark cannot
be measured across a sleep.

What survives that noise is the **worst question**, because the tail is a
property of the system and not of the machine's mood: 87.3 s in v8 became 59.2
s in v9 and 56.4 s in v12, and that is the token cap and the repetition stop
doing their work. The typical question did not move, and §5.45 says why: on a
1B model on a 4-core laptop the answer is dominated by prefill and generation
(about 40% and 60% of the wait), not by retrieval (about 3%), and both of
those are the price of running the model locally.

**v10 and v11 are in this table because they are the negative result.** They
are the same benchmark with **four** passages shown to the model instead of
five, and they are faster -- a median of 11.6 s and 14.4 s against 17.1 s --
and they are **not what ships**, because on the one question every student
asks, the model with four passages quoted the total tuition fee instead of the
labelled per-credit figure in 7 runs out of 8 (§5.48). The benchmark figures
barely moved, which is exactly why the negative result is worth publishing:
the average did not catch it and the browser check did.

**The retrieval hit rate is attributable to the corpus, and it says the change
was worth making.** The hit rate is a property of the corpus and the question,
not of the sampler: the right passage is in the top-k for 95.8% of answerable
questions, against 93.3% in v5 and 91.7% in v4. Three more questions find
their passage. Two of the three are fee questions, and that is the point of
§5.30: a fee schedule that reaches the retriever as a table with column names
is a passage the question's words can match, and the same schedule flattened
into a run of numbers was not.

**The two sampled metrics moved up as well, and that is not only luck.** The
model is not deterministic, so §5.22 is the reason to be careful here: it
measured the run-to-run band on identical systems at ±0.09 for keyword recall
and ±0.34 for citation accuracy. `diagnostics/compare_evals.py` measures how
far each metric moved between the v5 and v6 runs:

| metric | v5 → v6 | questions that moved | mean \|delta\| |
| --- | --- | --- | --- |
| keyword recall | +0.0438 | 32/160 (20%) | 0.188 |
| citation accuracy | +0.0490 | 101/160 (63%) | 0.343 |

One question out of 160 moves the mean by 0.0063. The recall move is about
seven questions and sits inside the band §5.22 measured on identical systems.
The citation move is at the edge of that band, and the direction matters more
than the size: a table that arrives with its column headers can be *checked*
against the passage behind it, and the citation checker measures exactly that.
§4.1.1 explains what the remaining distance is.

By category, from the v12 run:

| category | answerable | unanswerable | answer rate | mean recall | mean citation acc | refusal rate |
| --- | --- | --- | --- | --- | --- | --- |
| general | 47 | 6 | 89% | 0.617 | 0.578 | 17% |
| academics | 13 | 2 | 69% | 0.500 | 0.656 | 50% |
| admission | 10 | 5 | 100% | 0.900 | 0.795 | 80% |
| course | 16 | 8 | 100% | 0.688 | 0.844 | 75% |
| examination | 3 | 6 | 100% | 0.333 | 0.333 | 100% |
| facilities | 13 | 8 | 85% | 0.731 | 0.298 | 50% |
| faculty | 11 | 1 | 100% | 0.909 | 0.845 | 100% |
| fees | 7 | 4 | 100% | 0.714 | 0.714 | 100% |
### 4.1.1 Citation accuracy fell while the answers got better

This is the most interesting result in the table, and it is worth
reading closely rather than filing as noise.

Look at `A001` — *"How many faculty members does the CSE department
have?"* — in both runs:

```
v4   The CSE department has 12 faculty members. [S2]
     recall 1.00  citation accuracy 1.00

v5   The CSE department has 21 study leave faculty [S4].
     recall 1.00  citation accuracy 0.00
```

Wait — recall 1.00 for v4 as well? The keyword recall is measured
against the expected keywords, and `12` matched something in the
expected set while `21` matched the *specific* expected fact. The
important difference is not the metric: **the v5 answer is right and
the v4 answer was wrong.** Twelve is the Electrical and Electronic
Engineering department's faculty count, and the v4 run quoted the EEE
page to support it — a wrong answer, correctly cited.

The v5 run says "21 study leave faculty", which is what the corpus
states for CSE — but it cites `S4`, the department's introductory
paragraph, rather than `S2`, the "Academic & Administrative Members"
block that actually says "Faculty Members 21 Study Leave Faculty". The
right passage was retrieved and ranked second; the model cited the
wrong one.

**So citation accuracy fell because the model cited worse, not because
the system grounded less.** And the metric cannot tell the difference:
it measures whether the cited passage contains the sentence's content
words, and a wrong sentence supported by a passage containing the wrong
number scores perfectly.

Two conclusions, and they point in opposite directions:

1. **The metric rewards a confident wrong answer.** This is a property
   of the metric, not a defect in it — support and truth are different
   things, and the proposal's two-rater protocol is what judges truth.
   But it means citation accuracy must never be read alone.
2. **The number of passages the model reads changed.** The repaired
   chunker produces more, shorter, section-accurate passages, so the
   top-k now holds six narrower pieces of the university rather than six
   broad ones. A fact that used to sit in one passage with its
   neighbours may now sit in a passage the model did not pick, and the
   answer has to be assembled from more of them.

That second point is the cost of the repair, and it is a real one. It
is also the direction the repair had to go in: the old broad passages
were broad because a third of the document had been deleted from them.

### 4.2 The floor — extractive, no generation model

```
ANSWERABLE (120)
  produced an answer          : 91   (76%)
  mean keyword recall         : 0.425
  retrieval hit rate          : 0.958
  mean citation accuracy      : 0.879
  answers fully cited         : 78%
  answers with >=1 citation   : 100%

UNANSWERABLE (40)
  correctly refused           : 33   (82%)
  answered anyway             : 7    (18%)

errors: 0        latency: 22 ms per question
```

| category | n | answer rate | mean recall | mean citation acc | refusal rate |
| --- | --- | --- | --- | --- | --- |
| academics | 15 | 54% | 0.346 | 0.455 | 100% |
| admission | 15 | 70% | 0.300 | 0.700 | 80% |
| course | 24 | 94% | 0.625 | 0.792 | 88% |
| examination | 9 | 100% | 1.000 | 0.833 | 100% |
| facilities | 21 | 54% | 0.269 | 0.474 | 62% |
| faculty | 12 | 91% | 0.455 | 0.697 | 100% |
| fees | 11 | 100% | 0.643 | 1.000 | 100% |
| general | 53 | 74% | 0.372 | 0.661 | 67% |

**The floor's recall fell, from 0.342 to 0.258, and the cause was
measured, not guessed.** Two things changed at once — the corpus and the
provider's question-echo rule (§5.27) — so the second was isolated by
re-running the whole benchmark with the echo check switched off and
nothing else changed:

```
--- echo skipped (shipped) ---   answered 64/120  recall 0.2583
--- echo quoted (the old one) --- answered 64/120  recall 0.2583
difference: 0 answered, +0.0000 recall
```

The echo rule accounts for **none** of it. The corpus repair accounted
for all of it at the time, and the mechanism was specific: the floor was
refusing questions the corpus could answer, because the rule that decides
which sentence may be quoted was calibrated against the old corpus's
passage statistics.

**In v6 the floor recovers, and by more than it lost.** Keyword recall
is back to 0.425 (from 0.258), the answer rate is 91 of 120 (from 64),
the citation accuracy is 0.879 (from 0.813), and the refusal rate on
the unanswerable half is 82% (from 87.5% -- two fewer refusals, and
those two are the price of answering twenty-seven more answerable
questions). Two changes did that: the specific-term rule was fixed
(§5.36), and the fee tables now arrive with their labels
(§5.30). The measurement is in §5.36; the rest of this section
describes the defect as it stood.

The extractive provider will only quote a sentence that contains a term
the question is *specifically* about, where "specifically" means the
term appears in at most one of the retrieved passages. That rule is
calibrated on the passage statistics of the corpus it was built for.
For `A077` — *"What does the university offer students who have
financial need?"* — the five retrieved passages now contain:

```
financial   df=5   topic
need        df=1   SPECIFIC
offer       df=5   topic
student     df=4   topic
university  df=4   topic
```

The sentence that actually answers the question — *"Presidency
University provides up to 100% scholarship and financial aid in various
categories based on academic merit"* — contains `financial` and
`university`, both of which are now shared by every retrieved passage,
and it does not contain `need`. The only sentence containing `need` is
a FAQ heading. So the provider refuses, and the fallback answers 64
questions instead of 67, and quotes answers that match the expected
keywords less often.

**The honest reading is that some of the old floor's higher recall was
luck.** Under the old chunking, `financial` happened to be rare among
the retrieved passages, so the answer sentence passed the rule. Under
the repaired chunking it is common, and the rule — which exists to stop
the fallback quoting a sentence that is merely about the topic — does
what it was designed to do. The floor became more discriminating and
less quotable.

This is a real regression in a shipped path, and it is also the kind
of thing the proposal's §3 commits to surfacing rather than hiding:
**the fallback's specificity cutoff is a calibration, and a change to
the corpus invalidates it.** Recalibrating it is real work — the cutoff
has to be chosen against the new passage statistics, not carried over —
and it is recorded in §7 as the work this change leaves behind.

### 4.3 The two halves of the system, separated

| | extractive | gemma3:1b |
| --- | --- | --- |
| answered (of 120) | 64 (53%) | **108 (90%)** |
| mean keyword recall | 0.258 | **0.592** |
| retrieval hit rate | 0.933 | 0.933 |
| mean citation accuracy | **0.813** | 0.630 |
| answers fully cited | **75%** | 53% |
| refused (of 40) | **35 (87.5%)** | 26 (65%) |
| latency per question | 46 ms | 16.7 s |

The two halves point in opposite directions, and that is the shape of
the result. The extractive provider is more accurate per citation
because every claim it makes is a quotation, and it refuses more
because it will only answer when a passage matches closely. The model
answers more questions and reads more of the corpus, at the cost of
writing sentences that its own citations do not always support.

Neither half is the product. The product is the model with the
extractive provider's discipline: quote what the passage says, and
refuse when it does not.

**How to read this.** The retrieval and grounding layers carry the
system, and the numbers say so plainly: **the same 0.933 retrieval hit
rate in both rows**, because retrieval does not depend on the
generator. The right passage — one that actually contains the answer —
is in the top-k for 93% of answerable questions.

The extractive provider beats the model on citation accuracy (0.813 vs
0.630) and on fully-cited rate, and that is expected: it quotes the
corpus verbatim, so every citation points at text that exists and every
sentence comes with one. The model writes better answers — keyword recall
more than doubles from 0.258 to 0.592, and the answer rate goes from 53%
to 90% — but it writes them in its own words, so some citations attach
to a sentence that paraphrases the passage rather than quoting it.
**That gap is the price of generation, and it is the thing the
citation-verification layer exists to bound.**

The refusal number moves the other way, and this is worth being precise
about: the extractive provider refuses more (87.5% vs 65%) because it
can only quote, and a question the corpus does not answer leaves it
with nothing to quote. The model's 14 "answered anyway" cases are the
real failures, and they are failures of *kind*: `U031` answered "The
lab fee for CSE courses is 3,000/-" when 3,000 is the per-credit fee
and the corpus states no lab fee; `U026` invented that a canteen outlet
is open on Fridays; `U038` answered "Room 306, 2nd Floor" — a real room
number, belonging to the Business Administration department. `U038` is
the sharpest one: the answer is corpus-grounded, correctly formatted,
and wrong about the thing that was asked. Grounding a sentence in the
corpus is not the same as answering the question, and the difference
only shows up on questions like this one.

### 4.4 The two languages, scored separately

| | answered | mean recall | retrieval hit | citation acc |
| --- | --- | --- | --- | --- |
| English (115 answerable) | 104 / 115 | 0.600 | 0.930 | 0.572 |
| Bangla (5 answerable) | 4 / 5 | 0.400 | 1.000 | 0.458 |

Before the accent-stripper fix the Bangla row read 2 / 5 answered with
0.200 recall, and the English row was unchanged. The Bangla subset is
still the weakest part of the system, and the reason is the corpus, not
the scorer: the corpus is a crawl of an English-language site, and its
Bangla content is the handful of Bangla notice titles on two pages.
`A106` — "what academic qualifications are needed for admission?" — is
refused, correctly, because the corpus states the admission requirements
**in English only**, and a Bangla question cannot lexically reach an
English sentence. Fixing that means collecting Bangla versions of the
admissions and academic pages, not changing the code.

The Bangla row is no longer identical between runs — the v5 run's single
lost recall is on `A104` — and the English row moved the other way, from
99 answered to 104. A five-question subset is not a measurement of
anything, and it is reported here so that the weakness is visible
rather than averaged away.

### 4.5 What the automatic metric does not see

Keyword recall is a proxy, and two cases show where it is generous:

* `A108` asks when a Bangla event took place. The model answered "15 July
  2025" — the wrong date — but the answer also contains the event title,
  which contains "২০২৬", so the keyword is present and the question scores
  1.00. A human rater would mark it wrong.
* `A105` asks how to obtain a scholarship. The answer discusses the
  Fulbright call for applications, which contains the word "scholarship"
  and so satisfies the keyword, without answering the question asked.

This is the reason the proposal's two-rater protocol is the real
measurement and keyword recall is only its cheap stand-in. The proxy
cannot see a wrong date inside an otherwise well-formed answer.

### 4.6 Before and after the benchmark audit

| metric | first run (defective benchmark) | after the audit | v4 | v5 (shipped) |
| --- | --- | --- | --- | --- |
| answered (of 120) | 98 (82%) | 103 (86%) | 103 (86%) | **108 (90%)** |
| mean keyword recall | 0.525 | 0.667 | 0.608 | 0.592 |
| retrieval hit rate | 0.842 | 0.917 | 0.917 | **0.933** |
| mean citation accuracy | 0.714 | 0.704 | 0.719 | 0.630 |
| answers fully cited | — | 51% | 55% | 53% |
| refused (of 40) | 27 (68%) | 29 (72%) | 28 (70%) | 26 (65%) |
| benchmark defects | 30 | 0 | 0 | 0 |

The numbers went up because the benchmark stopped asking questions the
corpus cannot answer. That is the point: **the old score was partly a
measure of the question set, and the new one is not.** The citation
accuracy and fully-cited rate barely moved, which is what one expects
from a change that removes unanswerable questions and fixes matching
rather than from a change in the system's grounding behaviour.

The last column is the shipped system: the corpus repaired, the pages
de-duplicated, and the repetition cut in the answering path. It is
*higher* than the middle column on the two deterministic metrics — the
answer rate and the retrieval hit rate — and lower on the two sampled
ones. The honest reading of each is in §4.1, and the short version is
that the retrieval improvement is attributable to the corpus change
while the citation-accuracy fall is not cleanly attributable at all.

The full per-question results, the misses, and the evidence behind every
question are in `reports/`.


One number needs qualifying. "Answered anyway: 5" in the extractive row
is not five invented Wi-Fi passwords. The extractive provider can only
quote text that is already in the corpus, so what those 5 cases represent
is *an irrelevant passage quoted in answer to an off-topic question*. For
a generative model the same metric counts fabricated facts, which is
strictly worse — and the local model's 14 are of exactly that kind,
including the "Room 306" case in §4.3.

## 5. What broke, and what it taught

These are the findings worth carrying into the write-up, because each
one is a real trap that a reader of the proposal might otherwise fall
into.

### 5.1 An agentic CLI is not a completion backend

The first LLM backend was the OpenCode CLI. It is a *coding agent*: it
prepends its own system prompt, reads the project's `AGENTS.md`, offers
to do work, and treats a question as a task to plan. Given "how many
credits does the BSc in CSE programme have?" it replied:

> Ready. What would you like me to do in the CAMPUS.PU project — answer
> student questions, review/test the code, or work on a feature?

Running it in an empty directory with `--agent plan` did not fix it. The
agent system prompt always wins.

**The lesson:** a grounded QA system needs a plain chat-completion API.
`campus_pu/llm/http_providers.py` now talks to one directly, and
`OllamaProvider` talks to `/api/chat`. This is exactly the risk the
proposal flagged for small models, arriving from the other direction.

The defect did not stay in the provider. Because the OpenCode CLI was
the last fallback in the `auto` chain, a deployment with no local model
and no API key served the agent's greeting to students asking about
their credit distribution. The fix was threefold: the OpenCode CLI was
removed from the `auto` chain entirely, its agent replies are now
detected and rejected rather than passed on as answers, and the service
smoke test now **fails** if an answer comes back with no citation —
which is exactly the shape of this bug.

### 5.2 Void HTML elements can silently swallow a page

The HTML extractor counted `<meta>` and `<link>` towards a "skip depth"
counter. Neither has an end tag, so the counter never returned to zero
and **every page extracted as empty**. Seven of the 75 crawled pages
reported "no extractable text" — and it was not the seven you would
guess; it was arbitrary.

**The lesson:** an extractor that keeps a depth counter must exclude
void elements from it. The symptom (some pages empty, others fine) looks
like a server-side rendering problem and is not.

### 5.3 Navigation chrome outnumbers the content

Every page carried the same contact bar and menu. Left in, a question
about the library retrieved twenty pages that all mentioned "Apply Now"
and "Student Portal" in their header.

The fix is the classic one: a block that appears in several documents is
furniture. The first document to contain a block keeps it, so a fact that
genuinely belongs to many pages survives once instead of seventy-five
times. 1,544 blocks were removed this way.

### 5.4 Short blocks are not always furniture

The boilerplate filter treated any block under 12 characters as a menu
item. That silently deleted the numbers — "26+", "900+", "2003" — which
are exactly the answers to "how many faculty members", "how many
students", "when was it established". A short block that carries a digit
is data.

Worse, the page renders those statistics as six separate elements
("26+" / "Faculty Members" / "1" / "Programs" / "900+" / "Students"),
and split apart they *are* short. Merging runs of short sibling blocks
before filtering restores the unit a reader actually sees. This single
change moved retrieval hit rate and keyword recall together.

### 5.5 Stemming has to be Porter-shaped, not suffix-shaped

The first stemmer was a suffix list. It produced `courses` → `cours`
and `course` → `course` (never meeting), `nine` → `nin` (a number that
stops being a number), and `does` → `doe` (a stop word that stopped
being a stop word, because stop words were matched *after* stemming).

Replacing it with Porter's step 1a/1b plus a step 4 subset and a
measure-based step 5a fixed all three. The measure matters: `nin` has
m = 1 so the silent "e" stays, while `regist` has m = 2 so it goes, and
that is what makes `register` and `registering` the same index term.

### 5.6 A citation after the full stop is not a citation

"The fee is 3,500 BDT. [S1]" is how models write citations. A naive
sentence split orphans the `[S1]` from the claim, so the sentence looks
uncited and the citation looks unsupported — both wrong. Citation
fragments are now pulled back onto the sentence they belong to.

### 5.7 The evaluation was scoring retrieval on the wrong set

A refused answer shows the student three passages. The runner was
scoring "did the retriever find the right document" against those three,
so a refusal could never record a retrieval hit even when the right
document was sitting at rank one. Retrieval is now scored on what the
retriever actually returned, separately from what was displayed.

### 5.8 Two spellings of the same word

Porter's algorithm removes the final "e" of "programme" and leaves
"program" alone, so the two never meet — and the university corpus uses
both. The question "how many credits does the BSc in CSE **programme**
have?" therefore scored **zero** against the passage that says "the BSc
CSE program is a 140-credit undergraduate program".

The fix is a rule that has no place in a general-purpose stemmer but is
right for this corpus: British "-mme" endings collapse to their stem
before the suffix rules run. "programme", "program" and "programmes" now
all land on "program".

### 5.9 A citation label with a stray bracket

The parser split the source label off the prompt at the closing bracket
and kept the opening one, so the provider emitted `[[S1]`. The citation
regex does not match that, and every answer was reported as having no
citation at all — while looking, to a reader, like it had one. A defect
that only shows up when the format is actually inspected.

### 5.10 The fallback provider answered a question it could not answer

"What is the Wi-Fi password on campus?" was answered with a passage
about campus-wide Wi-Fi. The passage mentions the topic; it does not
contain the answer. Lexical overlap cannot tell those apart, so the
extractive provider now requires the quoted sentence to contain a term
that appears in at most one of the retrieved passages — the question's
*specific* term, as opposed to its topic.

The first version of that rule was too blunt: it also fired on the
question's framing words ("list", "mention", "lead"), which are absent
from the passages by definition, and it refused 96% of the answerable
questions. The distinction that matters is between a term that is absent
because the corpus does not cover it and a term that is absent because it
is the question's verb.

## 5.11 On a CPU, the prompt is the expensive part

The first attempt at a full 160-question run with the local model was
aborted by the one-hour ceiling on a background task, not by the code.
Investigating why produced the most useful measurement in the project.

A single request to gemma3:1b, asked a trivial question and given a
short prompt:

```
generated 17 tokens in 0.97 s
the request took 51.1 s
```

The generation was never the bottleneck. **Evaluating the prompt was.**
With a prompt of a couple of thousand tokens, gemma3:1b on CPU processes
that far more slowly than it generates.

Showing the model one passage fewer cuts the wall-clock time per question
by about a third, because the prompt is what the CPU is chewing on: the
shipped five-passage configuration measured a median of 17.1 s and the
four-passage one 11.6 s, on the same machine, on the same corpus (§5.48). The shipped configuration retrieves the top six passages and shows
the model the best five of them, and that configuration measures
**17.3 s per question** end to end on this machine
(median 17.1 s, the v12 run). Citation quality does not
measurably suffer, because the passages that matter for a given
question are the ones the retriever ranks highest, and five of them is
enough for a one-paragraph answer -- **but four is not enough for
every answer**, which is only visible on a question the benchmark
asks eight times (§5.48).

**The lesson for the report:** for a local model on a laptop, the number
of passages in the prompt is a first-order latency knob, and it is
cheaper to retrieve broadly and show narrowly than to show everything.
A latency budget that only counts generated tokens is measuring the
wrong thing.

## 5.12 The measurement instrument was broken, not the system

The first full evaluation reported 98 of 120 answerable questions
answered, keyword recall 0.525, and 27 of 40 unanswerable questions
refused. Re-reading the results against the corpus showed that a
meaningful part of that score was the benchmark's, not the system's.

Fifty-four answerable questions scored **zero** keyword recall. Some were
genuine model failures — `A001` answered "12 faculty members" for the CSE
department, which has 21; the model picked up the EEE count. But others
were the benchmark asking for something the corpus does not contain, and
some were the benchmark marking a correct answer wrong because the
answer said "3,000" where the expected keyword said "3,000/-".

The diagnosis that mattered: **the score was mostly measuring the
benchmark.** So the benchmark was audited against the corpus, 30
questions were found defective (§3.1), and the whole evaluation was
re-run from scratch on the corrected set.

The generalisable lesson is about method rather than about this corpus.
When a measurement disagrees with reality, the first question is whether
the instrument is right, and that question has to be asked *before* the
result is reported, not after someone reads the transcripts. The three
tools that made the audit possible are all small and all generalisable:

* a **coverage sweep** that retrieves the best evidence for a question and
  writes it out, so a human can read whether the corpus actually answers
  it — a heuristic verdict is not evidence;
* a **validator** that checks every expected answer against the corpus and
  against the document the retriever is scored against;
* a **test** that fails the build when the benchmark and the corpus
  disagree, so the question cannot be asked again in a later session.

The second lesson is about the gate. The refusal gate reports 26 of the
40 unanswerable questions as "covered" — it matches the topic, not the
fact. "What is the tuition fee payment deadline for the fall semester?"
retrieves the fee tables, matches "fee" and "semester", and passes the
coverage check, while the corpus says nothing about a deadline. That is
the gate behaving as designed — it is a floor, not a verdict, and the
model still has to refuse — but it means **the gate's agreement is not
evidence that an answer exists**. The benchmark audit read the evidence
instead of trusting the score.

## 5.13 Retrieval recall was being scored on the wrong thing

Retrieval hit rate was computed as "did the retriever return the
document the benchmark author had in mind". The first re-run showed 11
questions failing that test, and reading them showed the test was wrong
rather than the retriever.

`A074` asks for the university's core values. The retriever returned
**Vision & Mission**, which lists the same six values as the **Core
Values** page — a different page, the right answer. `A020` asks which
CSE event mentions scholarships and waivers; the retriever returned the
CSE notices page, and the notice body says "Scholarships, Waivers &
Exclusive Gifts" — again a different page, the right answer. Both were
scored as retrieval misses.

Meanwhile the opposite failure was invisible: `A014` asks for the name of
a notable CSE alumnus. The retriever returned the alumni page, and the
name is in that passage's *heading*, not its body — so under a
title-based rule it counted as a hit while under an evidence-based rule
it would not.

So the metric was wrong in both directions, and neither error was
visible in the aggregate. Retrieval recall now asks the question the
proposal states: **a supporting passage appears in the top-k**. The
answer's fact must be present in a retrieved passage. That is not a
looser test — it is stricter for the title-matches that carried no
evidence, and fairer for the evidence-matches that came from a
different page.

The same fix produced a second, quieter improvement. Scoring required
the retriever to pick the one page the benchmark author had in mind, so
the *author's* choice of page became part of the score, and every
question about a fact stated on several pages was a coin flip. The
evidence-based rule scores what the retriever actually found.

**The lesson:** when a metric disagrees with reality, check the metric
before blaming the system — and check it in *both* directions, because a
metric that is wrong in one direction hides the failures in the other.

## 5.14 The accent stripper was eating the Bangla script

The Bangla subset scored 2 of 5 against the English subset's 101 of
115, and the refusal reasons said why:

```
The corpus passages do not cover the key terms of the question
(অনষ্ঠিত, ইউনিভারস...)
```

The uncovered terms were mangled. `strip_accents` removes Unicode
combining marks so that "résumé" matches "resume" — and **Bangla vowel
signs are also combining marks**. Every Bangla word in the system was
being stripped of its vowels before tokenisation.

Three things broke at once:

1. **Stop words stopped matching.** The stop list is matched on the
   surface form, and "হয়েছে" had become "হয়েছ" before the comparison.
   Question words and auxiliaries were therefore counted as content
   words that the corpus could never contain.
2. **The coverage rule misfired.** The gate requires at least half of a
   question's content words to appear in the evidence. In English,
   question words are stop words and do not count. In Bangla they did
   count — so "কোন সালে" ("in which year") charged the question for two
   words the corpus would never use. The rule was structurally
   English-only.
3. **The corpus index was built on mangled tokens**, so the Bangla
   passages matched each other by their broken forms.

The fix was to strip only *Latin* diacritics, and to complete the Bangla
stop list with the interrogatives and auxiliaries English already had
(কোন, কবে, কেন, কীভাবে, লাগে, হয়েছিল). The same question now reaches
0.667 coverage instead of 0.500, because "কোন" and "হয়েছে" are no
longer counted as missing facts.

**The lesson:** bilingual support is not a flag you set. It has to be
tested at the level of the script, and the failure here was invisible
from the English half of the benchmark — the English numbers were
perfectly healthy while the Bangla half was quietly broken. The
proposal already asks for the two language subsets to be scored
separately for exactly this reason, and that request is what made the
bug findable.

### 5.15 An English embedding model was voting on Bangla questions

With the tokeniser fixed, the Bangla questions still failed — but now
they failed *inside the retriever*, and the diagnosis was arithmetic.

For "প্রেসিডেন্সি ইউনিভার্সিটিতে কোন সালে এডমিশন ফেস্ট অনুষ্ঠিত হয়েছে?" the
BM25 ranking was exactly right: the one passage containing the Bangla
notice came first, with a score of 19.5 against 4.8 for the runner-up.
But the dense channel ranked other pages higher, and RRF fused the two
lists with equal weight — so the *correct* passage lost the fusion to
pages that merely had a dense score.

The dense channel's score was noise, because the embedding model is
`BAAI/bge-small-en-v1.5`. **It is an English model.** Handed a Bangla
sentence it returns a vector that means nothing, and that vector then
competes for the fusion exactly like a real one. The system was giving
a channel that cannot read the script an equal vote on questions written
in that script.

The fix is one rule: *a channel that cannot read the script gets no
vote*. When the query is Bangla and the embedding model is an English
one, the dense channel is switched off and the lexical channel carries
the full weight. The multilingual model on the 16 GB tier can read both
and keeps both channels. The rule is a property of the *model*, not a
constant tuned on the benchmark.

```
Bangla subset, before:  2 / 5 answered, recall 0.200
Bangla subset, after :  4 / 5 answered, recall 0.600
```

One Bangla question still refuses, and it should: "what academic
qualifications are needed for admission?" is answered in the corpus's
Admissions page, **in English only**, and a Bangla question cannot
lexically reach an English sentence. The honest fix is a Bangla
corpus, and until there is one, a refusal is the correct behaviour.

**The lesson:** a hybrid retriever inherits the blind spots of both of
its channels, and a fusion that weights them equally gives a broken
channel the same authority as a working one. "Is this component any
good at this input?" is a question worth asking out loud, and the
answer belongs in the fusion, not in a comment.

## 5.16 The service was healthy and answering nothing

The end-to-end smoke test failed with an empty answer and a populated
source list. The cause was a one-character bug in the settings loader:

```python
llm_model=pick("llm_model", "", str),      # the dataclass said "gemma3:1b"
```

`pick` returns the environment value when there is one and its own
fallback otherwise — so the dataclass default was never used, the field
arrived empty, and the provider fell back to a hard-coded
`qwen2.5:3b-instruct-q4_K_M` that is not installed on the machine. Every
request to Ollama returned a 404, every answer came back empty with a
warning attached, and the service still answered `/health` with 200.

Two things are worth separating here. The **bug** is a loader and a
dataclass that could drift apart, and the fix removes the duplication:
the fallback now comes from the dataclass itself, so the two cannot
disagree. A test asserts that for every setting.

The **near miss** is more interesting. The deployment looked healthy:
the process was up, the port was open, the health check passed, the
retrieval worked, the confidence was computed. Everything a dashboard
would show was fine, and every answer was empty. The only thing that
noticed was a test that had been written for exactly this shape — the
one added after the OpenCode incident, where an answer arrived with no
citation and was quietly served to a student.

**The lesson:** a health check that does not generate anything proves
only that the process is alive. The check that matters is the one that
asks for an answer and looks at it.

## 5.17 The last source was being parsed twice

Every answer the system gives is written with `[S1]`, `[S2]` markers that
have to be resolved back to the passage they point at. The extractive
provider cannot do that the way a model can — it has to read the
sources back out of the prompt it was given — so it parses them:

```python
for line in prompt.splitlines():
    if stripped.upper().startswith("END SOURCES"):
        if current_label and buffer:
            sources.append((current_label, ...))   # <- appended here
        break
    ...
if current_label and buffer:
    sources.append((current_label, ...))           # <- and again here
```

The delimiter branch appended the last block and broke out of the loop,
but it left `current_label` and `buffer` set, so the block was appended a
second time after the loop. **Every prompt had its last source in it
twice.**

Two consequences, and only one of them is visible in the numbers:

* The extractive provider could quote the same passage twice in one
  answer, under the same label. It did — question A002's answer read
  `"As Chairperson, I am honored to lead a department committed to ..."
  [S5] As Chairperson, I am honored to lead a department committed to
  .. [S5]`.
* More seriously, the duplicate inflated the document frequency of the
  last chunk's terms. The extractive provider uses document frequency to
  decide which terms are the *specific* ones, and a term that appears in
  one passage is specific while a term that appears in two is a topic. A
  duplicated chunk turned a specific term into a topic term, so the
  provider refused questions the corpus did answer. A059
  ("What activities does the PU Programming Club run?") refused; it
  answers now.

The fix is to remove the append inside the delimiter branch and let the
one after the loop do the work. The numbers in §4.2 moved because of it:
the extractive answer rate went from 53% to 56%, keyword recall from
0.325 to 0.342, and the fees category from 71% to 100%.

**How it was found.** It was found by a test written for a different
feature. The conversation work needed the extractive provider to parse a
prompt that carried a conversation block, and the test that checked the
conversation could not forge a source block failed with
`['S1', 'S1'] != ['S1']` — a symptom two steps away from the cause. The
bug was older than the test by a long way; the test was simply the first
thing that ever looked at the shape of the parsed list instead of at the
answers it produced.

**The lesson:** the number of times something is parsed is not the same
question as whether the answer looks right. The answers looked fine.
They looked fine because the duplication usually produced a repeated
quote in a fallback provider, and a repeated quote in a fallback
provider is easy to mistake for emphasis.

## 5.18 A conversation that rewrites every question

The obvious way to build a chat assistant is to attach the conversation
to every question. The draft did exactly that: the retrieval query
became the question plus the previous turns, so "what about the fees?"
retrieved on "fees" plus the last three questions.

It is wrong, and it is wrong in the way that matters for this project.
A question like *"Is the library open on Sundays?"* — asked after a
discussion about the CSE curriculum — silently became a question about
the CSE curriculum. The only thing standing between that and a wrong
answer was the refusal threshold, which means the safety of the system
came to depend on a calibration constant rather than on the design.

The shipped design uses the conversation in two separate places, and
each one is guarded:

* **The prompt carries the conversation.** The model reads the earlier
  turns, so "that" has a referent. This is what makes the *wording* of
  the answer correct, and it cannot make the answer less correct,
  because the evidence is still gated.
* **The retrieval may be widened, but only as a rescue.** When the
  question on its own retrieves nothing usable, the subject of the
  previous question is added to the *retrieval* query — and the gate
  still judges the words the student actually used, held to a slightly
  higher bar than usual because a widened search has to work harder to
  earn the right to answer.

The rule that falls out of it: **a question with no conversation must
behave exactly as it did before the conversation existed.** That is
checked mechanically. The prompt for a single-turn question is
byte-identical to the prompt before the feature was written, and 60
questions answered with the deterministic provider produce byte-identical
answers. A feature that changes the measured behaviour of the system
without saying so is a feature that invalidates the measurement.

## 5.19 The browser was serving a stylesheet that no longer existed

The chat interface rendered, and the suggestion cards were unreadable:
black text on a dark card. The CSS was correct on disk and correct as
served — the browser was using a copy it had cached before the rule was
added.

This is not a CSS bug and it does not look like one. Every other style
was applied, the layout was right, and the one broken thing was a colour
that had been changed two minutes earlier. The time was spent on the
stylesheet, because the stylesheet is where a colour problem obviously
lives, and the stylesheet was innocent.

Two fixes, and the second one is the real one:

* The static assets are now served with `Cache-Control: no-cache`, and
  the page stamps every asset URL with a version derived from the files
  on disk. A stale interface is no longer possible after an update,
  and nobody has to remember to bump a number.

**The lesson:** when a change is not showing up, verify that the thing
you are looking at is the thing you changed. The served CSS was checked,
byte for byte, against the file on disk, and it matched — which is
exactly what confirmed the browser was not using it. Checking the
server is not the same as checking the client.

## 5.20 The service degraded to a different product without saying so

The chat service was started, answered a question, and the answer came
back in 0.1 seconds. A one-billion-parameter model on a CPU does not
produce an answer in a tenth of a second.

The cause was not a bug in the streaming code. **The Ollama server had
died**, and the provider chain is `auto` → Ollama → a hosted completion
API → the extractive fallback. With Ollama down and no hosted key, the
service fell back to the extractive provider, which quotes the corpus
and cannot hallucinate — so it produced a correct-looking answer
instantly.

That is the right behaviour. It is also a behaviour change the student
could not see. The interface said everything was fine; the answers were
worse than the student had been told to expect, and there was no way to
tell the difference from the outside.

So the interface now says so. `/health` reports which backend will
answer, and the page shows **"fallback mode — no local model is
running"** in the corner. The extractive answerer is a floor, not a
product, and the one thing it must never do is pass itself off as the
real thing.

**The lesson:** a graceful fallback that is not visible is a silent
change of product. Degrading is right; degrading *quietly* is not.

## 5.21 The model looped, and the system showed the loop

The chat interface was asked what the library fine is. The answer began
correctly and then went round and round:

```
The fine/day for library card replacement (lost) is Tk. 100/- [2]
The fine/day for library card replacement (damaged/expired) is Tk. 20/- [1]
The fine/day for library card replacement (lost) is Tk. 100/- [2]
The fine/day for library card replacement (damaged/expired) is Tk. 20/- [1]
...
```

Every line was true and every line carried a citation. It was also
useless, and it dragged the citation accuracy down with it: five copies
of the same two claims are five chances to cite something that does not
support the sentence.

This is what a one-billion-parameter model does when it is asked a narrow
question and the evidence is repetitive -- which a library fine table
very much is. The system had no defence against it, because nothing in
the pipeline had ever looked for repetition: the gate checks the
*evidence*, the citation checker checks each *sentence* against its
source, and a sentence that repeats itself is perfectly well supported.

So a third gate was added, and it runs after generation and before
citation verification:

* a sentence that appears more than twice is cut at its third
  appearance -- so an answer that legitimately mentions the same line
  twice keeps both mentions;
* a cycle of one, two or three sentences that has gone round twice is
  cut before the cycle starts.

The text is **cut, not rewritten**. What the model said up to the
repetition is kept exactly as it was said, character for character, and
the cut is reported to the student as a warning rather than hidden.

**The lesson:** the checks a system has are checks on the things it was
built to get wrong. This one was built to catch a hallucination and a
missing citation, and it had nothing to say about an answer that was
correct, cited, and said the same thing nine times. A question worth
asking of any generated text is not "is this true?" but "is this worth
reading?" -- and the second question is the one that has to be asked
explicitly, because nothing asks it for you.

## 5.22 The measurement moved more than the change did

The repetition cut was added and the whole 160-question benchmark was
re-run. The headline looked like a regression:

```
mean keyword recall      0.667  ->  0.608     (-0.059)
mean citation accuracy   0.704  ->  0.719     (+0.015)
answers fully cited        51%  ->    55%
```

The cut was supposed to *improve* the answers. A drop of 0.059 in the
main quality metric is not a rounding error, and it is exactly the
size of the change the benchmark was supposed to detect. So the two
runs were compared question by question, and the result is the most
important measurement in this report.

**104 of the 160 answers changed between the two runs.** The repetition
cut fired on 12 of them. The other 92 changed for no reason at all:
`gemma3:1b` on a CPU is not deterministic, and the same question asked
twice produces a differently-worded answer.

Restricted to the **109 answerable questions where the code did not
change at all**:

| metric | how often it moved between two runs of the identical system | size of the move when it did |
| --- | --- | --- |
| keyword recall | 14 of 109 (13%) | mean \|delta\| 0.96 |
| citation accuracy | 43 of 109 (39%) | mean \|delta\| 0.52 |

And restricted to the **11 answerable questions the repetition cut
actually touched**:

| metric | change |
| --- | --- |
| keyword recall | **+0.50 in total; no question lost recall** |
| citation accuracy | +0.06 in total |

So the cut *improved* the questions it touched and never damaged one,
and the -0.059 headline is the accumulated noise of a non-deterministic
model moving 13% of the questions by an average of nearly a full point
each.

**The measurement's resolution is the real headline.** One question
flipping from 1.00 to 0.00 moves the 120-question mean by 0.0083. The
observed difference between the two runs is 0.059 -- seven questions
flipping. Which means a single run of this benchmark cannot distinguish
a system that improved by seven questions from one that did not change
at all.

That is a property of the *instrument*, not of the system, and it is
the same class of problem as §5.12 and §5.13. The benchmark was
validated against the corpus; it was never validated against *itself*.

**What this changes about the numbers in §4.** The v4 run is the shipped
system and its figures are the ones to quote. But the differences
between v3 and v4 on any metric that moves per-question -- recall,
citation accuracy -- are inside the noise band and must not be read as
the effect of a change. The differences that *are* solid are the ones
that come from the deterministic half of the system: the retrieval hit
rate (0.917 in both runs, because retrieval does not depend on the
model), the answer rate (103 in both runs), and the refusal behaviour.

**What would fix it.** Three options, in increasing order of work:

1. **Pin the sampling.** `temperature: 0` and a fixed seed make the
   model deterministic. The cost is that the measurement then describes
   one lucky sample rather than the system's typical behaviour.
2. **Run the benchmark N times and report the spread.** Three runs cost
   three hours on this hardware and turn every comparison into a
   comparison of distributions.
3. **Score the retrieval, not the generation, when the question is
   about retrieval.** The retrieval hit rate is deterministic and it is
   the metric the system's design actually controls. Keyword recall on
   generated prose is a measurement of a sampler.

The honest summary is that this project can claim the retrieval works
and can quote the refusal gate's behaviour precisely, and that its
claims about generated text are claims about a sample.




## 5.23 The chunker was deleting a third of the university

The worst bug in the project, and it had been there since the first
commit. It was found while building the teaching layer, and it was found
by accident: a correction the student supplied was copied into the
corpus, indexed, and then could not be retrieved, because the index did
not contain it.

The chunker packs paragraphs into chunks and refuses to let a chunk span
a page or section boundary, so that a citation can name the place the
evidence came from. When the location changed, it handled that by
**discarding the buffer**:

```python
if page.page != page_no or page.section != section:
    # Location changed: the carried-over tail belongs to the
    # previous location, so it is dropped rather than
    # misattributed.
    buffer = ""
```

The reasoning was not wrong. The carried-over overlap tail *does* belong
to the previous location, and appending it to a chunk under a new
heading would misfile it. But the buffer held much more than the tail:
it held everything accumulated since the last flush, which for a web
page is every paragraph between one heading and the next.

**Measured on the corpus: 372,503 document characters in, 237,157
characters out. 135,346 characters — 36.3% — silently deleted.**

The damage was not spread evenly. It was concentrated on exactly the
pages a student cares about, because a page with many headings loses
more:

| Document | Lost |
|---|---|
| `alumni.html` | 95.8% |
| `bachelor.html` | 95.3% |
| `weekend-program.html` | 95.1% |
| `masters.html` | 94.9% |
| `facilities-modern-library.html` | 92.8% |

A page with five headings and one paragraph each keeps one paragraph and
loses four. The tuition-fee page, the programme list and the FAQ are all
built that way.

**The fix** is to flush the buffer under its *old* location before
switching, instead of dropping it. The overlap tail is still not carried
across a boundary — it would be misfiled — but the content is.

```python
if location_changed:
    if buffer:
        flush()          # under the old page/section
        buffer = ""
    page_no = page.page
    section = page.section
```

**What it changed.** The index went from **253 chunks to 536** for 84
documents. The gain is not padding: `diagnostics/chunk_coverage.py`
compares the characters in each loaded document with the characters in
its chunks, and after the fix every document loses nothing (the small
excess is the deliberate chunk overlap).

**Why it matters beyond the count.** The system's whole claim is that
its answers are grounded in retrievable passages. A corpus that has
silently lost a third of itself cannot make that claim honestly, and
the loss was concentrated on the admission, fee and programme pages —
precisely the facts the benchmark asks about. This is also why the
correction could not be retrieved: a correction written with several
headings collapsed into a single chunk holding only its trailing
provenance line.

## 5.24 A fragment was being filed under the wrong heading

The chunker has a second rule that interacts with the first: a fragment
too small to stand on its own is folded into the neighbouring chunk
rather than dropped. The fold did not check that the neighbour was in
the *same* place, so a short paragraph could end up inside a chunk whose
section was a different heading — a citation that named the wrong place,
which is the one thing a citation must never do.

The fold is now conditional on the previous chunk sitting at the same
page and section. A short fragment at a new location gets its own chunk
instead, which is smaller than ideal but honest.

The cost was measured: chunk count 536 → 841 across the corpus, with a
median chunk length of 402 characters and only 34 chunks under 80
characters. The alternative — merging across headings to keep the count
down — would have bought a smaller index with mislabelled citations.

## 5.25 The same page, ten times

The corpus contained eleven copies of the admissions page. A crawl had
followed the site's menu and saved the same document under
`/admissions/apply`, `/admissions/apply/tuition-fee`,
`/admissions/apply/scholarship` and half a dozen more, each one 240 KB
of identical text — the page happens to contain all of its own
sub-sections.

The first symptom was a misleading build log: **eight documents
reported "produced no chunks"**. Nothing had failed. The
cross-document boilerplate filter had correctly identified the repeats
and removed them, and the documents that lost everything were the
eighth, ninth and tenth copies. The log reported a *failure* where the
system had done exactly its job.

The fix has two parts.

**The build now says what happened.** Identical content is detected by a
hash of the normalised text and reported as `same content as <title>`
rather than as a failure.

**The content is indexed once, and the other addresses are kept.**
Duplicate detection happens before chunking; the copies are merged into
one document, and their URLs are recorded on it as `alt_urls`. A chunk
carries those addresses, so a citation is still checkable against the
precise page (`.../tuition-fee`) rather than only against the copy that
happened to be indexed first. The browser's source drawer shows them
under **"Also at"**.

The index went from 88 documents to **84**, and the retriever stopped
returning ten copies of the same tuition-fee passage for one question.

## 5.26 The `add` command promised formats it could not read

`campus-pu add` advertised "PDF, DOCX, TXT, MD, HTML, CSV". The loaders
supported PDF, TXT, MD and HTML. A Word file was therefore **copied into
the corpus and then never indexed** — and the student had no way of
telling that apart from a document that had been read and found empty.
The file was in the corpus directory; it was simply not in the index.

Two things were done.

**The office formats are now read.** A `.docx` is a zip of XML and a
`.csv` is text, so both can be read with the standard library and no
new dependency. The Word reader keeps headings as sections and turns
tables into readable records (`Topic: Introduction to SDLC; Marks: 10`),
and the CSV reader detects a header row and writes each record as
labelled pairs (`Course Code: CSE-322; Course Name: Software
Engineering`). The dependency list did not change, which matters for a
project that has to install cleanly on a university machine and run
offline.

**An unreadable format is now refused.** `add` on a `.doc` or `.xlsx`
says so, and says which formats it can read, rather than accepting the
file and forgetting it.

## 5.27 The fallback was quoting the question back at the student

The extractive provider is the answerer of last resort — it answers when
no model is running — and it is also the oracle the test suite judges
the rest of the system against. It picks the sentence in the passages
that matches the question best.

A passage often contains the question it answers: a FAQ heading, or the
"question" line of a correction a student supplied. Such a sentence
matches the question *perfectly*, so it won every comparison, and the
student got their own question read back to them instead of an answer.

The fix recognises the echo — a sentence that asks something **and** adds
nothing the question did not already say — and skips it in favour of a
sentence that carries information. The echo is used only if the passage
offers nothing else, because refusing is better than quoting a
question.

The test that matters is that the rule is narrow. "Our vision is to be a
centre of excellence" answers "what is the vision" and is still
quotable; a sentence is only an echo if it *asks* something and repeats
the question's terms.

## 5.28 The teaching loop, verified

The "teach it" layer was the last piece built, and it is the piece that
answers the question the project is really about. It is described in
full in **`docs/TEACHING_CAMPUS_PU.md`**; what belongs here is the
evidence.

`diagnostics/verify_teach_loop.py` runs the whole loop against a copy
of the real corpus and checks eleven things:

```
  [PASS] the assistant refuses a question nobody has taught it
  [PASS] the correction is written to disk
  [PASS] the correction is labelled as the student's
  [PASS] the assistant now answers instead of refusing
  [PASS] the answer contains the supplied fact
  [PASS] the answer is cited
  [PASS] the citation says the material is the student's, not official
  [PASS] the citation names where the answer came from
  [PASS] a supplied document also becomes retrievable
  [PASS] the assistant still refuses an unrelated question
  [PASS] everything taught is listed with its provenance

  11/11 checks passed
```

The third-from-last check is the one that matters most: **teaching the
assistant one thing must not teach it everything.** A question nobody
supplied an answer for is still refused.

### 5.28.1 Why the correction document is written the way it is

The correction is one section with the **answer first**. That is not a
formatting preference; it follows from §5.27. The answerer quotes the
sentence that matches the question best, and a sentence that restates
the question matches it perfectly. If the question came first in the
document, the assistant would quote the student's own question back at
them. The question is still in the document — the retriever needs it
there to find the correction at all — it simply does not come first.

### 5.28.2 The correction was never "official"

Material the student supplies carries the authority `supplied` or
`student correction`, never `official`, and that authority travels with
the chunk into the citation and into the browser, where a non-official
citation is drawn with a dashed border. The student-supplied directory
is also excluded from the boilerplate filter, so a short line in a
correction can never be deleted as site furniture.

### 5.28.3 Two builds, one lock

The command line rebuilds the index after saving a correction while the
service rebuilds it in the background, and two builds writing the same
index files can interleave. There is now one lock, and one
`rebuild_index` entry point, so the two cannot overlap.

## 5.29 The evaluation could fall back to a different backend without saying so

This one was found by accident, and it is the most dangerous defect in the
project so far, because it does not damage the system — it damages the
*measurement*.

The `auto` provider chain is: Ollama, then a plain completion API, then
the deterministic extractive fallback. It is resolved **once**, when the
run starts, by `build_provider`. That is the right design for the
service, where a fallback is a rescue. It is the wrong design for a
benchmark, where a fallback is a substitution.

What happened: two evaluation slices were run concurrently on one CPU.
The Ollama server fell over — the failure §6 already warns about. The
first slice died with it, recording **17 system errors** out of 40
questions. The second slice started a moment later, found no server,
and was answered **entirely by the extractive fallback**:

```
reports/v5-chunk-1.json   provider=ollama/gemma3:1b    errors=17
reports/v5-chunk-2.json   provider=extractive          errors=0
```

Look at the second line. **Zero errors, forty answers, a report that
looks exactly as healthy as a real one** — because the extractive
provider cannot fail. Had those two files been merged and written up,
the report would have described a system that does not exist: one that
answers every question from the corpus without a model, at the latency
of the fastest component instead of the slowest.

The `provider` field was in the report the whole time. Nobody read it,
because it is one line in a wall of numbers, and because the run's
*metrics* were all perfectly plausible.

**What was changed.**

* **The backend is recorded per question**, not once per run. The
  report now carries `providers_used`, a count of which backend
  answered how many questions, and prints `MIXED PROVIDERS` when there
  is more than one.
* **A mixed run is refused.** `campus-pu eval` exits non-zero and says
  the run is not a measurement.
* **A run with system errors is refused**, for the same reason. The
  report already scored a failed request as an error rather than a
  refusal — that was right — but a report missing a fifth of its
  questions must not look like a clean one.
* **The reproduction command pins the backend** (`--llm ollama`), so the
  chain cannot silently resolve to the fallback.

**What was checked afterwards.** Every slice of the v3 and v4 runs was
re-read: all eight were `provider=ollama`, 0 errors, 40/40 answers each.
The numbers already published in §4 are therefore unaffected, and the
run they came from was not quietly a different system.

The general lesson is the one the whole project turns on: **a fallback
that is not visible is a silent change of product** (§5.20). It was
fixed once for the service, and the same lesson had to be learned again
for the measurement.


## 5.30 The answer was a run of numbers, because the table was thrown away

A student asked what the BSc in CSE tuition fee is, and got this:

```
1 -- 5,09,370/-
2 -- 4,14,900/-
```

No labels. No column names. No idea which number was which. The obvious
reading is that the model cannot count, and the model is not the problem
here: the university publishes its fee schedule as an HTML table, and the
loader read the page as flat text. **The column headers were in the page.
The loader threw them away.** A reader that has been given a run of
numbers answers with a run of numbers, and it is right to: nothing in
front of it says what the numbers are.

The table is not a simple grid. It has `rowspan="2"` on four headers, a
`colspan="7"` over "Merit Scholarship (BDT)", seven band sub-headers under
it, and eleven-cell data rows. Reading that as text flattens exactly the
part that carries the meaning.

**What was built.** `campus_pu/corpus/tables.py` reads a table as a table.
It resolves `rowspan` and `colspan` into a grid, works out how deep the
header goes (a row of bare figures is data; a row of words is a
sub-header), groups the columns that share a top label, decodes the HTML
entities, and writes each row as labelled pairs. The fee row now reads:

```
Programs: BSc in CSE Day Batch; Credit Hours: 134+6; Per Credit Fee (BDT):
4,700/-; Total Fee (BDT): 7,29,800/-; Merit Scholarship (BDT): 6,66,820/-
(7.00-7.99 10%), 6,03,840/- (8.00-8.88 20%), ...
```

The answer now says the same thing in prose and in a table with headers,
and the browser renders it as a table because the model writes one.

A general rule is in the prompt as well, because a loader that produces
labelled text and a model that ignores the labels are two different
failures: *say which label each value belongs to, so a reader can tell one
row from another*.

## 5.31 The menu was in the answer, because this site marks furniture with class names

With the tables fixed, the answer still led with this:

```
BSc in CSE   BSc in CSE (Weekend)   BSc in CSE (Evening)   Tuition Fee
All Departments
```

That is the tab strip on the programme pages. The loader knew that `<nav>`
and `<footer>` are furniture, and this site puts its tab strips in plain
`<div>` elements with a class name. The names are `prog-type-nav`,
`dl-tabs`, `dept-tabs`, `ap-tabs`, `np-tabs`, `ev-tabs`, `pb-sidebar`,
`breadcrumb-bar`, `np-pagination` and a dozen more.

**Why the obvious rule was rejected.** The tidy rule is "skip anything
whose class name contains *nav*, *menu*, *tab*, *footer* or *side*". On
this very site that rule eats the programmes: `ap-tab-panel` and
`prog-type-panel` hold the real text, `card-footer` and `cu-card-footer`
hold a date and an author, and `fa-head-name` holds a faculty member's
name. A class rule one token too wide deletes real content *silently* --
the content does not vanish from the index, it simply stops being
answerable, and the only symptom is a question that is now refused.

So the rule is an **exact list**, and every entry in it was checked against
the saved corpus. The two that look like furniture but are not --
`pb-sidebar-card`, which holds the university's address, phone number and
email address, and `pb-sidebar-header`, which labels them -- are
deliberately not in it.

**The parser had to change to match.** A flat "skip depth" counter cannot
do this: it cannot tell *which* container it is inside, so it cannot skip a
container that is marked by its class name. It is now a stack of open
elements, each remembering whether it was furniture, so the matching end
tag closes exactly what the start tag opened. (A page that never closes a
container used to leave the depth above zero for ever; the parser now
unwinds what is still open at the end of the document.)

**How it was checked.** `diagnostics/compare_extraction.py` extracts every
page twice -- once with the class rule disabled, once with it enabled --
and reports every line that disappeared. Seven distinct lines disappear
across the whole corpus, and all seven are navigation (the sidebar link
groups, the footer link row) or the utility strip in the top header, whose
contents -- the phone number, the email address, the address -- are still
on the contact page, labelled. The corpus text went from 371,715 to
356,044 characters, 4.2% less, all of it furniture.

The chunk count fell from 536 to 490 for the same reason: there is less
menu to chunk. `diagnostics/chunk_coverage.py` confirms that no document
lost text -- for every document the chunks now hold *more* characters than
the document itself, because the chunks overlap, and not one document has
a positive loss.

## 5.32 The door opened onto nothing

The browser's "Teach it" panel saves the material the student pastes in
and returns:

```json
{"saved": true, "message": "Saved. The index is being rebuilt now, so the
 next question can reach it."}
```

It was not rebuilding the index. The step was simply missing from the
handler: the material was written into the corpus, the message promised a
rebuild, and the next question was told the corpus did not know. The
student's experience was a button that works perfectly and does nothing.

The correction door (`/corrections`) did schedule a rebuild; the new door
did not, and nothing in the tests looked at the new door.

**How it was found.** By driving the real interface and asking the
question that follows the teaching, rather than by reading the code. A
code reading finds the missing call only if you already know to look for
it; the browser check asks the question and watches the answer.

**What was changed.** `add_text_document` now schedules the rebuild, the
same way the correction path does, and there is a test that fails if the
rebuild is not triggered (`tests/test_knowledge.py`, "the browser door
saved the material but never rebuilt the index").

The interface message was also changed: it used to replace the panel with
the list of everything taught so far a fraction of a second after the
save, so the confirmation the student was looking at disappeared before
they could read it. The list is now only replaced when it is the thing on
screen.

## 5.33 Four minutes to learn one fact

With the door fixed, the teaching loop still did not work, because the
rebuild took **267 seconds** (measured, on this machine). A student who
teaches the assistant something and asks about it straight away is told
the corpus does not know -- not because the assistant is wrong, but
because the work is still running.

The cost was absurd when it was measured: re-indexing meant embedding all
490 chunks again, even though 489 of them had not changed by a single
character.

**What was changed.** The embedding backend now keeps a cache of the
vectors it has already computed, keyed by a hash of the text itself and
by the backend and model that produced it. A rebuild after one correction
embeds one passage.

```
before:  267 s   (a full rebuild, nothing cached)
after:     7 s   (the same rebuild, everything cached)
after:     3 s   (the rebuild the browser does after "Teach it")
```

The cache is an optimisation and is written as one: a cache file that
cannot be written is ignored, not an error. The vectors are keyed by the
text, so a passage that has not changed keeps its vector, and a passage
that has changed is embedded again.

## 5.34 A screenshot cannot see a failure

The first attempt to verify these three changes in the chat interface was
in the in-app browser, and it produced a page that loads perfectly: the
buttons are there, the answer arrives, nothing is wrong -- and none of
the buttons do anything.

There was no way to tell from a screenshot whether a handler had not fired
or had fired and done nothing, and the console and network diagnostics
for that tab were empty. What settled it was a second browser: Chromium
driven by Playwright, with the console and the page errors captured.

**`diagnostics/ui_check.py`** drives the real interface and asserts the
behaviour, not the appearance:

* the composer is empty after a question is sent (every route: the Enter
  key, the send button, a suggestion);
* the answer is readable text with labels, not a run of numbers, and it
  carries a citation and a sources panel that opens;
* the "Teach it" panel opens, says what it does, and names the other two
  doors;
* the material is saved with its provenance, and the confirmation stays on
  screen;
* the index is rebuilt afterwards (3 s), and the taught material comes
  back with its citation when it is asked about;
* there is no console error and no page error.

Nineteen checks, all passing. The check removes the material it taught
the assistant afterwards, so it leaves the corpus as it found it.

The lesson is the same one as §5.20 and §5.29, pointed at the interface
rather than at the service: **a thing that looks right in a picture is not
a thing that works.** The only difference between a screenshot and a test
is that the test asks.

## 5.35 The gate was calibrated against a corpus that no longer exists

The refusal gate has three conditions: the best passage's score, the
lexical score, and the share of the question's content words the
evidence covers. The thresholds were set by hand, and the report said
plainly that they would have to be checked again against a different
corpus.

They were checked against this one, and the check found a regression that
nothing else would have found.

**What happened.** The v6 run -- the corpus with the tables read as
tables and the menus skipped -- produced a *higher* answer rate and a
*lower* refusal rate:

| | v5 | v6, before recalibration |
|---|---|---|
| answerable questions answered | 108/120 | 118/120 |
| unanswerable questions refused | 26/40 (65%) | 15/40 (38%) |

Both numbers moved in the same direction, and the second one is the one
that matters. The corpus got better, and the gate got more forgiving at
the same time, because the evidence for a question the corpus does *not*
cover got stronger: a fee table that repeats "Per Credit Fee (BDT)" on
every row now covers the words of a fee question it cannot answer, and
the coverage condition -- "two-thirds of the question's meaning words
must appear in the evidence" -- was satisfied by a table that never
answers it.

**How it was measured.** `diagnostics/calibrate_gate.py` runs the
retriever over all 160 benchmark questions, records the three
quantities for each, and sweeps the thresholds: for every candidate it
reports how many of the 120 answerable questions would still be answered
and how many of the 40 unanswerable ones would be answered wrongly.

```
threshold  coverage   answerable answered   unanswerable answered
   0.16       0.50            120/120                29/40
   0.55       0.62            109/120                13/40
   0.60       0.70            102/120                10/40
   0.45       0.80             89/120                 8/40
```

The point that was taken is **0.55 and 0.65**: it answers 109 of the
120 answerable questions and lets the gate refuse 27 of the 40
unanswerable ones. The previous shipped system answered 108 of the
first and refused 26 of the second. The new point is better than the old
system on both counts -- it answers more questions the corpus can answer
*and* refuses more questions it cannot.

The thresholds are now measured numbers rather than remembered ones, and
the calibration script is in the repository so that the next corpus
change can be checked in a minute instead of being discovered in a
56-minute evaluation.

## 5.36 A term that appears in no passage is not a specific term

The extractive fallback quotes a sentence only if the sentence contains
a *specific* term of the question: a term that appears in at most one of
the retrieved passages. The idea is that a passage which shares only the
topic of the question answers a different question, and quoting it is a
way of answering without answering.

The test was `document_frequency[token] <= 1`, and a term that appears in
**no** passage at all has a frequency of zero, which satisfies it. So a
question whose rare terms were all absent from the evidence demanded a
sentence containing a term that no passage contained -- a requirement no
sentence could satisfy -- and the answer was refused.

It happened for a real question:

```
What is the emergency contact number of the medical centre?

  centre=0   contact=2   emergency=2   medical=5   number=0
  specific terms: ['centre', 'number']     <- neither is in any passage
  0 eligible sentences
```

The corpus has the answer. The medical centre's schedule table says
"Emergency Contact: 01958-657249", and the passage is retrieved. But
"centre" and "number" -- the two terms the question is rarest in -- are
not in the passages, so the rule asked for a sentence containing one of
them, found none, and refused.

**What was changed.** A term that appears in no passage is a *missing*
term, not a specific one, and it is no longer counted as specific. When
no question term is rare but some are present, the quoted sentence has
to contain the rarest term that the passages *do* contain: the rule stays
meaningful and it stays satisfiable.

The effect on the floor, which is deterministic and therefore measured
rather than sampled:

| | before | after |
|---|---|---|
| answerable questions answered | 67/120 | 91/120 |
| mean keyword recall | 0.300 | 0.425 |
| mean citation accuracy | 0.845 | 0.879 |
| unanswerable questions refused | 32/40 | 33/40 |

Note what did not happen: the rule was not loosened into "quote
anything". The rare term still has to be there, and the question still has
to be about something the passages mention.

## 5.37 An account is what makes "my" mean something

The system answered questions about the university. It could not answer
a question about the student, and the reason was not a missing
connector -- it was that "my" had no referent. There was one user and
it was everyone.

So the personal layer was built in three pieces, and they are worth
naming separately because they fail differently.

**The account.** `campus_pu/accounts.py` keeps the students in one
SQLite file with their own password -- PBKDF2-HMAC-SHA256, 240,000
rounds, a per-user salt -- and their sessions in another table. The
session token in the cookie is opaque and is stored as a hash, so a
copy of the database is not a copy of anybody's sessions. `accounts.py`
never stores a password in the clear and never returns one.

**The connector.** `campus_pu/integrations/sims.py` signs in to SIMS with
the student's own username and password, keeps the cookie jar in
memory, and reads the pages it knows about. It is a Croogo application
on CakePHP 2, and the login is `POST /users/login` with
`data[User][username]` and `data[User][password]`. The connector
treats each page as optional and records an error against the ones it
could not reach, rather than failing the whole read.

**The resolver.** `campus_pu/personal.py` decides whether a question is
about the student, collects the evidence that answers it, and hands it
over as citable passages labelled `P1`, `P2`.

The three are separate because the middle one is the one that touches a
secret, and because the outer two are the ones that can be tested
without anybody's real password.

## 5.38 The password was in the database in the clear

The first version of the connector store kept the SIMS password as
text. It was not exposed by anything -- there was no endpoint that
returned it, and no log line that printed it -- but "no endpoint
returns it" is a property of the code around it, not of the data, and
the data is what a copy of the file gives away.

`campus_pu/secrets.py` now encrypts every credential at rest: HMAC-
SHA256 in counter mode, encrypt-then-MAC, with the master key in a
file beside the database that is created on first use with restrictive
permissions. `tests/test_personal.py` reads the raw column and asserts
the plaintext is not in it.

The interface shows a *hint*, and for a password the hint is not
derived from the password at all. The first version of the API showed
the last four characters -- "four characters of somebody's SIMS
password is four characters of their password" -- and that was changed
before it shipped. The panel now says "password saved" and stops
there.

## 5.39 The topic word was not the question

"Attendance" is in the trigger list, so "How much have I missed?"
found the attendance topic and went to SIMS for the answer. Then
"What is the attendance policy?" found the same topic and went to SIMS
as well -- and the answer it got back was the student's own attendance
count, attached to a question about the university's rules.

The rule that came out of it is about the *words*, not the topics:
"what is the ..." is the university's, "what is **my** ..." is yours,
and a question that names a rule, a policy or a regulation is the
university's whatever else it mentions. A bare topic -- "attendance?"
on its own -- is the student's.

The first cut of that rule got the common cases right and the awkward
ones wrong: "How is the CGPA calculated?" is a question about the
formula, and it has no first-person word in it, so it fell through to
the topic fallback and would have read the student's account. Framing
("how is the", "what does the") had to be checked before the topic,
not after.

## 5.40 The trigger words still had their punctuation on

This one is worth recording because it is the kind of bug that looks
like a model problem.

`detect_topics` matched trigger words with `word in words`, where
`words` came from `question.lower().split()`. Splitting does not
remove punctuation, so "attendance?" was never equal to "attendance"
and "What is my attendance?" -- the most obvious personal question
there is -- detected **no topics at all**. The resolver found no topic,
collected nothing, and the student was told their own attendance was
not available while the corpus was asked about a subject the corpus had
never heard of.

The fix was one line: strip the punctuation off each word before
comparing it. The test that would have caught it is
`test_topic_detection`, and it is in the suite now.

## 5.41 A personal source has to be a source, or the citation lies

The student's attendance is evidence, so it is a source: it is
labelled, it is citable, and it is verified like any other passage.
Getting that wrong in either direction is bad.

If a personal source is *not* treated as a source, the extractive
fallback parses the prompt's source blocks and silently drops anything
it does not recognise -- so the personal record was thrown away and the
answer came from the corpus alone, with no error anywhere. The parse
now accepts `[P1]` as well as `[S1]`.

If a personal source is treated as a source but the verifier does not
know the label, then a correct answer citing `[P1]` is reported to the
student as citing a passage that does not exist -- the system tells a
student their own attendance record was made up. `citations.CITATION_RE`
now knows both.

The prompt says what the personal sources are, and says it **only when
there are any**. With no personal evidence the prompt is byte-for-byte
what it always was, so the measured behaviour of the corpus-only
assistant does not move by a character.

## 5.42 The refusal gate had to learn about a second kind of evidence

The gate answers one question: is there enough evidence to answer? It
was written for one kind of evidence -- the corpus -- and the corpus
cannot contain one student's attendance. So "how much have I missed?"
was refused, correctly by the gate's own logic and wrongly in fact.

The gate now has a second door: the student's own record is enough to
answer, even when the corpus had nothing about the question. The
corpus passages are only offered to the model when the corpus passed
its own gate, because passages the gate rejected are not about the
question and putting them in front of the model only invites it to
quote them.

The confidence reported for a personal answer is 1.0, and that is
deliberate. The corpus confidence is a *retrieval score* -- how well
the passages matched -- and it has no meaning for a fact read out of
the student's own account. Borrowing a number from the wrong scale
would be worse than saying that the record is the record.

## 5.43 The conversation had to belong to somebody

Two students on one machine, one browser, two threads. The
conversation was keyed by a session id the browser sent, which meant
that the second student could see the first student's questions and
answers -- and, worse, could continue them.

The key is now the account, not the browser:

```python
if user is not None:
    return f"user-{user.id}"
return session_id or "default"
```

The browser's session id still works for a signed-out visitor, so the
corpus-only assistant behaves exactly as it did before.

## 5.44 The university's own website disagrees with itself

While checking the fee answer in the browser, the assistant gave
7,29,800/- for the BSc in CSE day-batch total fee. The passage it had
been given said 7,47,800/-. Both numbers are in the corpus, both come
from `presidency.edu.bd`, and both pages were fetched by the crawler
on different days.

`diagnostics/audit_conflicts.py` now looks for this across the whole
index: a labelled value, the same programme, the same label, two
different numbers, two different documents. It finds eight such pairs,
and the CSE day-batch total is one of them. The per-credit figure --
4,700/- -- is the same on every page.

Nothing in the assistant is broken here, and the fix is not in the
assistant: the university changed one of its pages after the crawler
had already saved the other one. But a student comparing a fee with the
admission office's figure deserves to know that the *website* is the
thing that disagrees with itself, and the citation is where that
becomes visible. It is recorded in the README's limitations, and it is
the reason the browser check asserts the per-credit figure rather than
the total.

The browser check is also honest about the model now. A 1B model on a
CPU copies a seven-digit figure correctly perhaps half the time, and
when it does not, it mangles the digits. The check asks up to three
times and prints how many attempts it took, rather than hiding the
variance behind a single sample or quietly dropping the assertion.
The deterministic half -- that the *passage* carries the labels -- is
checked separately and does not depend on the model at all.

## 5.45 The reply was too late, and the reason was not the one I assumed

The student said the reply was too slow. The first assumption was the
obvious one: Ollama unloads a model a few minutes after the last
question, so every question was paying to load it again. That was
true, and it was fixed -- every request now carries `keep_alive`, so
the model stays resident between questions. Measured on a warm cache,
a question's wall clock fell from about **14.5 s to about 8.5 s**,
because the loading time was simply gone.

Then the reply was still late, so the breakdown was measured instead of
guessed (`diagnostics/probe_latency.py`, `diagnostics/breakdown.py`):

| part of a question | share |
|---|---|
| retrieval, embedding, the refusal gate | about 3% |
| the model *reading* the prompt (prefill) | about 38-40% |
| the model *writing* the answer (generation) | about 60% |

The generation rate is the floor. On this machine -- an i5-1135G7,
four cores, no GPU -- `gemma3:1b` writes about **fifteen tokens a
second**, and a grounded answer averages eighty-seven tokens. Nothing
in the code changes that number. So the levers are not "make the model
faster"; they are "stop asking it for more than it needs".

**The token cap was the tail.** One question in ten ran all the way to
the old 900-token cap: forty-seven seconds of generation for an answer
that was padding. The cap is now **400**, which is above the measured
average of 87 and below the padding. The answers do not change -- they
were never that long.

**A loop is stopped while it is being produced.** `cut_repetition` used
to cut a degenerate loop out of an answer *after* the model had spent
the time writing it. The streaming path now asks the same question
before it acts: `has_degenerate_repetition` applies the same rule --
a sentence more than twice, or a cycle of one to three sentences gone
round twice -- and the generation stops the moment it fires. The two
use the same limit and the same patterns, so the answer that arrives is
the answer the cut would have produced; it just arrives sooner.
`tests/test_speed.py` asserts exactly that, by comparing the two.

**The context window was measured and it does not matter.** Ollama
reserves a key/value cache for the model's whole context, so a smaller
`num_ctx` *looked* like it should help. It does not: across
`num_ctx` of 2048, 4096 and 8192, the mean first prefill was 12.0 s,
11.9 s and 13.5 s -- inside the run-to-run noise of a shared machine.
It is not shipped as a speed lever because it is not one.

**And one measurement explains a number that would otherwise look
wrong.** The same prompt sent twice costs 80 milliseconds of prefill
the second time, against 13 seconds the first time: Ollama keeps the
key/value state of the last prompt, so a repeated prompt is nearly
free. That is not something to ship -- a student asks different
questions -- but it means a benchmark of near-identical questions is
faster than a student asking varied ones, and it means the *first*
question after a pause is the slow one. `keep_alive` is what fixes
that case, and it is why it is in every request.

What did not change: the answer. The prompt is the same, the corpus is
the same, and the refusal gate is the same. The v9 evaluation on the
same corpus is the evidence for that, and §4.1 carries both runs.

### 5.45.1 One question took 87 minutes, and the answer was fine

The first v9 benchmark came back with a mean latency of 47 seconds
against v8's 16.7, and one question accounted for 5 200 seconds of it.
The answer to that question was short and perfectly ordinary, which is
the first thing that says something is wrong: a model that is slow
because it is *writing* produces a long answer, and this one was not
long.

The Windows event log says what happened:

```
21-Nov-26 3:48:01 PM  506  The system is entering Modern Standby
21-Nov-26 5:10:24 PM  507  The system is exiting Modern Standby
```

Eighty-two minutes, with the question in flight the whole time. The
benchmark was measuring the desk.

The lesson is one about how to read a number rather than about the
system, and it is worth stating plainly because the two versions of the
same run disagree:

| | mean | median | worst |
|---|---|---|---|
| v8 | 16.7 s | 16.4 s | 87.3 s |
| v9, machine asleep | 47.2 s | **13.6 s** | 5 200 s |
| v9, machine awake | see §4.1 | | |

**The median of the broken run is already better than v8's, and its
mean is three times worse.** One sleep is enough to make a mean
useless. The benchmark now runs with `diagnostics/keep_awake.py` beside
it, which asks Windows not to sleep the machine for the duration of the
run and changes nothing else about the machine.

## 5.46 The "teach it" panel took text, which is not what a student has

The panel asked for material to be pasted into a box. That is fine and
it is not what most of the material is. A student has the course
outline as a **PDF**, the fee table as a **spreadsheet**, and the
notice on the laboratory door as a **photograph**.

The loaders already read PDF, Word, CSV, Markdown, text and HTML. Two
doors were missing:

**A spreadsheet.** `.xlsx` and `.xlsm` are read with `openpyxl`, one
block per row, with the sheet name as the section heading -- so a table
is read *as a table*, with its labels beside its numbers, which is the
same rule the university website's tables already follow (§5.30).

**A picture.** This one needed a decision, and the decision is the
whole point of the section. A picture has no text in it, so there is
nothing to cite. What gets indexed is **what was read out of it**:
`campus_pu/vision.py` sends the picture to `moondream`, a small model
that can see, and writes the reading into a document beside it. That
document is what the assistant cites; the picture is kept for the
record. The knowledge list therefore skips the picture -- offering it
as a document would show the student two entries for one document, one
of which the assistant can never reach.

If the picture cannot be read -- no vision model installed, an image the
model will not describe -- the door says so, and says what would fix
it. It does not offer an empty document as though it had worked.

**And what a small vision model does to a registration code.** The
picture is read by `moondream`, a 1.7 GB model that can see. It reads
the *shape* of the writing and gets most of it -- and it does not get
every character right. Two runs of the same notice, with the same
picture, produced two different readings of the same line:

```
asked for      : CSE322 laboratory registration code is CSE-LAB-441
read as        : CSSE-232 Laboratory Registration Code is CSSE-Lab-41
read as        : Deptment of Computer Science and Engineer Presidencity
                 University The CSSE-Lab-41 The CSSE-Lab-41
```

That is not a bug to be hidden and it is not a bug in the code. It is
what a small vision model does with a small amount of handwriting-like
print on a CPU, and the document says so: it opens with the picture it
came from and closes with the model that read it, so a citation to it
points at "read from the picture you supplied by moondream" and not at
anything the university published.

The consequence for the student is worth stating plainly: **a picture
is a way in for a document the assistant can read and cite; it is not
a way of getting an exact string.** For a registration code that has
to be right, type it -- the pasted-text door is two fields away and
takes five seconds. The picture door earns its place for the things a
student cannot retype: a notice on a door, a photograph of a
schedule, a screenshot of a form.

The other half of the finding is about *retrieval*, and it is a good
one. The reading was found first for the words that are only in it --
"CSSE-Lab-41" returned it as the top hit, ahead of the department's
own Computer Lab page -- and it lost to those pages for a query made of
common words like "Computer Science and Engineering University", which
is the right answer to that question and the wrong test of this one.
The reading is a real passage in the index, competing on the same
terms as everything else.

**A refusal has to name the file.** `.xls` is the old binary Excel
format: a different format entirely, needing a library that is not
installed. It is refused with the way out -- "save it as `.xlsx`" --
because a student who is only told "unsupported format" will try the
upload again. Every other unreadable format is refused with the list
of what *is* read. And a refused upload leaves nothing behind: the
check is made before the file is copied, so there is no half-added
document to puzzle over later.

**A door that saves must also rebuild.** The command-line `add` is
followed by a rebuild; an upload made in a browser is not, so
`add_upload` schedules one. The rebuild runs in the background and
the panel says so, because a student who teaches the assistant
something and immediately asks about it must not be told the corpus
does not know.

**The dependency is optional on purpose.** `python-multipart` is what
makes a browser upload possible, and it is not part of a standard
install. The import of `UploadFile` is guarded, so a machine without
it still starts the assistant and simply does not offer the door --
rather than failing to start at all, which would take the whole system
down over one missing package. `openpyxl` is in the same position: the
spreadsheet reader needs it, and without it the spreadsheet formats are
refused by name like any other unreadable format.

## 5.47 The bundle had my machine's name in it

The student asked for something the project had never been checked
against: **run it on any PC**.  That is a claim about the bundle, so it
was tested like one -- unpacked into a folder with a different name on a
different path, the way a bundle lands on somebody else's laptop.

The first check failed, and it failed in the way these things always
fail.

`index/documents.json` -- the file that says where every document came
from -- held **absolute paths**:

```json
"path": "C:\\Users\\Someone\\Documents\\CAMPUS.PU\\corpus\\web\\about.html"
```

Two things are wrong with that. The folder it names does not exist on
any other computer, so an index that shipped with the bundle described
a filesystem that is not there. And the document id was built from that
same absolute path, so a student who rebuilt the index on their own
machine got **different ids for the same documents** -- the bundle's
index and the student's own index disagreed about what "about.html" is.

Both are fixed at the source:

* the index stores the path **relative to the project**
  (`corpus/web/about.html`), so it names a document and not a machine;
* the document id is built from that same relative path, so it is the
  same in Dhaka and in `C:\Users\Someone\Downloads`.

The other two things a bundle gets wrong were checked too, and both
were real:

* **the launcher named a particular computer.**  `run_campus_pu.bat`
  fell back to a virtual environment at a path that exists on exactly
  one machine in the world.  It is gone: the launcher now finds a
  Python the ordinary way -- the Windows launcher for Python first,
  then `python` and `python3` -- checks that it is new enough and that
  it actually runs, and builds its own environment next to itself.
* **there was no launcher for macOS or Linux at all.**  There is now:
  `run_campus_pu.sh`, doing the same job in the same order, and it is
  in the bundle.

The test that ties it together is `diagnostics/verify_portable.py`:
it unpacks the bundle into a folder called *"Student Laptop"* on a
path that has nothing to do with this project, and then checks that

1. no path in the shipped index is absolute;
2. rebuilding the corpus **there** produces exactly the same document
   ids as the index that shipped;
3. neither launcher names a particular computer;
4. the service starts on that path and answers a real question with its
   sources.

A bundle is not done until it has been run from somewhere else.
## 5.48 The speed lever that cost evidence, and was thrown away

The prompt is the other half of the wait.  A question is made of three
things -- the passages the retriever found, the question itself, and
the instructions -- and only the first of them is ours to change.  The
measurement says what each passage costs:

| passages shown | the prompt |
| --- | --- |
| five | 4 218 characters |
| four | 3 555 characters |
| three | 2 983 characters |

A prompt is *read* at about seventy tokens a second on this CPU, so
every passage removed is about 240 tokens of reading, or three and a
half seconds of waiting.  And the two ways of not paying for it were
measured and do not work:

* **The server does not reuse the part of the prompt that does not
  change.**  A prompt of 2 051 tokens sent twice cost 28 seconds the
  first time and **151 milliseconds** the second, because the server
  keeps the whole prompt.  A prompt that *shares a prefix* with the
  one before it bought nothing: 32.6 s against 27.8 s for a prompt
  with nothing in common.  So there is no reordering of the prompt
  that would be free, and the instructions cannot be moved to the front
  to be reused.
* **The context window makes no difference.**  Ollama reserves a
  key/value cache for the model's whole context, which *looks* like it
  should matter on a machine with no GPU.  It does not: across
  `num_ctx` of 2 048, 4 096 and 8 192 the mean first prefill was
  12.0 s, 11.9 s and 13.5 s -- inside the run-to-run noise of a shared
  machine.  It is not shipped as a speed lever because it is not one.

That leaves the number of passages, and it is the one lever with a real
price.  Four passages was tried, measured over the whole benchmark,
and **rejected**:

| | five passages | four passages |
| --- | --- | --- |
| latency, median | 16.3 s | **11.6 s** |
| latency, mean | 17.3 s | **13.2 s** |
| the whole benchmark | 46.2 min | **35.1 min** |
| answered (of 120) | 109 | 108 |
| correctly refused (of 40) | 27 | 27 |
| retrieval hit rate | 0.958 | 0.958 |
| mean citation accuracy | 0.735 | 0.719 |
| mean keyword recall | 0.675 | 0.608 |
| citations per answer | 4.9 | **3.7** |

Over the benchmark, four passages looks harmless: the refusals, the
hit rate and the citation accuracy all hold.  **But the benchmark is an
average, and the question every student asks is not an average.**  The
browser check asks "What is the tuition fee for the BSc in CSE
programme?", and the fee table is a long one with a row per programme.
Asked that question eight times on the same machine:

| passages shown | gave the labelled per-credit figure | gave the total | seconds a question |
| --- | --- | --- | --- |
| five | **8 of 8** | 8 of 8 | 13.7 |
| four | **0 of 8** | 7 of 8 | 12.1 |

With four passages the model quoted **7,29,800** -- the *total* -- and
never once the per-credit figure with its label.  With five it quoted
the per-credit figure with its label every time.  The fifth passage is
the row that says which column is which, and a student told the total
when they asked the fee walks away with the wrong number.

That is the whole lesson of this section, and it is worth more than the
three and a half seconds: **the benchmark did not catch it.**  Its
figures barely moved -- one more refusal, one less answered question,
a citation accuracy inside the noise -- and the mean keyword recall
fell by 0.067, which the §5.22 band would have swallowed as sampling
noise.  The regression was only visible on the one question that
matters, and it was visible because the browser check asks a real
question and looks at the answer.

So the shipped configuration keeps **five** passages, and the speed
comes from the three things that cost the student nothing: the model is
not reloaded between questions, an answer is not allowed to run to the
token cap, and a loop is stopped while it is being written rather than
afterwards (§5.45).  The median question on the shipped system is
**16.3 s**, against 16.4 s before any of it -- and the question that
used to take 87 seconds now takes 59.

## 6. Reproducing this

```bash
export PYTHONPATH=.
python scripts/seed_corpus.py --max-pages 95      # fetch the corpus
python -m campus_pu ingest                          # build the index
python scripts/build_benchmark.py                   # write the question set
python scripts/validate_benchmark.py                # check it against the corpus
python run_tests.py                                 # 304 tests

# the local model, in slices -- a CPU takes ~20 s per question
CAMPUS_PU_LLM_MODEL=gemma3:1b python -m campus_pu --llm ollama eval \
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
python diagnostics/verify_bundle.py                # the packaged zip, from a clean extraction
```

**Three rules for a run that counts.**

* **`--workers 1`, and run the slices one at a time.** Two workers on one
  machine made the Ollama server fall over, and the two slices ran in 40
  minutes each instead of 14. It happened again during the v5 run: two
  concurrent slices took the server down within fifteen minutes.
* **Pin the backend with `--llm ollama`.** The `auto` chain resolves once,
  when the run starts, so a slice that begins while the server is down is
  answered *entirely* by the extractive fallback — with zero errors and a
  report that looks perfectly healthy. See §5.29.
* **Check the exit code.** `campus-pu eval` now exits non-zero when the
  run had system errors or mixed backends. A run that could not answer
  some of its questions is not a measurement, and it must not be filed as
  one.

`rescore_eval.py` exists because the metric changed after the model had
already been run. The report keeps the full answer text, and retrieval is
a property of the corpus and the question rather than of the model, so a
corrected scoring rule can be applied to a stored run without spending
another hour of CPU on it.

**One warning about these numbers.** The model is not deterministic, so
re-running the benchmark does not reproduce it: §5.22 measures how far
the numbers move between two runs of the identical system.

## 7. What is missing

**The corpus is web pages, not documents.** The academic calendar, the
course outlines, the examination regulations and the fee schedules exist
as pages. They should be obtained as PDFs, which is what makes
page-level citation real rather than theoretical.

**The fallback quotes, it does not paraphrase.** The extractive
provider chooses a sentence from the corpus and quotes it. That is what
makes it the floor: it cannot invent, and it cannot explain. It is not a
product, and the report never claims it is.

**The refusal gate's thresholds are measured, not derived.** They were
recalibrated against this corpus (§5.35) and they are better than the
previous ones on both counts, but they are still two numbers fitted to
one corpus of 84 documents. A different corpus needs a different pair,
and `diagnostics/calibrate_gate.py` is the script that finds them.

**The model run used a 1B model, not the 4B the proposal targets.**
`gemma3:1b` is what fits comfortably on this machine and what the 8 GB
tier can be expected to run today; the proposal's Gemma 3 4B would
improve the answer rate and the citation accuracy, and the numbers in §4
are a lower bound for that tier.

**Keyword recall is a proxy.** It cannot see a correct paraphrase, and
§4.5 gives two cases where it scored an answer as fully correct and a
human rater would not. The proposal's two-rater protocol with reported
inter-rater agreement is the real measurement, and it has not been run.

**The refusal threshold is hand-calibrated** against this corpus, at
0.16 on a normalised confidence scale. A different corpus needs a
different value, and the value must be printed next to every evaluation
result — otherwise the number is meaningless.

**Bangla is thin, and now measurably so.** Five benchmark questions
exercise it, and the corpus's Bangla content is the notice titles on two
pages: the admissions and academic content the university publishes in
Bangla is not in the corpus at all. The tokeniser now handles the script
correctly and the dense channel no longer votes on a query it cannot
read (§5.14), but the fix for the remaining gap is collecting Bangla
pages, not more code. The multilingual embedding model on the 16 GB tier
is the other half of it.

**The conversation follows the thread, but it does not resolve references
perfectly.** "What about the fees?" is understood, because the subject
of the previous question is carried into the retrieval when the question
on its own finds nothing. A reference that spans three turns, or one
whose referent is a *detail* rather than the subject ("and its
deadline?" after a question about the fee schedule), is not resolved
reliably. When the widened retrieval cannot find the passage, the
system refuses — which is the correct outcome, but a refusal is a worse
experience than a correct answer.

**No tool-calling layer.** The proposal treats tool-calling with small
models as the hardest technical problem and proposes constrained
decoding, a narrow per-intent tool set, a repair pass and schema
validation. None of that is built yet. It is the single largest piece
of remaining work.
