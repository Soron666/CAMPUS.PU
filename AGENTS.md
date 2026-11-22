# AGENTS.md

Working notes for anyone (human or agent) changing this repository.

## What this project is

CAMPUS.PU is a local, offline, university-specialised assistant for the
Department of CSE, Presidency University. It retrieves from a curated
corpus of official documents, answers with citations, and refuses when the
corpus is silent. The academic write-up lives in
`../capstone-proposal/proposal.html`.

## Running it

The interpreter is the project's own environment, which lives beside the
code:

```
.venv\Scripts\python.exe        # Windows
.venv/bin/python                # macOS / Linux
```

Do not use a system Python for project work: the dependencies (fastembed,
fastapi, pdfplumber, ...) are not installed there, and the launcher exists
precisely so that nobody has to install them by hand.

```bash
export PYTHONPATH=.            # or: set PYTHONPATH='.' in PowerShell
python -m campus_pu ingest     # rebuild the index
python -m campus_pu ask "..."
python -m campus_pu eval --workers 4 --output reports/eval.json
python -m campus_pu serve
python run_tests.py            # 304 tests
```

### The launcher

`run_campus_pu.bat` is the way a human is expected to enter the program.
It finds a Python with the dependencies, creates `.venv` and installs
`requirements.txt` if needed, starts Ollama if it is down, checks the
model is pulled (via `ollama list`, so it cannot re-download 800 MB that
are already on disk), builds the index if it is missing, and then
dispatches `chat | web | ask | doctor | setup | serve | test | eval`.
With no argument it opens the chat in the browser.

Two launcher rules that were learned the hard way:

* **Collect the `ask` question with a `shift` loop**, never with `%*`.
  `%*` includes the `ask` token itself, so the question arrives with
  "ask" glued to its first word.
* **`doctor` must ask real questions.** A health check that only reports
  that the process is alive cannot distinguish a working install from a
  backend that answers with nothing. `campus_pu doctor` asks two
  questions and prints the answers; citation-support warnings are
  reported as *notes*, not as setup failures.

### The chat interface

`campus_pu/api/web/` holds the whole interface: `index.html`,
`styles.css`, `app.js`. No framework, no build step, no CDN -- the
assistant has to work with the network off.

Three rules govern it:

* **The sources arrive before the answer.** The `meta` event carries the
  passages the assistant is reading, so the student can see the evidence
  while the answer is being written.
* **Assets carry a version token.** The page stamps `/static/x.css?v=...`
  with a digest of the files on disk. Without it the browser is entitled
  to serve a cached stylesheet after the stylesheet changed, and the
  result is an interface styled by rules that no longer exist -- a bug
  that looks like a CSS bug and is not one.
* **A fallback must be visible.** `/health` reports which backend will
  answer, and the page says "fallback mode" when the extractive
  provider is standing in for the model. A graceful fallback that is not
  visible is a silent change of product.

Benchmark work has its own commands, and they come first:

```bash
python scripts/build_benchmark.py      # write benchmark/questions.json
python scripts/validate_benchmark.py   # every expected answer vs. the corpus
python scripts/coverage_sweep.py       # retrieve the evidence for every question
python scripts/rescore_eval.py reports/eval.json   # re-score without re-running
```

## Rules that are not negotiable

* **Never write credentials into this repository.** `CAMPUS_PU_OPENCODE_ENV`
  and `GEMINI_API_KEY` are read from the environment at run time. CAMPUS.PU
  has no config file with keys in it.
* **Never print a credential in full.** Last four characters only -- and not
  even that for a *password*: "four characters of somebody's SIMS password
  is four characters of their password". The interface says "password
  saved" and stops there.
* **Never write a student's credentials into the bundle.** `data/` holds the
  encrypted passwords *and* the key that decrypts them, so it is excluded
  from the archive by `scripts/package.py`, and `diagnostics/verify_bundle.py`
  checks the archive itself rather than trusting the walk that built it.
* **Never write another student's record into an answer.** Every read of a
  personal record goes through the signed-in session. No endpoint takes a
  student id. `diagnostics/verify_personal.py` asserts it.
* **Console encoding.** The default Windows console is cp1252 and cannot
  render Bangla. Call `campus_pu.util.ensure_ascii_stream()` at the top of
  any script that prints Bangla, or set `sys.stdout.reconfigure(encoding=
  "utf-8", errors="replace")`.
* **Never delete a file outright.** Move it out of the tree instead — a
  recoverable delete (`Move-Item` to a scratch folder outside the
  repository, or the platform's trash) — so that a mistaken path cannot
  take a document with it.
* **Diagnostics go in `diagnostics/`.** Never write into `config/`.
* **A question with no conversation must behave exactly as it did before
  the conversation existed.** The conversation may be carried into the
  prompt, and the retrieval may be widened — but the widened retrieval
  is only ever a rescue, and the gate still judges the words the student
  actually used. A feature that changes the measured behaviour of the
  system without saying so invalidates the measurement. See
  `docs/BUILD_REPORT.md` §5.18.
* **The shipped defaults must equal the evaluated configuration.** The
  system prompt, the retrieval parameters and the refusal threshold
  used by the benchmark are the ones that ship.
* **The speed changes are measured, not guessed.** `keep_alive`, the
  400-token cap and the repetition stop each changed a number in the
  shipped configuration, so each one invalidates the previous
  measurement. When any of them changes, the 160-question benchmark is
  re-run and the report is updated with the new numbers.
* **A benchmark measured across a sleep is not a measurement.** The first
  v9 run came back with one question at 87 minutes, because the machine
  was in Modern Standby for 82 of them; the event log says so. Run the
  benchmark with `diagnostics/keep_awake.py` beside it, and quote the
  median as well as the mean -- one sleep makes a mean useless while
  leaving the median better than the run it is compared with.

## Where the design decisions live

Each module's docstring says *why*, not just *what*. If you change
behaviour, update the docstring -- these are quoted in the report.

| Concern | Module |
|---|---|
| bilingual tokenisation and stemming | `campus_pu/textproc.py` |
| the conversation: follow-ups and context | `campus_pu/conversation.py` |
| the teaching layer: documents, corrections, question pairs | `campus_pu/knowledge.py` |
| reading a picture, and saying honestly when it could not be read | `campus_pu/vision.py` |
| boilerplate removal | `campus_pu/corpus/boilerplate.py` |
| page-accurate chunking | `campus_pu/corpus/chunker.py` |
| reading the formats a student hands over | `campus_pu/corpus/loaders.py` |
| reading a table as a table | `campus_pu/corpus/tables.py` |
| BM25 scoring | `campus_pu/retrieval/bm25.py` |
| embedding backends and the embedding cache | `campus_pu/retrieval/dense.py` |
| RRF fusion and confidence | `campus_pu/retrieval/hybrid.py` |
| the refusal gate | `campus_pu/grounding/answerer.py` |
| citation verification | `campus_pu/grounding/citations.py` |
| prompt and delimiters | `campus_pu/llm/prompts.py` |
| model backends | `campus_pu/llm/provider.py`, `campus_pu/llm/http_providers.py` |
| the HTTP service and the chat page | `campus_pu/api/app.py`, `campus_pu/api/web/` |
| student accounts, sessions and scoping | `campus_pu/accounts.py` |
| encrypting a credential at rest | `campus_pu/secrets.py` |
| the account and connector endpoints | `campus_pu/api/accounts.py` |
| deciding what is a personal question | `campus_pu/personal.py` |
| reading SIMS | `campus_pu/integrations/sims.py` |
| Google Classroom, Calendar and Meet | `campus_pu/integrations/google.py` |
| WhatsApp | `campus_pu/integrations/whatsapp.py` |
| Zoom | `campus_pu/integrations/zoom.py` |
| metrics | `campus_pu/eval/metrics.py` |

## Invariants worth breaking loudly

1. **A chunk never spans a page boundary.** A citation must name one page
   and be honest about it.
2. **The model is not called when the evidence is thin.** The gate in
   `answerer.py` runs before generation. Do not "improve" this by asking
   the model to decide -- that is the failure mode the whole design exists
   to prevent.
3. **The prompt has explicit delimiters** (`END SOURCES`, `END QUESTION`).
   `extract_sources_block` and `extract_question` parse the prompt back
   apart; the extractive provider quotes what it parses. Changing the
   prompt format without changing the parser will silently corrupt
   answers.
4. **Citation support is containment of content words**, not Jaccard. A
   short factual sentence quoted from a long passage is fully supported;
   Jaccard would punish it for the passage's length.
5. **Duplicate detection uses Jaccard over all words; echo detection uses
   containment over content words.** They are deliberately different
   measures for different faults.
6. **A refusal on an answerable question is a miss**, and the runner
   reports it as one.
7. **Unanswerable questions are checked too.** If an unanswerable
   question's own document comes back, that is a defect in the benchmark,
   not a win for the system.
8. **A question must be answerable from the corpus before it is
   evaluated.** `scripts/validate_benchmark.py` checks that every expected
   answer really occurs in the corpus and in the document the retriever is
   scored against, and `tests/test_benchmark_validity.py` fails the build
   when it does not. The first audit of the 160-question set found 30
   defective questions, so this is not a formality -- do not add a
   question without running the validator.
9. **A heuristic verdict is not evidence.** The refusal gate agreeing with
   a question means the corpus matches the question's *topic*, not that the
   corpus answers it. The unanswerable half of the benchmark is checked by
   reading retrieved evidence (`scripts/coverage_sweep.py`), not by a
   score.
10. **A generated answer must be worth reading.** The gate checks the
    evidence, the citation checker checks each sentence against its
    source, and neither of them notices an answer that says the same
    true, cited thing nine times. `cut_repetition` in
    `grounding/answerer.py` cuts a degenerate repetition out of a
    generated answer and reports the cut as a warning. It cuts; it never
    rewrites.
11. **The chunker must not lose text.** It refuses to let a chunk span a
    page or section boundary, but it flushes the buffer under the *old*
    location when the location changes -- it never drops it. Dropping it
    deleted 36.3% of the corpus, silently, concentrated on the pages
    with the most headings. `diagnostics/chunk_coverage.py` measures it
    and `tests/test_chunker.py` guards it.
12. **A chunk is filed under the section its text came from.** A fragment
    too small to stand alone may be folded into a neighbouring chunk, but
    only one at the same page and section. A citation that names the
    wrong place is worse than no citation.
13. **Material the student supplies is never "official".** It carries the
    authority `supplied` or `student correction` through to the chunk,
    the citation and the interface. It is also excluded from the
    boilerplate filter, so a short line in a correction can never be
    deleted as site furniture.
14. **A document the index cannot read is refused at the door.** `add`
    used to accept a Word file and quietly never index it. The formats
    are PDF, Word, Markdown, text, HTML and CSV, and the Word and CSV
    readers use the standard library alone.
15. **Only one index build at a time.** The command line rebuilds after
    saving a correction while the service rebuilds in the background.
    `knowledge.rebuild_index` holds the lock; do not call
    `build_corpus` directly from a second thread.
16. **A passage that only restates the question is not an answer.** The
    extractive provider skips a question echo in favour of a sentence
    that carries information, and refuses rather than quoting the
    question back. See `docs/BUILD_REPORT.md` §5.27.
17. **Site furniture is skipped by an exact list, never by a pattern.** The
    loader's `FURNITURE_CLASSES` names navigation elements one by one. A
    pattern ("anything with *tab* in it") would swallow `ap-tab-panel`,
    `prog-type-panel` and `card-footer`, which hold real content, and the
    loss would be invisible -- the passage would simply stop being
    answerable. See §5.31.
18. **A table is read as a table.** The loader resolves `rowspan` and
    `colspan`, finds how deep the header goes, and writes each row as
    labelled pairs. A fee schedule flattened into a run of numbers cannot
    be quoted as a fact. See §5.30.
19. **A door that saves must also rebuild.** `add_text_document` and
    `add_correction` both schedule the re-index; a door that saves the
    material and returns is a door that opens onto nothing. See §5.32.
20. **A rebuild must not re-embed what has not changed.** The embedding
    cache is keyed by the text and by the model, so a rebuild after one
    correction takes seconds rather than minutes, and "teach it, then ask
    it" works. See §5.33.
21. **A credential is encrypted before it touches the disk, and never comes
    back.** `secrets.py` holds the key; `accounts.py` stores the ciphertext.
    Not even four characters of a password are shown back -- the interface
    says "password saved" and nothing else.
22. **No endpoint takes a student id.** Every read of a personal record goes
    through the signed-in session, and `AccountStore.connector_for` is the
    only path to a connector's credentials. If you add an endpoint, it takes
    a *session*, never an id.
23. **A university question never touches the student's account.** "What is
    the attendance policy?" and "What is my attendance?" share a topic word
    and nothing else. `personal._is_personal` decides this *before* any
    connection is touched, and `diagnostics/verify_personal.py` asserts that
    a policy question reads no account at all.
24. **A signed-in student's conversation belongs to their account**, not to
    whatever the browser calls the session. Two students must never share a
    thread, however they name it.
25. **A personal source is a source.** It is labelled `P1`, `P2`, carries the
    authority `personal`, is citable, and is drawn differently in the
    interface. A citation the verifier does not recognise would be reported
    to the student as a made-up label, so `citations.CITATION_RE` knows both
    `S` and `P`.
26. **A connector that is not configured says so.** It never pretends. The
    WhatsApp share door works with no configuration at all, because it is
    only a link; the Cloud API adapter needs the student's own Meta
    credentials and says "not connected" until they are given.
27. **The model stays in memory between questions.** Every Ollama request
    carries `keep_alive`, so the second question does not pay for loading
    the model again. Measured: a question's wall clock fell from about
    14.5 s to about 8.5 s when the model was held in memory, because the
    loading time was simply gone. Do not "optimise" this away by dropping
    the parameter.
28. **The repetition stop and the repetition cut are the same rule.** The
    streaming path stops the model the moment it starts to loop
    (`has_degenerate_repetition`), and the answer is then cut by
    `cut_repetition`. The two use the same limit and the same patterns, so
    the answer that arrives is the answer the cut would have produced --
    it just arrives sooner. If you change one, change both, and keep
    `tests/test_speed.py` green: it asserts they agree.
29. **The answer-token cap is the brake on the tail.** 900 tokens was a
    minute of the student's time on a machine that writes about fifteen
    tokens a second, and the measured answers average 87. The cap is
    400.
30. **A picture is indexed by what was read out of it.** A picture has no
    text in it, so `vision.read_image` reads it with a model that can see
    (`moondream`) and the *reading* becomes the document the assistant
    cites; the picture is kept beside it for the record. If the picture
    cannot be read, the door says so and says what would fix it. It must
    never offer the picture itself as something the assistant can reach.
    And it must never claim the reading is exact: the measured reading of
    "CSE322 laboratory registration code is CSE-LAB-441" came back as
    "CSSE-232 Laboratory Registration Code is CSSE-Lab-41", so the
    document names the model that read it and the teaching documentation
    tells the student to type what has to be right.
31. **An upload is refused by name, not by a shrug.** A `.doc` is refused
    with the list of what is read; an old-style `.xls` is refused with the
    way out ("save it as .xlsx"), because a student who does not get it
    will just try the upload again. A file that is copied in and then
    never indexed is worse than one that was never accepted.
32. **Nothing in the project may name a particular computer.** The index
    stores document paths *relative to the project* and builds the
    document id from that same relative path, so the index a student
    builds on their own machine is the index that shipped. The launcher
    finds a Python the ordinary way and creates its own environment beside
    itself. `diagnostics/verify_portable.py` unpacks the bundle into a
    folder with a different name on a different path and checks all of
    it; a change that breaks it fails that check, not a stranger's
    afternoon.
33. **The model is shown five passages, and that is a measured decision,
    not a default.** Four passages is about 29% faster (median 11.6 s
    against 17.1 s) and it looks harmless in the benchmark -- the refusals,
    the hit rate and the citation accuracy all hold. But asked *"What is the
    tuition fee for the BSc in CSE programme?"*, the four-passage model
    quoted the **total** in 7 runs out of 8 and the labelled per-credit
    figure in none; with five passages it quoted the labelled per-credit
    figure in 8 out of 8. The fifth passage carries the row of the fee table
    that says which column is which. Do not "tune" this down for speed
    without re-running `diagnostics/experiment_fee.py`, and believe the
    eight-run check rather than the average. See `docs/BUILD_REPORT.md`
    §5.48.
34. **A benchmark is not a measurement unless the machine was awake.** The
    first v9 run came back with a median of 13.6 s and a mean of 47.2 s
    because the laptop entered Modern Standby for eighty-two minutes in
    the middle of it; the answer in that run was short and perfectly
    normal. Run the benchmark beside `diagnostics/keep_awake.py`, and quote
    the median next to the mean. See §5.45.1.

## Things that are known to be awkward

* **OpenCode is not a completion backend.** It is an agent: it prepends its
  own system prompt, offers to do work, and treats a question as a task to
  plan. `llm/http_providers.py` exists because of this. The intended
  backend is Ollama's `/api/chat`.
* **The corpus is web pages.** The admissions page was saved ten times under
  different addresses, which is now handled -- the content is indexed once
  and the other addresses are kept on the citation. What is still missing
  is the *other* documents: the academic calendar, the examination
  regulations and the course outlines are not in the corpus at all, and
  until they are, page-level citation stays theoretical.
* **The corpus has no page numbers.** Every document in it is a web page,
  so a citation names a section, not a page. This is the single thing
  that most limits the honesty of the citations today.
* **Keyword recall is a proxy, not a judgement.** It cannot see a correct
  paraphrase. The proposal's two-rater protocol is the real measurement.
* **The refusal threshold is hand-calibrated** against this corpus. A
  different corpus needs a different value, and the value must be
  reported alongside any evaluation.
