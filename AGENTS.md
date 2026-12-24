# AGENTS.md

Working notes for anyone (human or agent) changing this repository.

## What this project is

CAMPUS.PU is a university-specialised assistant for the
Department of CSE, Presidency University. It retrieves from a curated
corpus of official documents, answers with citations, and refuses when the
corpus is silent. The corpus, the index, the embeddings and the student's
own account all stay on the machine; the **answers** are written by
Google Gemini, and without a key the offline extractive answerer quotes
the passages it finds instead. The academic write-up lives in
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
python run_tests.py            # 1355 tests
```

### The launcher

`run_campus_pu.bat` is the way a human is expected to enter the program.
It finds a Python with the dependencies, creates `.venv` and installs
`requirements.txt` if needed, builds the index if it is missing, and then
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

Five more rules came out of the work on the interface:

* **The sign-in gate lives in the page.** The composer and the command row
  are hidden until there is an account, and the sign-in card stands where
  they would be. The HTTP `/chat` endpoint stays public, because the
  corpus is public: the gate is about *your* record, not about the
  university's documents.
* **One catalogue, in one place.** What PUPA can answer is
  `campus_pu/capabilities.py`, served by `GET /api/pupa/capabilities`.
  The welcome screen, her bubble and the commands all read it, so they
  cannot disagree about what she can do.
* **Nothing above the chat box is a white card.** A white rectangle with a
  border and a shadow, floating over a white page, reads as a block that
  was dropped there by accident -- and the student said so, twice. PUPA's
  speech is words with a soft shadow under them; the command row is a line
  of tinted pills; the live suggestion is a line of underlined words.
* **A cached copy and an attached account are different things.** Removing
  the copies removes what is on this machine; detaching the account stops
  it coming back. The panel says which is which, and never conflates them.
* **The files that arrive on a phone are memory.** A file that arrives --
  through the linked phone or through Meta's webhook -- is read with the
  corpus's own readers, so a picture is read by OCR, and is saved into
  the corpus as the student's own material under the file's own name. It
  is then answerable from and citable by name. The same file is not read
  twice; a file whose size changed is read again, because a changed size
  is a changed file. A file that cannot be read keeps its reason and is
  tried again later -- it is not forgotten.
* **A password session is read in a browser.** Google's web apps draw
  themselves with JavaScript, so a download of the HTML is a shell with
  none of the student's data in it. The Classroom and the Calendar are
  read in Chrome, with the session's own cookies, once the page has
  drawn itself. A student who connected Google an hour ago must never
  be told that Google is not connected.
* **"Not connected" and "connected but could not be read" are different
  problems.** Only one of them is fixed by connecting the service, so
  the answer says which one it is and carries the reason. A failure that
  is *reported* must not raise on its way out: the line that was meant
  to say why a read failed raised an `AttributeError` instead, and the
  student was shown the crash rather than the reason.
* **The web fills a gap; the corpus still comes first.** A question
  about this university is searched when the university's own documents
  did not answer it, and the answer is labelled external with its URL.
  A question about the student is never searched. The web is reached
  through Agent Reach when it is on the machine -- Exa for the search
  and the Jina Reader for the pages -- and the old endpoints are the
  fallback when it is not.

The **PUPA button** in the top bar opens her panel: what she knows about
the student, the reminders that are waiting, what is worth attention
right now, and the chats she has kept. It is **one call**
(`/api/pupa/panel`), so the panel and the page cannot disagree about any
of it, and the reminder form in it goes to `/api/reminders` rather than
being kept in the browser -- a reminder that only exists in one tab is a
reminder that is lost when the tab closes.

The page is spliced, not rewritten: `diagnostics/splice.py` puts
new text into `index.html`, `styles.css` and `app.js` and puts the
CRLF line endings back. Each splice is idempotent and fails loudly if its anchor
is missing, so a file that has moved is an error rather than a silent
double-insert. **Every backslash in a splice is built with `chr(92)`**:
the tool that writes the file turns a pair of backslashes into one, and
a lost escape in the reminder form is a very small bug to find.

Benchmark work has its own commands, and they come first:

```bash
python scripts/build_benchmark.py      # write benchmark/questions.json
python scripts/validate_benchmark.py   # every expected answer vs. the corpus
python scripts/coverage_sweep.py       # retrieve the evidence for every question
python scripts/rescore_eval.py reports/eval.json   # re-score without re-running
```

## Rules that are not negotiable

* **CAMPUS.PU stays local.** It runs on the student's own machine, and
  it is not to be turned into a shared service without asking again.
  The reason is the SIMS login and the linked phone: both are the
  student's, both stay beside them, and neither is to be moved to a
  server where an operator would hold them. The corpus, the index and
  the model may be shared later; the personal layer may not.
* **A counter-question is not an answer.** "Which batch do you mean?" in
  place of an answer is a non-answer, and it is treated as one: the
  paths that answer a question the model did not answer -- the student's
  own document quoted, the record's note, the second attempt with the
  passages pointed at -- are the paths that answer it. See
  `campus_pu/grounding/counter.py`.
* **"Me" is a pronoun before it is a possessive.** A question that is
  about neither the university, nor the student, nor the world is
  answered with a redirect, not with the record's refusal. See
  `campus_pu/scope.py`.
* **A scanned page has to be read as a picture.** A PDF that carries no
  characters is a picture of characters; it is read with OAR-OCR, then
  with Tesseract, and both engines are given the same rendered page so
  that they cannot disagree. See `campus_pu/corpus/ocr.py`.
* **Never write credentials into this repository.** `CAMPUS_PU_OPENCODE_ENV`
  and `GEMINI_API_KEY` are read from the environment at run time. CAMPUS.PU
  has no config file with keys in it.
* **Never print a credential in full.** Last four characters only -- and not
  even that for a *password*: "four characters of somebody's SIMS password
  is four characters of their password". The interface says "password
  saved" and stops there.
* **A Google session is repaired, not reported.** The session Google
  hands out goes stale, and a reader that only says "sign in again"
  makes the student do a job the machine can do: pick the account, type
  the password that is kept encrypted beside the session, and carry on
  reading. Google's own `/CheckCookie` redirect is a step of the
  journey and not a wall -- a reader that reads the address in the
  middle of it declares a live session dead. See
  `campus_pu/integrations/google_pages.py`.
* **A question about your own calendar is not answered with the
  academic calendar.** The university publishes an academic calendar and
  the student has a calendar of their own, and "what is on my
  calendar?" was answered with the first one while the second could
  not be read -- a confident answer about the wrong calendar. So
  "calendar" is a topic only the record can answer, the way "attendance"
  and "results" are. The narrowing is still on the topic *and* the
  question: "what is the academic calendar?" is not about the student,
  and the corpus answers that one.
* **The web is for this university.** It fills a gap in what the
  university published, and that is all it does. A question about
  another university, or about the world, is not searched and not
  answered: this assistant is for one university and it is not a
  general search engine behind a university corpus. A gap does not open
  the whole web -- it opens this university. See
  `campus_pu/integrations/websearch.py`.
* **A class link is the student's own.** A sheet, a meeting or a Zoom
  room that a teacher posted in a message belongs to that teacher's
  class and to nobody else, so it is kept in the student's record, it is
  announced once when it arrives, and it is given with its address
  when it is asked for. The words that mean one are specific on
  purpose: a bare "link" is the admissions page and not a class link.
  See `campus_pu/class_links.py`.
* **A page from the web is kept, and it is still somebody else's words.**
  A question this university's documents did not answer is looked up on
  the open web, and the page is kept so that the same question is
  answered from the same address next time. The note is **not** corpus:
  a web page is never indexed among the university's own documents, and
  it is handed to the model as an `E` source, never as a `P` one — a
  remembered page is somebody else's words whoever read it. The answer
  says the page was read before, because a page read last week is not a
  page read today. See `campus_pu/web_memory.py`.
* **Each source has its own freshness and delivery limits.** The linked phone is checked through its local bridge about once a second, and webhook writes are stored immediately. Other sources use the background intervals in `SOURCE_INTERVALS`; a question may refresh a named source when its saved reading exceeds the bounded question-time freshness budget. Remote services can delay, fail or rate-limit, so this is not universal real-time delivery. If a read fails, an older saved reading may be used only with a stale warning. See `SOURCE_INTERVALS`, `Refresher.refresh_for_question` and `PersonalResolver._live_record`.
* **A live reading of the phone does not consume it.** `new_messages()`
  moves the reading position forward, so a live reading that used it
  would take the messages away from the collector and the record would
  never grow again. The live reading uses `all_messages()`, which reads
  the file from the beginning and leaves the position where it was.
* **The classroom's stream is read as well as its coursework.** The
  Classwork tab holds the assignments; the **stream** holds what the
  teacher wrote, and a course's exam syllabus and its suggested topics
  live there and nowhere else. A post is read apart — its name, who
  posted it, the day of it, and what it says — and the page's own
  furniture (the options button, the comment box) is not a post. A
  question that names a course reads that course and not the others.
* **The browser waits for the content, not for the clock.** Google's
  pages draw themselves after the page has loaded, so the reader waits
  for the element it is going to read and reads it as soon as it is
  there; a fixed sleep made a live reading of the classroom take 76
  seconds instead of 37. See `google_pages.SETTLE_MS` and
  `AFTER_CONTENT_MS`.
* **Every copy of the assistant says which copy it is.** A student with
  several copies on the machine cannot tell them apart from the page —
  the page is the same in all of them — and each copy keeps its own
  accounts, so signing in to the wrong one looks like a wrong password.
  `GET /api` carries `where: {root, port}`, the gate card and the
  account panel show it, and a sign-in to an unknown address names the
  copy. See `api/app.py::api_root` and `api/accounts.py::login`.
* **A network failure is said in words the student can act on.**
  "Failed to fetch" is what the browser says when the service has
  stopped; `api()` in `api/web/app.js` turns it into "start it again
  with run_campus_pu.bat", and a non-JSON answer into "another program
  may have taken the port".
* **The cat stands *on* the floor, not under it.** Her `y` is the top
  of her box, and the floor is where her feet are, so the floor line is
  that much higher up (`floorTop - this.height`). Getting this wrong
  puts her whole body below the chat box. Checked by
  `diagnostics/_check_pupa_place.py`, which reads the page's own
  `data-pupa` note.
* **The bubble is not white.** A white card floating above the chat box
  was the one shape in that band with edges, and so the one thing that
  looked dropped there by accident. PUPA's bubble is the colour of the
  page with the accent mixed into it, and it has a tail again.
* **A cat that is picked up hangs.** She does not stand there being
  dragged: the legs let go of the floor, the tail hangs and flicks, the
  ears go back, she wriggles, she leans with the hand, and she shakes
  herself off when she is put down.
* **The note has to carry the one thing the student can do.** The model
  writes the answer, and a model told to explain a page that would not
  open says what went wrong and leaves out the instruction. So the
  note goes into the answer as well as under it, and a refusal that
  says "I could not find that in your own record" is replaced by the
  sentence that says the record was found and its page would not open.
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
* **The service must not outlive the window that started it.** A leftover
  process keeps port 8077, and the next launch then finds "something is
  already there" -- which reads as a broken install rather than a
  leftover. `campus_pu/lifecycle.py` handles the three stop paths:
  Ctrl+C, the console window being closed (Windows sends
  CTRL_CLOSE_EVENT, which Python ignores by default), and the launcher
  going away. The pid lives in `data/server.pid`, and
  `python -m campus_pu stop` ends a service that was left behind.
* **A Google key is a key, whatever shape it has.** Google issues both
  the older `AIza...` keys and the newer `AQ....` ones, and a key that
  arrives with the invisible byte order mark a Windows editor adds must
  be cleaned up rather than refused. `llm_settings.normalize_key` is the
  one place a key is cleaned.
* **A retired model is not a failed question.** Google retires a model
  for some keys and not for others, and the answer is a 404 that says
  "no longer available". The provider tries the next model instead of
  failing the question, and remembers the one that answered so the next
  question does not pay for the failed attempt again.
* **Never send a field a model does not know.** The flash-lite models
  answer a request carrying `thinkingConfig` with "invalid argument",
  and one refused request is one refused question. The thinking field
  goes only to the models that think -- and a model that refuses it is
  asked again without it.
* **A word spelled differently is the same word.** The coverage gate
  compares the question's words with the passage's words. The document
  says "Medical Center" and the student writes "medical centre"; a
  refusal over that spelling is a refusal of an answer the corpus
  holds. Spelling variants count as covered, and the change was
  measured on the 160-question benchmark: 110 -> 113 answerable
  questions reach the model, and 16 -> 17 unanswerable ones do. A
  variant of the rule that also counted the document's *title* as
  evidence answered no extra question and let one more unanswerable
  question through, so it was dropped.
* **A table in a PDF is a table, not a paragraph.** Read as prose, the
  exam routine comes out as "1 CSE207 15 8:00 AM 31 510 rakibuddin",
  with the time of the *next* row on a line of its own and no way to
  tell whose time it is, and a question about one course cannot be
  answered from it. So `corpus/loaders.py` asks pdfplumber for the
  table as well as the text, resolves the merged cells, and writes each
  row with its column names beside its values: "Course Code: EEE311;
  Section: 16; Time: 2:15 PM - 3:45 PM; Room: 404". The prose of the
  page keeps the heading and loses the table, so the jumbled copy does
  not compete with the rows that are right. Two shapes of merged cell
  have to be told apart, and they look identical in the grid: a column
  of values (one per row) and a value that wrapped (one for the whole
  span). They are told apart by their shape -- the lines of a column
  of values have the same shape, and the lines of a wrapped value do
  not.
* **The name of the student's own document is part of the evidence,
  but only when the question is a reference to it.** A student asks
  about "my lab exam routine" by the name they gave the file, and the
  rows of that document do not repeat the name in every row. So the
  name counts -- but only when it carries most of the question's
  meaning. A document called "LAB Exam routine" does not answer "what
  is the exam centre", and a name that shares one topic word with the
  question must not carry it past the gate. Measured on the benchmark
  against the official corpus a fresh install has, before and after:
  111 of the 120 answerable questions pass the gate and 14 of the 40
  unanswerable ones reach the model -- the same numbers on both sides,
  because the name is only counted in the student's own material.
* **The name of the student's own document is in the index.** The
  index holds the words of the *text* of each passage, so a document
  named by the student was unfindable by the only words they had for
  it: "my lab exam routine" matched the heading of the page and not
  the rows under it. The name of the student's own document goes into
  the tokens and into the embedding as well. The names of *collected*
  pages are left out on purpose -- they were chosen by the collector
  ("Curriculum - Department of Electrical & Electronic Engineering"),
  they are long and general, and putting them in let three more
  unanswerable questions through while answering no extra question.
* **A document the student uploaded is quoted, not refused.** When the
  model reads the passage of the student's own document and still says
  the sources do not answer the question, the refusal that follows is
  false: the document is in the student's own hands, it is in the
  index, and the row that answers the question is in it. So the row is
  quoted, with the citation pointing at the document the student
  uploaded, and nothing is inferred or paraphrased -- the words in the
  answer are the words in the file. It fires only for the student's
  own material (the model's judgement about an official document
  stands), only when the passage carries the words of the question, and
  it does not stand in for the record: a question about the student's
  own record that neither the record nor the document answers is still
  refused in the record's own words.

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
| Google with an address and a password | `campus_pu/integrations/google_session.py` |
| reading what arrives on WhatsApp | `campus_pu/integrations/media.py` |
| the student's own shorthand | `campus_pu/memory.py` |
| what she knows about the student | `campus_pu/profile.py` |
| the reminders, and the alarm that rings them | `campus_pu/reminders.py` |
| what matters, out of everything read | `campus_pu/important.py` |
| the small thing PUPA does on her own | `campus_pu/surprise.py` |
| what a mistyped command was meant to be | `campus_pu/suggest.py` |
| what PUPA has read, said out loud | `campus_pu/announce.py` |
| the commands, fetched and formatted in code | `campus_pu/commands.py` |
| the one-stop commands: the day, and the week | `campus_pu/commands.py` |
| the class links a teacher posted | `campus_pu/class_links.py` |
| the pages the web gave, and the memory of them | `campus_pu/web_memory.py` |
| Google, in a real browser, with the student's own password | `campus_pu/integrations/google_browser.py` |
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
16. **A command is fetched and formatted in code, never routed through the
    model.** `campus_pu/commands.py` reads the student's own connectors and
    writes the answer itself. The model does not see the record, so it
    cannot summarise it wrongly, and the numbers in the answer are the
    numbers in the record. The client mirrors the server's match rule --
    when the two disagree, a typed command runs as a question.
17. **The Google password is never kept.** `integrations/google_session.py`
    posts the address and the password to Google's own sign-in form and
    keeps the *session*, which is stored in the encrypted column of the
    connector. The password must never reach a file, a log, an exception
    message or the browser.
18. **A refused sign-in is named, not smoothed over.** Google answers a
    scripted sign-in with a captcha, a second factor or a refusal, and each
    of those has its own `reason` (`captcha`, `two_factor`, `blocked`,
    `wrong_password`, `unreachable`). Reporting a captcha as a wrong
    password sends a student to change a password that was fine. The
    connector must never report "connected" without a session.
19. **An empty read is not the same as an empty file.** `integrations/media.py`
    and `integrations/google_session.py` raise or explain when a page or a
    file cannot be read. Returning an empty list makes "it failed" look
    like "there was nothing there", and the student never asks again.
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
    WhatsApp link, for one: when the bridge is not installed, the card
    says so and gives the one line that installs it. It does not show a
    QR code that cannot be scanned, and it does not fail quietly.
    WhatsApp share door works with no configuration at all, because it is
    only a link; the Cloud API adapter needs the student's own Meta
    credentials and says "not connected" until they are given.
27. **The linked phone is read and never written to.** The QR link is one
    way: the bridge receives messages and has no path that sends one.
    The session is the student's WhatsApp identity on this machine, so it
    is encrypted with the master key like every other secret here, it is
    never sent to the browser, and **Unlink** deletes it rather than
    merely stopping the reading. The bridge listens on the loopback
    interface only, and only to a token this side keeps to itself.
28. **The Baileys version is pinned, and the pin has a reason.** 7.0.0-rc14
    is the line that fixes the message-spoofing advisory npm warns about
    for 6.7.x, and it is also the line whose crypto comes from the npm
    registry rather than a GitHub tarball -- which is not reachable from
    every network, and a feature that only works on some machines is not
    a feature. Do not "upgrade" it to the latest 6.7.x.
29. **A bridge that cannot get out of a bad state must not leave the
    student in it.** The disconnect reason arrives from Baileys as an
    **object**, so it is read as a number (`disconnectInfo` in
    `whatsapp_bridge/link_state.js`) and never as a string --
    `String(reason)` is "[object Object]", and comparing an object with
    `DisconnectReason.loggedOut` is never true, so the branch that has
    to clear a dead session would silently never run. Two rules come
    with it: a session WhatsApp has **refused is cleared** and a fresh
    pairing is started, and Baileys **does not reconnect by itself** --
    when the socket closes the caller builds a new one, with a brake so
    that a network that is down does not spin the bridge for ever.
    The interface may say "the link is being made again" for a moment;
    it may not say it for ever, and never without a reason in words a
    student can read. The rule is checked by
    `tests/bridge_link_state.test.mjs`, in JavaScript, because that is
    where the bug was.
30. **A session that holds an identity is a good session, and a
    connection that dropped is no reason to throw it away.** WhatsApp
    asks for a **restart (515)** the moment a phone is paired, and a
    socket that has just been paired never reaches the "open" state
    first. Treating that as "not paired" deletes the session it has
    just been given: the new socket wakes up as a stranger, says "not
    logged in", asks for a new code, and a link that actually
    succeeded is reported to the student -- and to the phone -- as a
    failure. The decision is written down once (`sessionDecision`) and
    knows three cases: the phone unlinked this device (401), the
    session goes; the phone is paired, the session **stays**; nothing
    was ever paired, the session was refused and goes. The session is
    also **written before anything else happens** and the write is
    awaited, because the new socket looks for the identity on disk and
    must not get there first.
    And the bridge **keeps a log** (`whatsapp/bridge.log`) rather than
    throwing its output away: a pairing that failed used to look
    exactly like a pairing that had not been attempted, and the whole
    protocol conversation can be turned on with
    `CAMPUS_PU_BRIDGE_DEBUG=1` for the times it is still not obvious.
31. **The answer is shaped to fit the question.** A fee schedule is a table, a
    procedure is numbered steps, a single fact is a sentence, and the model is
    told which to use. The token cap is 1500, not 400: the old cap was
    measured against a 1B model on this machine's CPU, where the cap *was*
    the worst-case latency, and Gemini generates on Google's hardware, so
    the reasoning does not transfer. The cap now decides how much can be
    said, not how long the student waits.
32. **The repetition stop and the repetition cut are the same rule.** The
    streaming path stops the model the moment it starts to loop
    (`has_degenerate_repetition`), and the answer is then cut by
    `cut_repetition`. The two use the same limit and the same patterns, so
    the answer that arrives is the answer the cut would have produced --
    it just arrives sooner. If you change one, change both, and keep
    `tests/test_speed.py` green: it asserts they agree.
33. **The answer-token cap is the brake on the tail.** 900 tokens was a
    minute of the student's time on a machine that writes about fifteen
    tokens a second, and the measured answers average 87. The cap is
    1500 now, because the answer is written by Gemini and the old
    reasoning -- that the cap *was* the worst-case latency -- was a fact
    about a 1B model on this machine's CPU and does not transfer.
34. **A picture is indexed by what was read out of it.** A picture has no
    text in it, so `vision.read_image` reads it with Gemini, which can
    see, and the *reading* becomes the document the assistant
    cites; the picture is kept beside it for the record. If the picture
    cannot be read, the door says so and says what would fix it. It must
    never offer the picture itself as something the assistant can reach.
    And it must never claim the reading is exact: the measured reading of
    "CSE322 laboratory registration code is CSE-LAB-441" came back as
    "CSSE-232 Laboratory Registration Code is CSSE-Lab-41", so the
    document names the model that read it and the teaching documentation
    tells the student to type what has to be right.
35. **An upload is refused by name, not by a shrug.** A `.doc` is refused
    with the list of what is read; an old-style `.xls` is refused with the
    way out ("save it as .xlsx"), because a student who does not get it
    will just try the upload again. A file that is copied in and then
    never indexed is worse than one that was never accepted.
36. **Nothing in the project may name a particular computer.** The index
    stores document paths *relative to the project* and builds the
    document id from that same relative path, so the index a student
    builds on their own machine is the index that shipped. The launcher
    finds a Python the ordinary way and creates its own environment beside
    itself. `diagnostics/verify_portable.py` unpacks the bundle into a
    folder with a different name on a different path and checks all of
    it; a change that breaks it fails that check, not a stranger's
    afternoon.
37. **The model is shown five passages, and that is a measured decision,
    not a default.** Four passages is about 29% faster (median 11.6 s
    against 17.1 s) and it looks harmless in the benchmark -- the refusals,
    the hit rate and the citation accuracy all hold. But asked *"What is the
    tuition fee for the BSc in CSE programme?"*, the four-passage model
    quoted the **total** in 7 runs out of 8 and the labelled per-credit
    figure in none; with five passages it quoted the labelled per-credit
    figure in 8 out of 8. The fifth passage carries the row of the fee table
    that says which column is which. Do not "tune" this down for speed
    without re-running the eight-run fee check, and believe the eight-run
    check rather than the average. See `docs/BUILD_REPORT.md` §5.48.
38. **A benchmark is not a measurement unless the machine was awake.** The
    first v9 run came back with a median of 13.6 s and a mean of 47.2 s
    because the laptop entered Modern Standby for eighty-two minutes in
    the middle of it; the answer in that run was short and perfectly
    normal. Run the benchmark beside `diagnostics/keep_awake.py`, and quote
    the median next to the mean. See §5.45.1.
39. **A chat belongs to the account, and it is on disk.** A signed-in
    student's conversations are written to the account database as they
    happen, so the thread they reopen after the service has restarted is
    the thread they left, and the sidebar is the same on another machine.
    The scoping rule holds here too: every read and write takes the
    signed-in user, so one student can never reach another's chat. The
    browser's own list is only for a student who is not signed in, because
    then there is nobody to own the chats on disk.
40. **A source that failed is named, not dropped.** SIMS, Classroom and
    Calendar are read independently, and a read that produced nothing is
    *not* stored as the student's record -- an empty record is
    indistinguishable from a student with no results. The failure is
    reported instead and the next attempt tries again. The same is true
    of a course whose coursework cannot be read: the other courses are
    still read, and the student is told which course failed.
41. **A WhatsApp message belongs to a student, or to nobody.** Meta's
    webhook carries the phone number id the message arrived on, and that
    number is what the student configured when they connected WhatsApp.
    A message that cannot be matched to an account is not shown to
    anybody -- showing it to the wrong student would be worse than not
    showing it at all.
42. **The student's own record uses source-specific background polls and question-time refresh.** `connector_refresh_seconds` controls how often the worker checks accounts (2 seconds by default), not how often every remote service is fetched. `SOURCE_INTERVALS` sets the background cadence: WhatsApp's local bridge is checked about once a second; SIMS is checked every 300 seconds; website, Classroom, Calendar, Zoom and Facebook every 60 seconds. A question may refresh a named source sooner when its saved reading exceeds the bounded question-time freshness budget. These are attempt intervals, not guarantees of remote updates or availability.
43. **A greeting is not a question, so it is never refused.** "Hi" would
    otherwise fall through the grounding gate and come back as "I could
    not find that in the Presidency University documents I have", which
    is a wrong answer to the first thing a student types. `greetings.py`
    recognises them and answers them from a template, without a
    retrieval and without a model call. Three things keep that safe: the
    reply makes **no claim about the university** (it says what the
    student can ask about, never what the university is), the match has
    to be the **whole message** ("hi, what is the fee for CSE322?" is a
    question and goes down the full path), and the reply is
    **structured** the same way every other answer is -- a sentence and a
    list, not a paragraph of prose.
44. **Two embedding models cannot be compared, so the comparison is
    refused.** The index records the model it was built with, and vectors
    from two different models are not comparable: the cosine of a hash
    vector against a fastembed vector is a number, and it is noise. The
    widths are deliberately the same, so a shape check does not catch it,
    and the noise then competes in the rank fusion exactly like a real
    score. Measured on the shipped index with fastembed not installed:
    the retrieval hit rate fell from 0.925 to 0.792, and three questions
    passed the grounding gate with answers that did not contain the
    answer. So the retriever switches the dense half **off** when the
    backend does not match the stamp, and the doctor and the status
    command say so instead of printing two contradictory lines. The
    dense half is the *semantic* half; losing it is a real loss, and it
    is named as one.
45. **The student's record is read from the pages their own menu names.**
    The connector does not guess which page holds what -- it reads the
    student's SIMS menu after sign-in and matches the words on the
    links. That is the only thing that works in practice: this SIMS
    calls them "Completed Courses", "Registered Courses", "Semester
    Statement" and "Class Schedule", and a connector looking for "result"
    and "schedule" found none of them, so "what was my last semester"
    was answered from the corpus or refused. Three rules come with it:
    a **document is never a section** (the link that said "payment" was
    a PDF notice, and reading it as a page produced the first bytes of
    the file as the student's fees), a **link out of the record is never
    a section** ("Create My Presidency Email Account!" matched the word
    "account"), and when two links match, the one **inside the student
    area** wins. The semester headings in the courses table are read as
    the group they are, so the semester is written once per row instead
    of once per cell.
46. **A misspelling is not a different question, and a personal refusal
    is not a corpus refusal.** "What are my completed cources" is a
    question about completed courses, and it found no topic at all, so
    SIMS was never asked and the question was answered from the corpus
    instead. Trigger words are now matched loosely -- one or two letters
    in a word of five or more, which leaves "cat" alone -- and a
    personal question the record could not answer is refused in the
    student's own words ("not in your record") and never sent to the
    Controller's Office, which is the wrong building for a question
    about a page of their own SIMS.
47. **A question about the record needs the record.** "Fees are payable
    per semester" is not an answer to "how much do I owe", and
    "attendance must be 75%" is not an answer to "how much have I
    missed" -- so a question about a subject only the record holds is
    refused when the record holds nothing, instead of being answered
    from the corpus. The narrowing is on the **subject**, not on the
    pronoun: "what do I need to bring to admission?" says "I" and is a
    public question, and the corpus still answers it. Signed out, the
    answer is to sign in -- that is all it takes, and it is the honest
    one.
48. **The collectors follow the paper.** The capstone paper
    (arXiv:2511.04172, section III-A) collects the university's own
    pages with a crawler that hashes the extracted text with SHA-256,
    and keeps a new version only when the content has actually changed.
    So does this project, in `integrations/web.py` and
    `integrations/facebook.py`, and three rules come with it:
    * the **hash decides**. A page whose text hashes to the same value
      as last time produces no new document and no new version; a page
      that has changed produces both, and the earlier text is kept.
    * the **document and the record go to different places on
      purpose**. The document goes into the corpus (`corpus/web/`,
      `corpus/social/`) where it can be chunked, embedded and cited --
      the last step of the paper's ingestion pipeline. The record goes
      into the **student's own profile** in `accounts.db`: the hashes,
      the timestamps and the earlier versions of the text. The corpus
      holds what may be quoted; the profile holds what this student
      collected.
    * a page that **cannot** be fetched is reported against that page,
      and the other pages are collected anyway.
49. **A Bangla question is read in two languages, and the gate judges the
    words the student actually used.** The corpus is English, so the
    retriever searches the **English reading** of the question, but the
    gate is asked whether the **Bangla** words are covered -- and it
    judges them *per word*, through the group synonyms, not by counting
    English words in the passage. Three rules keep that honest:
    * the **glossary comes first** (`bilingual.GLOSSARY`) and the model
      is asked only for the words the glossary does not cover
      (`MIN_GLOSSARY_COVERAGE = 0.75`). A gloss is **one line per
      word** -- never a sentence translation -- because a translation
      loses the alignment between a Bangla word and the evidence, and
      the alignment is the whole point.
    * the gate may accept a word through **any** of its synonyms, and
      a **question word is not a subject word**: "কত" ("how much") says
      how the question is put, not what it is about, and no document
      answers "how much". The English side gets this from the stopword
      list, so the Bangla side is told the same rule
      (`bilingual.is_question_word`) -- otherwise a Bangla question is
      refused by a passage for a word the question never asked about.
    * a model gloss that fails for any reason is **silent**: the
      question falls back to the glossary's reading. A failed gloss must
      never turn into a refusal of a question the corpus can answer.
    And the answer comes back **in Bangla** (prompt rule 6) -- the
    language the student wrote in, **including the refusal**: a
    refusal in a language the student cannot read does not tell them
    anything. The **glossary is the reliable layer** and the common
    words belong in it: a word it does not know is a word the model has
    to be asked about, and the model's answer changes from one call to
    the next, so a question that can be read offline is a question that
    is answered the same way twice.
50. **A quoted row has to say that it is not the student's.** The
    "LAB Exam routine" a student uploads is full of courses that are
    not on their register, and a row quoted out of it without that
    sentence is a fact about somebody else's schedule. So a row the
    student does not hold is quoted **with** the notice, and the notice
    carries the time and the room as well as the course code, because a
    student deciding whether to walk to room 404 needs the room. Three
    rules come with it:
    * the **document has to cover the question** before any of its rows
      may be quoted at all (`_document_covers`, against
      `refuse_min_coverage`). A document that happens to contain a
      course code is not evidence about that course.
    * the cross-check passage and the SIMS schedule source are **one
      line per row**, so the model has to compose an answer instead of
      copying a table dump into it.
    * the register decides what is "the student's", and the register is
      the SIMS record -- never the other way round.
51. **What a voice says is decided in one place, and the screen is not
    changed by it.** `voice.speech_text` takes the markdown, the
    citations, the tables and the URLs out of an answer, because a table
    read aloud is noise. It is applied on the **server**, in
    `Answer.to_dict()`, and both endpoints send it -- the stream the
    browser uses and the plain `POST /ask` -- so the rule is not written
    down twice and the text on the screen is exactly what the answer
    says. The voice is an **addition**, never a requirement: a machine
    with no speech synthesiser still answers, and the browser's own voice
    is the fallback rather than the promise. A voice that is not there
    hides its button instead of showing a dead one.
52. **The arithmetic is made in code, not asked of the model.** "How many
    credits will I have if I take three more courses at three credits
    each?" is a sum over the register's credit column, and the column is
    already in hand. So `calculate.py` makes the sum and hands the result
    to the model as evidence, like a retrieved passage. A model shown
    three numbers and asked to add them is not reliable at adding them,
    and a credit total that is off by three is a wrong answer that looks
    right. Two rules keep it honest: the numbers come from the record or
    from a document and never from the model, and **no numbers, no
    calculation** -- when the figures are not there the calculation does
    not happen and the assistant says so.
53. **The credits behind the degree and the credits of this semester are
    different numbers.** 110 and 13. "How many credits have I earned?" is
    the first and "how many credits have I taken this semester?" is the
    second, and answering one with the other is a wrong answer that
    looks right. The word "earned" decides it.
54. **A question that names a course is answered from that course's row
    and no other.** "Which room is my CSE402 class in?" was answered "701"
    -- the room of two other classes. The schedule passage now shows only
    the row of the named course, and says when that row does not carry
    the field asked for, because a missing field is a fact about the
    record and the model cannot report it if the record never says it is
    missing.
55. **The open web answers the world; the university answers the
    university.** `integrations/websearch.py` searches for the questions
    the corpus cannot hold, and the decision is made **in code** --
    `question_is_external` -- so a model cannot decide to go and look
    something up that the university is the authority on. A question about
    this university or about this student is never searched. A web result
    never enters the official corpus: it is quoted once, with its URL,
    labelled `E`, and the answer has to say that it is external. The
    search runs **only** when the corpus had no answer, so a question the
    university can answer never waits on a search engine.
56. **The test suite does not touch the internet.** `CAMPUS_PU_WEB_SEARCH=0`
    turns the web search off for the test run, and the switch is read
    from the environment by `websearch.enabled()` so that it works in
    every construction path -- including the tests', which build their
    settings with `Settings()` and not `Settings.from_env()`. A build
    must not depend on whether a search engine is up.
57. **A question with two parts is two questions.** "What are my CGPA and
    my attendance?" is two, and they have two answers -- one of which
    may be in the record and the other not, because SIMS holds the CGPA
    and has no attendance page at all. Refusing the whole line throws
    away the half that can be answered, so the prompt says to answer
    every part the sources answer and to name the parts they do not.
    The note is added **only** when the question really has parts, so the
    prompt for a single question stays byte-for-byte what it was.
58. **The catalogue says where the answer is not.** `benchmark/student_
    questions.json` records, for each question, whether the answer is
    actually there -- and for thirteen of them it is not: SIMS has no
    attendance page, the library page publishes no opening hours, the
    policies page lists titles and no text, the CSE curriculum PDF is
    marked "Coming soon", and no page of the site mentions a hostel. A
    question whose answer does not exist has exactly one correct
    behaviour -- say so and point at the office that owns it -- and the
    catalogue has to say so as well, or the coverage run counts a
    correct refusal as a failure.
59. **A question about the university is a rule, and a rule is not the
    student's.** "What happens if I fail a course?" was sent to the
    student's own record, which holds the courses they are taking and
    not what happens when one is failed. "Failed" is deliberately *not*
    a rule word: "how many courses have I failed?" is a question about
    the student. The hypothetical framing is what makes it a rule.
60. **A section heading is part of the passage.** The gate measured
    coverage over the passage text alone and ignored the heading the
    university wrote above it -- "Required Documents at Time of
    Admission", "Minimum Grade Requirement" -- so a question about the
    admission requirements could not find the section about the
    admission requirements, because the paragraph underneath it does not
    repeat the word "requirements". The heading is now searched for and
    counted for every document; the document's *title* is still not
    counted for an official document, because that is a label the corpus
    chose.
61. **A question pulls the data it needs before it is answered.** A
    student's record changes without notice -- a result is entered in the
    office, an assignment is posted, a notice appears on the university
    website -- and a record that was read once and never again goes
    stale. So `Refresher.refresh_for_question` reads the sources the
    question names *before* the answer is built. Three rules keep that
    from making the assistant slow or wrong:
    * **Only what the question needs is pulled.** A question about the
      student's results does not wait for Google Classroom.
    * **The pull is bounded.** A source that does not answer within
      `on_demand_refresh_timeout` is given up on and the answer is built
      from the record already held, with a note that it may be out of
      date. A slow source must not turn a question into a hang.
    * **A failure is a failure, not an empty record.** A source that
      fails leaves the record it had, so a question is never answered
      from a record that a timeout wiped.
    Each source has its **own clock** (`SOURCE_INTERVALS`): the local WhatsApp bridge is checked about once a second and external webhook writes are stored immediately; SIMS has a 300-second background cadence; Classroom, Calendar, Zoom, Facebook and the website have 60-second background cadences. Questions can request a named source sooner when its saved read exceeds the bounded question-time freshness budget. These are background attempt intervals, not real-time delivery guarantees.
62. **A timeout is not a refusal.** The coverage harness retries a
    question that failed to run. The first run refused four questions
    that the assistant answers in five seconds; the reason was a slow
    model call, and counting that as a refusal is counting a broken
    measurement as a fact about the assistant.
63. **The web is asked about the world, not about the university.** A
    question about this university's rules, fees, courses or
    admissions -- or about the student's own record -- is never sent to
    the open web. The decision is made in code
    (`websearch.question_is_external`), not by the model. It was not
    made, and the search answered "the admission requirements for
    CSE" with Harvard's and Yale's and "the fees for msc" with the
    price of an MSC **cruise**; the model, handed two universities'
    answers and this university's own, declined, because they did not
    agree. Another university's rules are not this university's rules,
    so "the fees of other private universities" *is* a question for
    the web.
64. **A request is not a possessive.** "Can you please tell me about
    the scholarship?" carries a "me", and it went to the student's own
    record -- which holds no scholarship scheme -- while the waiver
    table sat in the corpus. A request phrase with no word of
    ownership in it is a question about the university; a request next
    to "my" is a question about the student.
65. **Half an answer is an answer.** "What is my CGPA and my
    attendance?" has two answers, and the model gave one of them and
    declined the other. The whole answer was scored as a refusal and
    the CGPA was thrown away with it. An answer that cites something
    is an answer; the refusal sentence beside it is the caveat, and it
    is kept and shown.
66. **The heading the university filed a passage under is evidence.**
    A third retrieval channel, beside the lexical and the dense one:
    a passage whose own heading covers the question's words is the
    passage the university meant. "Required Documents at Time of
    Admission" is the answer to a question about the admission
    requirements, whatever the scores say -- and when the heading
    covers most of the question, that passage is shown to the model on
    its own, because a model asked to choose between it and a careers
    page headed "Requirements" chooses the one with the literal word
    in it, every time.
67. **The model reads a repaired question.** A misspelling is not only
    a retrieval problem. The model reads the question as well as the
    passages, and a model that cannot read the question decides it
    does not know what is being asked: "What is the requirment for
    taking admission?" was refused with the answer in the passages,
    and the same passages were answered when the word was spelled
    correctly. The question handed to the model is the student's
    question with the corpus's own repair applied; **the gate still
    judges the words the student actually used**, and the student is
    still shown their own question.
68. **A source may hold the answer under a different name, and that
    is still an answer.** Rule 8 of the system prompt says it: a list
    of the documents needed *is* the answer to a question about the
    admission requirements; a per-credit fee and a total fee *are* the
    answer to a question about the fee. The model was refusing
    questions it had the evidence for, ten times over, because the
    evidence was not shaped like the question. Where the source does
    not give exactly what was asked, the answer says so in one line.
69. **A refusal is a refusal only when nothing was answered.** An
    answer that cites something is an answer, whatever else is in it.
    And a sentence that only *points at an office* — "please contact
    the Controller of Examinations office [S1]" — is a decline that
    is dressed as a citation, not an answer. A refusal has to be
    recognised in the language it was written in, too: a Bangla
    refusal the detector cannot see is scored as an answer.
70. **The heading channel reorders the passages; it does not add
    them.** A passage in neither the lexical nor the dense list is
    not evidence, however well its heading matches — letting it in
    widened the gate and let three more unanswerable questions
    through. And the gate's confidence is the best evidence over
    every passage, not the first one: the heading channel reorders
    the passages, and a heading is not evidence of *how well* a
    passage matches.
71. **A heading is a name, and a question-and-answer page is headed
    by its question.** "Required Documents at Time of Admission" is
    the answer to a question about the admission requirements; so is
    the FAQ entry that opens "What documents are needed at the time
    of admission?". But the *opening of any passage* is not a heading:
    tried, it made "Notable Alumni -- Department of Computer Science
    & Engineering ... CSE" the passage for "Who is the chairman of the
    CSE department?", and the model -- shown nothing but the alumni
    page -- said the chairman was not in the documents. So the opening
    counts only where the passage **is** a question and its answer.
72. **The API has to be able to say that it failed.** The plain JSON
    `/ask` dropped the error field, so a question the model backend
    could not answer came back as an ordinary refusal. That is how a
    coverage run against an exhausted API quota was scored as 31
    refusals and a pass rate of 57/72 when it was not a measurement of
    the assistant at all. `AskResponse` now carries `error` and
    `failed`, and the harness warns loudly when a run is not a
    measurement.
73. **The free tier's quota is 500 requests a day, and this
    project's own measurement spends it.** Each coverage question can
    make two model calls (the answer and the rescue), and a full run
    is 72 questions: a run and a half a day, at most. The 160-question
    model benchmark cannot be run at all on this key. Measure the
    retrieval side (`diagnostics/measure_retrieval.py`) and re-run the
    coverage when the quota is back.
74. **The best heading match wins, and a heading does not know the
    subject.** The rule used to take the best heading match that was
    *not* already in the cut -- the passage the fusion had left outside
    -- and it never considered the ones inside. "What is the tuition fee
    for CSE?" was answered with the Business Administration's fee table:
    the CSE table was the best passage *and* the passage filed under
    "Tuition Fees & Waiver", but it was in the cut, so it was passed
    over and the next department's table was shown on its own. Now the
    best heading match is taken whatever its rank, and it is shown on
    its own only when the evidence behind it is as good as the best
    passage's: every department files its fees under the same heading,
    so a heading cannot tell one department's table from another's.
75. **A measurement that cannot sign in is not a measurement.** The
    coverage harness builds the session cookie from whatever it is
    given, and given the whole `campus_pu_session=...` pair it built
    `campus_pu_session=campus_pu_session=...`. The service saw a token
    that matched no session, every personal question came back "sign in
    and ask again", and the run scored 32/72 -- a number about the
    harness, not about the assistant. The cookie is now normalised (a
    token, a pair or a whole header all work), and the harness says out
    loud, before it starts, whether the service accepts it.
76. **A question the model reads may be repaired by one typo and no
    more.** The retrieval may widen the search by two letters -- a wrong
    extra passage costs nothing. The question is not a passage: it is
    the student's own sentence. "What is the weather in Dhaka today?"
    was asked as "What is the water in Dhaka today?", because the
    corpus is a university corpus and holds no "weather", and it holds
    "water", two letters away. The model then reported, faithfully,
    that it could not find the weather in Dhaka, because it had been
    asked about the water.
77. **The refusal sentence has to fit the sources.** The model was told,
    in one sentence, to answer "I could not find that in the Presidency
    University documents I have" when the sources did not hold the
    answer. It then said exactly that -- about the weather in Dhaka,
    while it was holding the weather in Dhaka in its hand. A question
    answered from the open web now gets its own system prompt, whose
    refusal is about the open web and whose rule 9 says that a page
    from the open web is an answer. The corpus prompt is unchanged, byte
    for byte: the measured behaviour of a question answered from the
    university's own documents must not move because the web learned to
    answer.
78. **The query is the student's question as they wrote it.** An
    earlier version rewrote "Who won the last CSE programming contest?"
    into "Who won the last Presidency University CSE programming
    contest?", on the reasoning that the student means their own
    university's contest. It does help -- the search stopped answering
    with other universities' contests -- and it *cost* more: the open
    web holds the winner of the CSE Carnival, an inter-university
    contest, and the rewritten query could not find it. The decision to
    search is still made in code; the query is the question.
79. **A page with no table holds no data.** SIMS renders the exam page
    as the menu -- "Exam Schedule", "Exam Admit Card" -- with no rows
    at all. Read as a record, the menu said the student has an exam,
    and the model was asked for the invigilator of an exam the record
    does not have, and answered with a teacher from the faculty list.
    A line is a fact only if it carries a labelled value or the
    student's own id.
80. **The sources offered are not the sources cited.** The record
    passages are offered for every question about the student and the
    university's documents are offered for every question at all, so a
    list of the offered sources says only what was on the table. What
    says where an answer came from is the citation in the answer's own
    text: "[P1]" is the student's record, "[S3]" the university's
    documents, "[E1]" the open web. The harness judges the citation.
81. **The catalogue's expected words are what the source says.** SIMS
    prints the CGPA as "3.6", not "3.63", and the catalogue expected
    3.63 -- so a faithful answer was scored as a miss. A catalogue that
    contradicts the source measures the catalogue.
82. **A document is called by the name its own words agree with.** The
    same file arrives twice under two names, and de-duplication keeps the
    first. The CSE exam routine was first uploaded as "LAB Exam routine
    CSE" and later as "CSE Weekend FINAL Schedule - Fall 2026 (theory)" --
    and the second name is the correct one, because the file's own header
    says "FINAL Examination Schedule (CSE Weekend) Fall 2026". The
    first name is kept and stays searchable, but the name the document is
    *called* is the one its header agrees with (`corpus/naming.py`).
83. **The two exam schedules are told apart by the corpus's own word.**
    The laboratory schedule's header says "LAB. FINAL Examination
    Schedule" and the written one says "FINAL Examination Schedule"; a
    question that says "lab" asks for the first and a question that says
    "theory" or "final" asks for the second. The passages of the other
    schedule are not evidence for it, so they are taken out of the cut
    (`kinds.py`, and the `kind_weight` channel in the retriever). They
    used to be handed to the model together, and it answered a theory
    question with the laboratory date, room and teacher -- right words,
    wrong schedule.
84. **A service's contents are not in the university's documents.** A
    question about what a WhatsApp group said, or what is in the
    student's own Classroom, is answered from that service and never from
    the corpus or the web: "what is the latest on WhatsApp?" was
    answered with Meta's blog about WhatsApp's new features, and "any
    new message in the CSE group?" with the Canadian Securities Exchange.
85. **A passage that says the record does not hold it is the answer.**
    "Your SIMS record has no attendance page" and "Google Classroom is
    not connected" are answers the student can act on; "I could not find
    that in your own record" is not. The model read the passages that
    said so and refused them, so the passage is quoted instead of the
    refusal (`RECORD_LACKS` in the answerer).
86. **A row of a table is quoted whole.** The chunker overlaps passages
    so that a fact which straddles a boundary is not lost, and the
    overlap used to cut a row of an exam routine in half: the quoted
    passage began "26 Friday; Course Code: CSE401" -- the date and the
    number gone. The overlap now starts at a row boundary.
87. **The phone's history is pulled, and it is read whole.** WhatsApp
    pushes the conversations of a phone to a device that is *newly
    paired*, so the bridge asks for the whole history
    (`syncFullHistory`) and the messages are written with the time they
    were **sent**, not the time they were received: a message of last
    week was filed as having arrived a moment ago, and "what did they
    say last week?" could not be told apart from "what is the latest?".
    Pulling it again means pairing again (`POST /api/whatsapp/history`).
88. **The groups are known from the phone, not only from the messages.**
    A group the student is in and that has not said anything never
    appears in a message, so a list built from the messages could not
    hold it. The phone's list of chats and the metadata of each group
    are written down, with the unread counts.
89. **A group the phone names only by an identifier is still the
    university's if it talks about its courses.** "CSE401" in a group is
    this university's course, whatever the phone calls the group.
90. **All the student's own groups are shown; only the university's are
    learned from.** The student asking "what are my unread messages?"
    is asking about their own phone. What goes into the corpus stays
    narrow: this university's groups, naming one of its courses.
91. **A record without a timestamp looks stale for ever.** The WhatsApp
    record was written without one, so 118 messages of history sat in it
    and the assistant still said that no message had arrived.
92. **A fact about the student is kept apart from a word.** `profile.py`
    holds what she told you about *yourself* -- your name, your semester
    -- and `memory.py` holds your *words* -- "hw" means "homework". The
    separation is the point: a wrong word changes what the question is
    about, and that is fatal, while a missing fact about you only makes
    an answer less personal. A lesson about a word is **not** a fact
    ("hw means homework" must not be filed as "your hw is homework"), and
    a fact without a name in it is not filed at all.
93. **A reminder with no time in it is refused, not guessed at.** A
    reminder that fires at the wrong moment is worse than no reminder,
    so "remind me to submit the assignment" is answered with a question
    -- *"tell me when"* -- and only a time the student actually gave is
    used. The moment is the student's own clock, and a reminder is said
    **once**: it is marked done when it rings, so the alarm does not go
    off every two minutes.
94. **An important thing always says why it is important.** The triage in
    `important.py` is a sum of named weights, and each weight carries the
    words that earned it, so the reason given to the student is the
    reason that was actually used. A student told that something matters
    is entitled to ask why, and "because the words in it look important"
    is only an honest answer if it is true.
95. **A surprise may not be wrong.** Whatever PUPA brings is either a
    true thing about the student's own record -- and the payload says
    where it came from -- or a drawing of a cat, which cannot be false.
    There is no model in `surprise.py` and no encouragement that is not
    attached to something real. It comes once a day, because once a
    minute is a noise and a student who reads past it stops reading the
    panel.
96. **A module may not reach past the top of the package.** A module that
    sits directly in `campus_pu/` may use one dot in a relative import;
    a second dot raises an ImportError *when that line is reached*, and
    in a place that catches every exception it is a bug that never shows
    itself. Two such lines existed in `personal.py` -- `from ..commands
    import Records` -- and they silently emptied the student's own
    record: the announcements said "I have nothing of yours yet" about an
    account with everything connected, and the commands answered with
    nothing. `tests/test_relative_imports.py` now checks the rule, and
    `tests/test_pupa_memory.py` keeps the endpoints honest.
97. **An exception that is swallowed must not be able to hide a mistake.**
    Several places catch every exception so that one broken source
    cannot take the whole page down. That is right, and it is also how
    a missing `import time` sat unnoticed for a long time: the counts
    were never written, so every poll announced the same thing again for
    ever. The rule that follows: when a `try` swallows everything, the
    thing it guards must be **tested from outside**, so that a broken
    import shows up as a failing test and not as a strange answer.
98. **PUPA must never stand on a word, and the rule is measured.** The
    floor band between the conversation and the composer is hers, and
    she is 132px tall and the band is 132px tall, so she fills it
    exactly. That only works if the band is **where she last measured
    it**: the page carries on without her -- the welcome screen is
    drawn, the student's own chips are added, an answer arrives -- and
    every one of those moves the floor. So a walk measures the room
    before it starts, and a `ResizeObserver` on the floor and the thread
    puts her back on her band when the room moves. She was once left
    29px below her own band, with her feet on the command chips.
    The `data-pupa` attribute carries her box and the boxes of the
    thread, the floor, the composer and the chips, so the browser can
    be asked for the numbers instead of a screenshot being squinted at.
99. **The browser that signs in to Google must not say it is
    automated.** A browser started *by the automation library* carries
    a switch that every page can read, and Google answers such a
    browser with "This browser or app may not be secure" -- which is
    exactly what happened: the window opened, the form was filled in
    correctly, and the sign-in was refused for being a program rather
    than for anything the student did. So the **student's own Chrome**
    is started here, with a temporary profile and nothing on the
    command line that announces automation, and the automation library
    is *attached* to it over the DevTools protocol. The measurement is
    in `diagnostics/_check_google_browser.py`: the browser this project
    starts answers `navigator.webdriver` with `false`. The temporary
    profile is deleted afterwards, so the only copy of the session is
    the encrypted one the account store keeps.
100. **A refusal is read out of the page, and the page's words are read
    exactly.** Google writes "Couldn't find this account" with a
    typographic apostrophe, and a marker with a straight one does not
    match it: the sign-in reported "something went wrong" for an
    address Google had plainly refused. So the apostrophe is
    straightened before the words are looked for, a captcha -- whose
    words live inside a frame of their own -- is named by the address
    of the page instead, and a second factor is named the same way.
    Each refusal has a message of its own: a student must not be sent
    to change a password that was fine.
101. **The form is a conversation, and the wait is one loop.** Google's
    sign-in asks for the address, waits, asks for the password, waits,
    and may ask for a captcha or a code in between. So the loop watches
    for the password field and types the password into it the moment it
    appears, watches for the session the whole time, and reads a
    refusal off the page the moment one is put there. And Google is
    slow -- its answer about an address sometimes takes minutes and
    sometimes never comes -- so when it is slow the window is **handed
    to the student** rather than the attempt being given up: the panel
    says the window is waiting for them, because a person who is
    already looking at the form can press the button that a script
    cannot press twice.
102. **The stride is set from the walk, and it is measured.** The stride
    was a fixed 0.62s and the walk was whatever the script asked for,
    so a walk of one and a half seconds stopped half a stride later and
    the last half stride slid along the floor. The page now sets the
    stride to a whole number of strides inside the walk, and
    `diagnostics/_check_pupa_learning.py` reads the number back out of
    the running page: a 1.32s walk gets a 0.662s stride, which is two
    whole strides. **A walk that is not a whole number of strides
    slides, and sliding is the thing that was wrong.**
103. **What was learnt is told, and the learning is drawn.** The service
    says what a lesson taught (`learned` on the `done` event), and the
    page draws it: wide eyes, sparkles, and a bubble that names the
    word and its meaning. A sparkle on its own tells a student
    nothing, so the bubble has to say it -- and the page must never
    guess that a learning happened.
104. **The live suggestion never takes the line away.** While the
    student is typing, PUPA reads the line and offers what she thinks
    was meant, before the button is pressed. The offer sits **above the
    composer**, and pressing it **puts the phrase in the composer**:
    the student can send it, change it, or ignore it. A suggestion
    that edits the line is a suggestion that has taken something away.
105. **A reminder about something in the record takes its time from the
    record.** "Remind me about the lab report" names a thing the
    student already has, and the record knows when it is due, so the
    reminder is set for the morning of the day before it. A reminder
    about anything else is still **refused**, and the student is asked
    when: a reminder that fires at the wrong moment is worse than no
    reminder at all.
106. **Today is the student's day, not Greenwich's.** The machine is the
    student's own and its clock is their clock, so "today" means their
    today. Between midnight and six in the morning the two are
    different days, and a student told that nothing is due today when
    it is due in four hours has been told something untrue.
107. **`campus_pu.knowledge` must be importable on its own.**
    `corpus/pipeline.py` needs `MANUAL_DIRNAME` from `knowledge`, and
    `knowledge` needs the pipeline -- so the name is imported *late*, at
    the point of use. Moving that import back to the top of the file
    makes `import campus_pu.knowledge` fail with a half-initialised
    module, and the failure looks like a missing file rather than a
    circle.
108. **A file on a phone is read by the corpus's own readers.** Not by a
    second implementation. A PDF is a PDF, a spreadsheet is a spreadsheet
    and a photograph is a photograph that needs OCR, and the three of them
    are already read that way for the documents the student uploads. A
    second reader for the phone's files would drift from the first one
    and be wrong in a way nobody would notice.

109. **A cat that is carried is carried the way a cat is carried.** One
    arm straight out to the side, the other paw up over her face, the head
    cocked over towards the paw, and a hand closed round her chest. A cat
    held with its legs hanging and nothing else is a cat that is being
    carried by something that does not know what a cat is. The parts are
    drawn on her all the time and shown only while she is held -- the way
    the loaf is drawn and shown only while she sleeps -- and her ordinary
    arms are put away while she is carried, because a cat with three arms
    is a drawing and not a cat.
110. **The paw over her face must not be the colour of her face.** A paw
    in the colour of the face is not a paw over the face; it is a face. It
    is drawn in the darker fur so that it reads as a paw in front of the
    eye. And the cat has to be looked at **closely** to judge this: at 78
    pixels wide, a screenshot of the whole page cannot tell you whether
    her paw really is over her eye. `diagnostics/_zoom_pupa.py` takes the
    close shot.
111. **A hand is a hand and not a mitten.** A palm with fingers on it, and
    a wrist that goes off towards the edge of the page. The first version
    was a blob with a sausage stuck to it, and the sausage read as a
    sausage.
112. **A mouse over the cat is a hand on the cat.** A stroke is a short
    movement of the mouse, and a few strokes together are a cat being
    petted. A finger on a screen is a drag and not a stroke, so touch is
    left for carrying her. A cat that is being petted closes her eyes and
    purrs -- one that is being petted and still stands there with her
    eyes open has not noticed.
113. **The gaze moves the eyes and not the head.** The eyes sit in a group
    of their own, so that the gaze can be slid without touching the
    expression: an expression scales the eyes and the gaze moves them, and
    the two must not fight over one transform. The whole head is not
    turned, because a head that turns with the mouse looks like a puppet.
    The eyes move less when the mouse is far away -- you do not stare at
    something across the room.
114. **She says where she is looking and not how much she has read.**
    *"Looking in your Google Classroom..."* tells the student which of
    their own things she is about to open; *"Reading 3 passages"* tells
    them nothing. And the name of the place is the **document** of the
    source, not its label: the label is the citation mark (P1, P2), and
    *"Looking in P1"* is the mark and not the place.
115. **A cat that greets you differently every time is not greeting you.**
    Clicking her says the same line every time -- "Hello, I am PUPA. How
    can I help you?" -- and the line names who she is and what she is
    for.
116. **A cat that is left alone goes to sleep.** When the tab is hidden she
    curls up, and when you come back she stretches and says so. It costs
    nothing, and it is what a cat does.
117. **The account chooser's tile is a button.** The element that carries
    the address is not always the element that can be clicked: Google's
    account tile is a `<button>`, and the `<li>` around it is a wrapper
    with no handler on it. Clicking the wrapper is clicking nothing, and
    the sign-in then stands on the chooser for ever.
118. **The password is answered before the account.** A page with a
    password box on it is a page that wants the password, and nothing
    else on it is an answer to that -- the address is still in a corner
    of the password page. A reader that looks for the account first
    clicks the address and goes back to the beginning of the step, and
    the password it already had never gets typed.
119. **A renewal is kept even when the reading failed.** Google's journey
    hands out new cookies on the way, and they are the session that is
    alive. A reading that throws them away makes the next reading start
    from the dead session again.
120. **One question, one answer.** The panel and the answer both ask
    which of Google's four states the connection is in -- `oauth`,
    `session`, `linked` or `none` -- and they ask it in one place, so a
    panel that says CONNECTED cannot stand next to an answer that says
    "not connected".
121. **Only the student takes a connection apart.** `store.disconnect` is
    called from exactly one place: the DELETE route the Disconnect button
    calls. The reading, the refresher and the renewal never remove a
    connector, and a failed reading never takes the connection away.
122. **A carried pose is drawn, not transformed.** She does not stand on
    her feet while she is being carried: the legs that reach the floor
    are put away and legs that dangle are shown instead. A paw over the
    face has an outline of its own, or it is a patch of the same colour
    lying on her eye; and each finger of the hand has a dark edge under
    it, or the four of them run together into one striped blob.
123. **The carried pose is the cat, and only the cat.** One arm out to
    the side, the other paw up over her face, her head cocked over
    towards it, and the legs that dangle. The human hand that was drawn
    round her chest read as a second creature grabbing her, and it is
    gone: **the somebody who is carrying her is not part of the cat.**
    The first attempt at this rule took away the wrong arm -- PUPA's
    own. The arm that reads as grabbing is the human one.
124. **The panel shows the reading the answer was built from.** A
    password session cannot renew itself over plain HTTP -- there is no
    way to answer Google's password prompt without a browser -- so a
    panel that makes a reading of its own says "sign in again" as soon
    as the session has gone old, while the answer, read in a browser,
    works. The record drawer shows the record the answering path keeps.
125. **A carried cat wants out, and says so.** The motion of the
    carried pose is a struggle and not a sway: the body wriggles, the
    legs kick out of phase with each other, the arm paws at the air,
    the paw slides off her eye, the head turns to look back over her
    shoulder, the ears go flat and the tail lashes. **Each of those
    animations is under a second**, because a cat that wants out does
    not wriggle politely. She says so as well, and keeps saying it: the
    nagging is an interval, and `setState` stops it the moment the
    state is not "held", so it can never outlive the carrying.
126. **The model does the matching, and word-overlap is only the
    fallback.** The model is asked which passage answers the question
    -- "Which passage above answers the question? Answer with that
    passage's label and nothing else" -- and its answer is the one
    that is used. Counting words was never enough: "what" and "my"
    are the shape of a question, not its subject, and a gap note that
    shares "exam" with the question won.
127. **A note about what the record does not hold is not the answer.**
    "What is my exam syllabus" came back as "the exam page of your
    SIMS could not be read" while the classroom passage beside it held
    the teacher's own post about that very syllabus. So the rescue
    fires for the student's own record too (not only when the corpus
    opened the gate), and the note that goes with it names the
    gap-note passages **by their labels**: "one of these is a note"
    leaves the model to work out which one, and "P4 is a note" does
    not.
128. **A passage is cut around the words of the question, and it is cut
    in three.** The classroom holds every course, every assignment and
    every post, and the teacher's post sits in the middle of it; the
    passage that answers "when is my next exam" is 5,400 characters of
    "these courses are NOT on the student's register", and the
    student's own rows are at the **end** of it. So the head, the
    window around the question's words and the tail are shown together,
    and the model is shown the same three, so the model sees what the
    student will be shown.
129. **A Bangla question is matched by the English words it stands
    for.** The passages are in English and the question is not, so the
    glossary's words are asked for as well: without them every
    comparison came out at zero and the passage that held the answer
    looked like a passage that held nothing.
130. **"Give reply in English" is the last answer in the other
    language.** It is recognised only when it says nothing else, so
    "what does the syllabus say in English?" is still a question. The
    previous question is asked again, rule 6 of the system prompt is
    **replaced** rather than obeyed, and the thread is not shown to
    the model: the model copies the answer it can see, and the thread
    holds the answer the student is asking to leave.
131. **A lecture is not an assignment.** Google says what kind a piece
    of coursework is, and the command and the classroom passage both
    read it now. Telling a student they have work to do that they do
    not have is telling them something false.
132. **A correction is the last question asked again.** "These are
    lectures not assignments" names a word of the last answer and
    denies it. It is narrow on purpose -- "I do not have assignment 1"
    denies "have", which the last answer did not say, and that is a
    new question -- and when the last answer was a command's, the
    command is done again.
133. **The account lives in one place on the machine.** The accounts,
    the connections, the conversations, the records and the key they
    are encrypted with live in `%LOCALAPPDATA%\CAMPUS.PU`, shared by
    every copy of CAMPUS.PU, so a connection the student made once is
    a connection they keep. The accounts of an older copy are brought
    there when it starts -- the newest of each service wins -- and the
    old file is never taken away. A copy that is told where it lives
    (`--root`) keeps everything of its own and is a separate
    installation.
134. **The bundle check keeps its own accounts, and reads the doctor's
    complaints where they are.** The accounts live in one place on the
    machine, so the check must point `CAMPUS_PU_ACCOUNTS_DIR` at a place
    of its own: otherwise it makes its throwaway account in the
    student's own database, and the second run of the check finds that
    account already there and refuses to make it again. The doctor
    answers two probe questions and prints the answers, and an answer is
    markdown -- it carries its own `- ` bullets -- so the complaints are
    reads from under the `PROBLEMS` heading, not from every line that
    begins with a dash.
135. **The phone belongs to an account.** The linked phone is recorded
    against the account that scanned the code, and its messages are read
    for that account and for no other -- a phone is somebody's own, and
    the messages in it are theirs. Its home is beside the accounts, so a
    link follows the account from one copy of CAMPUS.PU to the next, and
    a session that was already linked is moved rather than asked for
    again.
136. **A bridge that is running but has not spoken yet is starting.**
    The library the bridge loads takes ten seconds, so for ten seconds
    there is no code and no answer. Saying "not started" then is a lie,
    and it is the kind of lie that stops the panel asking again -- so
    the code arrives at nobody. The request starts the bridge and
    answers at once; the panel asks every two and a half seconds.
137. **The bridge is watched, and the phone has a clock of its own.** A
    bridge is a child process, and child processes die for reasons that
    have nothing to do with the service, so the bridge is started again
    when it is found dead -- the session is on disk, so it comes back by
    itself. The phone is read every few seconds rather than every five
    minutes, because a message in a group chat is a question being asked
    now, and the point of linking a phone is that PUPA hears about it
    while the conversation is going on.
138. **The bridge keeps trying, and the panel says why.** A network that
    is down comes back, and a bridge that has given up is a phone that is
    never read again -- the student would have to press the button once
    more to find out that the network had come back. So the attempt is
    made again, and the pause between attempts stops growing at a
    minute. And the bridge's own words about the failure are on the
    card: "the bridge could not be started" says nothing about whether
    to wait, to press the button again, or to look at the network.
139. **A restart that does not restart is worse than no restart.** The
    pid file is a hint -- it is written by whoever started the service
    last and it is stale the moment that service dies by another road --
    and the port is the truth. So the restart asks the port who is on
    it, stops that, and then says which process is serving and when it
    started. A health check that is answered by the service that was
    meant to be replaced is a restart that lies.
140. **"Next" is not a thing a document has to contain.** The gate counts
    how much of a question's content words the evidence covers, and it
    refused "which exam is next" because "next" was in no passage. But
    "next" says *when*, not *what*: no document ever says "next", and the
    answer is found by comparing the dates in the document with the date
    of the day. So the order words are dropped before the coverage is
    counted, with the question words, for the same reason.
141. **The model is told what day it is, when the question asks about
    *when*.** The schedules say "4 January 27" and "18 January 27", and which
    of them is still to come is a comparison against today -- a
    comparison the model cannot make when it has not been told the day.
    The date goes into the prompt, and only for a question that asks
    about *when*, so every other question's prompt stays byte for byte
    what it was.
142. **A document's heading is not the document.** A schedule is filed as
    a heading -- the title and the times -- and as rows: the dates, the
    courses and the rooms. The heading is short and full of the words
    the question uses, so it took the cut on its own and the rows were
    left outside it. The rows come in beside the heading, and beside
    it in the list: the answering layer reads the *first* passages, and
    a row at the end of the list is a row that is never read.
143. **A row must say which day it is, not only what time.** The final
    schedule writes a date and a time in every row, and the join kept
    the time and dropped the date -- so the line it made for the
    student's own row said what time the exam was on and never said
    what day. A date and a time are two different facts, and a question
    about *when* wants both.
144. **The student's own rows come first.** The passage said what the
    student can take, and then -- twenty-four lines later -- said which
    rows are the student's own. Every line of those twenty-four was
    somebody else's exam, and the rows that answer "which exam is next"
    were the last thing in the passage. So the passage answered a
    different question first, and the model read it and said the
    documents did not hold the answer. The rows were there. They were
    simply at the end.
145. **A reply carries no metrics.** "1/2 citations point at a passage
    that supports the sentence (100%)" is the inside of the answering
    layer, not an answer: a student cannot act on it, and under every
    reply it read like a fault in the reply. The numbers stay in the
    payload, for the checks and for the benchmark.
146. **The name of a thing is not said twice.** The fallback quotes a
    passage and labels it -- "Your WhatsApp messages" -- and the passage
    itself begins with the same words, so the reply said the name once
    in the label and once in the quote.
147. **A button that is shown has to be pressable.** The button was
    turned off when it was pressed and only turned on again when the
    request *failed*, so after one press it was dead for the rest of the
    panel's life: the student could not ask again without reloading the
    page, and a card with a dead button looks broken rather than busy.
148. **The panel must not disagree with itself about the phone.** The
    card said "not linked" and the connections list beside it said "your
    phone is linked" -- the list took the word from the *record* and
    never asked whether the bridge was talking to WhatsApp right now.
    "Connected" is the live truth, the same word every other connector
    uses, and the record is reported beside it so nothing is lost.
149. **A classroom is more than one student.** The machine keeps an
    account for each of them, and each account keeps its own SIMS
    record, its own Google account and its own phone, so the assistant
    answers for whoever is signed in. The account that was here first
    looks after the machine: it is the only one that may add a student,
    switch to one or take one away. The list carries no secret -- no
    password, no token, no SIMS account -- and a student who is taken
    off the machine leaves nothing of their SIMS password behind.
150. **A passage must speak the question's words.** The rows that are
    the student's own are their exams and their classes, and the
    passage did not say so -- so a model asked "which exam is next"
    looked for the word "exam", did not find it, and found it in a
    WhatsApp message instead: it answered with a classmate saying
    "tomorrow there is an exam at eight" and the date was nowhere. The
    rule the rescue already states is the rule that answers it: a
    passage that speaks to the question's words is the answer.
151. **A date's full stop is not the end of a sentence.** The university
    writes "4 January 27", and the sentence was split after "Dec." -- so
    the claim lost its citation, the answer was told that a sentence
    carried none, and the citation beside it was reported as pointing
    at nothing. Only an abbreviation that a **number** follows is
    protected: "Dec. 26" is a date, and "the exam is on 4 Dec." is a
    sentence that ends.
152. **A note the answer already says is not said again.** The model is
    shown the record's own note and often repeats it, and the note was
    added again on top of that: the reply carried the same two lines
    twice, and the copy the model wrote has no citation -- so the
    interface warned about the one sentence the student most needed to
    read.
153. **A note about a page that would not open is not a claim.** It is
    the record's own words, and the interface shows it to the student
    with the connections it belongs to. Counting it as a sentence that
    carried no citation put an orange warning under a correct answer,
    which reads as though the answer were wrong.
154. **A note the answer carries is not shown again in the box under it.**
    The answerer refuses to *add* a note the answer already says, and
    the page keeps the same rule: the note is not said a second time in
    the "Your connections" box. The reply carried "The exam page of
    your SIMS could not be read (nothing was found there)." twice -- once
    as the answer's last paragraph and once in the box -- and a student
    reads the second copy as a fault in the answer. A box with nothing
    left in it is not drawn at all. The rule is the same one in the two
    places that show the note, so that the two cannot disagree.
155. **The chip beside the work is where Classroom says the state.** The
    Classwork list writes it there: "Completed Assignment" for work the
    student has handed in, "Assignment" for work they have not. The
    chip is read first, and the longer phrase is found first -- "not
    turned in" holds "turned in" inside it, and "turned in late"
    holds it too, so a work that was never handed in was being read as a
    work that was. A single word has to be a whole word: "template"
    holds "late" inside it, and a piece of work is not late because its
    title mentions a template.
156. **A state that is not there is unknown, and stays unknown.** A
    record that says nothing about what the student did is not a record
    that says they did nothing. The commands said "not turned in"
    because there was no state to read, and the student was told they
    had not handed in work they had. An unknown state is said as one:
    "the submission status could not be verified from the available Classroom data".
157. **"Completed" and "late" are work the student has done.** The
    Classwork list writes "Completed Assignment", and Google writes the
    state LATE for work that was handed in late. Both are the student's
    own work, and both are handed in.
158. **The passage must leave no gap.** The passage the model reads
    said only the title and the due date of the work the student had
    handed in, and the model wrote "was not turned in" into the gap. A
    passage says the state, and when the classroom says nothing about
    it, the passage says that too -- so there is nothing left to fill.
159. **A warning about another section does not land on the student's
    own section.** The answer quoted a message from the student's own
    class group -- "CSE401-19" -- and warned that the time and the room
    in it were not theirs. The section in the row was theirs, and the
    warning was about nothing: there is no time and no room in a
    message. A row that names their own run of the course is theirs, and
    a warning about a time and a room needs a time and a room.
160. **The words a student uses for handing work in are words that mean
    coursework.** "CSE403.17 i have turned in" read no topic at all, so
    the classroom was never read and the answer came from the schedules
    -- the exam rows, not the assignment the student was asking about.
    "Turned in", "turned it in", "handed in", "submitted" and
    "submit" are the words now.
161. **A label is not a passage.** The first chunk of a document is
    sometimes the label of what follows -- "Final Exam Suggestion" and
    the group it came from. The label holds the words of the question,
    so it is found, and the list it names is in the chunks that follow.
    The content comes in beside the label, the way the rows of a
    schedule come in beside its heading, and each chunk is quoted with
    its own label so that the citation points at the text the student
    is shown. The chunker is not touched by this: a chunk stays filed
    under the section its own text came from.
162. **A file can arrive inside a wrapper.** A document with a caption,
    a message that disappears, an edited message, a picture in an
    album: the file is one layer down, inside a wrapper that carries
    nothing else. The bridge used to look at the top layer only, so
    such a message arrived with no words and no file -- and was dropped
    before anything was written down. A message that arrives with
    neither words nor a file is written down in the log as well, so a
    shape the bridge does not know is visible instead of invisible.
163. **A mime type is not a file name.** "application/pdf" has no dot in
    it and no extension at all, so the extension has to be looked up.
    Asking the mime type for its extension with the function that asks
    a file name always answers "no extension" -- so every file that
    arrived without a name of its own was written with no extension,
    and the reader, which works out what a file is from its extension,
    read a photograph as a page of text. The extension comes from the
    type the file arrived as, and the name the sender gave it is kept,
    because that name is what the student recognises.
164. **A sound is not text.** A voice note and a video have no words in
    them for the reader to find. Reading a sound as text does not
    produce text: it produces noise, and noise that is saved into the
    corpus is noise that answers questions later on. They are kept, and
    they are not read.
165. **A file that was read is not read again.** The history the phone
    pushes overlaps itself, and every push would download the same
    notice again. The file that is already on disk is the same file,
    and the message that is already in the log is the same message --
    unless it has **grown**, and a file that has just been downloaded
    is worth saying: the line that is already there does not say it.
166. **A file the student sent themselves is not kept.** The assistant is
    here to read what the university told the student. The student's
    own pictures are not that, and on a machine whose disk is nearly
    full a holiday video is a real cost for nothing. The message is
    still written down; only the file is left alone.
167. **The phone's history is asked for, not waited for.** WhatsApp
    pushes a phone's history to a device that has just paired, so the
    history used to mean pairing again -- and pairing again means the
    student scanning a code. The library can also ask the server for
    the messages the server still holds (the same `offline_batch` the
    library sends when the server sends its preview) and for the whole
    of the message collection. Both are behind a door of its own, on
    the loopback interface, with the token.


168. **A number is a course.** "my marks 403" is "my CSE403 marks"
    with the letters left off, the way a student types on a phone. The
    **register** says which course the number is -- the course of the
    running semester, which is what the question means -- and the
    corpus writes that course on every row of the teacher's sheet, so
    the question is searched for with the code. The gate is asked about
    the question as the corpus writes it, "my marks CSE403", because
    "403" is not a word in a sheet that says "CSE403-17" on every row,
    and judging a student on a word the corpus never uses is how a
    question with the answer in it gets refused. The number is read
    only where the question is about a result: "room 403" is a room.
169. **One letter typed wrong is one course; one digit typed wrong is
    another.** "my CSC 403 result" is CSE403 with a letter gone wrong on
    a phone keyboard, and a student is not helped by being told their
    record holds no result for a course they are sitting in. The
    closeness is one **letter**, and only among the codes the record
    actually holds: CSE403 and CSE404 are two courses, and so are
    CSE403 and CSE401, which differ by a digit.
170. **The record says where the grade is missing, not that there is
    none.** "Your SIMS transcript holds no grade for CSE403" is true,
    and it can be answered from. "Your record holds no result" reads as
    "you have no mark", and that is false to a student whose teacher
    has sent them a sheet with the mark in it. The record knows what it
    holds; it does not speak for the files.
171. **The student's own row is found by their id.** The university
    gives a student an address that is their id
    ("241000001@student.presidency.edu.bd"), and the teacher's marks
    sheet prints that id beside every student's row. The register
    cannot say whose row a row of a sheet is -- a register holds
    courses, not students -- but the id can. A row that only carries
    the number in a long line of names and numbers is a table that was
    read badly, and it is not a row.
172. **A row that stops early is that row before it was filled in.** Two
    copies of the same sheet are often in the phone: the teacher posts
    it, and posts it again after a mark is written in. The row of the
    first copy is the **beginning** of the row of the second one, so
    the fuller row is the answer and the unfinished one is left out --
    quoting both would read as two marks. The row is looked for in
    every copy at once, not in one document at a time, or the copy that
    comes first in the ranking decides the answer.
173. **The library's own guard on the whole history is kept.** The
    bridge asks for the phone's history (`syncFullHistory: true`), and
    the library decides how much of it: the recent history carries this
    semester's files -- the marks sheets, the notices, the schedules --
    and the whole archive is another 1.6 GB of a phone's past that has
    nothing to do with the student's course work. The history arrives
    as its own event (`messaging-history.set`), not as messages, and
    the bridge has to listen for that event by name.


174. **The student's own row is the passage.** A marks sheet holds a
    row for every student of the class, and the model has to pick one
    out of thirty -- from **two copies** of the same sheet, one of them
    posted before the mark was written in. So it quoted the name of the
    file, or it refused. For a question about the student's own mark in
    a course the question names, the passage shown is that row, under
    the name of the document it came from: the name is what makes the
    passage answerable ("my marks" is a question about a file), and the
    row is what the file says. The row is in the passage, so the
    citation still points at the file, and the rest of the sheet was
    never about the student.
175. **The most specific evidence is read first.** The record's passage
    says the transcript holds no grade for the course -- true, and the
    reason the row was looked for -- and a model that reads that first
    opens its answer with the absence of a grade and gives the mark
    second. So the row is the first thing the model reads, and the
    record's passage says "not yet" and says why: a course of the
    running semester has its marks given in a sheet before they are
    entered in the transcript.
176. **A due date without a year is the day nearest today.** The
    Classroom writes the day it wants the work in the way it shows it
    to the student -- "Dec 12, 6:00 AM" -- and not as an ISO date, so a
    reader that only understood "2026-12-18" dropped every piece of
    pending work: the student was told "nothing is missing" while three
    assignments were waiting for them. So the date is read in the
    spellings the Classroom writes it in, and a date with no year is
    the nearest such day to today. The rule is in one place
    (`commands.as_date`), and the triage reads it from there.
177. **"What you have missed" is everything.** Not only the work: the
    messages that arrived in the groups, the sheets and the meetings
    that came with them, and the files that came to the phone. A
    student who asks what they have missed wants the whole of it, and
    "ask me for them and I will list them" is a second question when
    they asked one. And "nothing is missing" is only said when there is
    nothing -- "I could not look" is a different sentence, and only one
    of the two is true.
178. **A pushback is about the last answer, and is never off topic.**
    "That's wrong" names nothing of the university and nothing of the
    record, so it fell into the third door and was answered with the
    refusal that says the question is outside what this assistant is
    for. It is the student talking about the answer they have just
    read, and the answer to that is to look again -- and, for a list,
    to show the **whole** of it, because the eight lines on the screen
    are a preview and what the student is objecting to is most often
    what the preview left out.
179. **"Show all" is a command.** It names nothing and asks for no
    fact, so it was refused as well. It is now a command of its own,
    and the preview says how to ask for the rest.
180. **Every item and every notice carries the address of the thing it
    is about.** A piece of classroom work carries the classroom page it
    is in -- the course's own id is in the record -- and a message
    carries the sheet or the meeting that came with it. A notice with
    no address of its own opens the panel. A line the student cannot
    open is a line the student has to go and look for.
181. **A group is named by its name and not by its identifier.**
    "120363410108310459@g.us" is not something the student can look up,
    and it says nothing about which class a message was about.
182. **A file that was read on an earlier pass is still a file that
    arrived.** It was skipped -- so it was not read a second time -- and
    so it was never written into the record, and the marks sheet that
    was sitting in the folder was not in the answer to "what have I
    missed". It is read back out of the document it was saved as, so
    the record holds every file that arrived.
183. **The notices say what arrived, and they are looked for every
    thirty seconds.** "3 unread messages in your WhatsApp groups" says
    that something happened and not what; the one line of the newest
    message is what makes the notice worth reading. And a message that
    arrives in a group is a question that is being asked now, and not
    in a minute and a half.
184. **The tips and the recommendation are written by the model.** The
    offers beside the box used to be matched by rules: the line the
    student wrote was compared with the words of a command, and the
    closest one was offered.  That could not tell the difference
    between "what is due" -- which for this student means three
    assignments waiting in CSE437 -- and a generic "Assignments" chip.
    So the model is given the student's own record (their courses, the
    work that is waiting, their groups, what has just arrived) and the
    line they wrote, and it writes the questions they would usefully ask
    next.  It is also told the commands PUPA can run, because a model
    asked "what would this student ask next?" and told nothing about
    the assistant answered "Do I qualify for the Mid Exam Makeup
    Assignment?" to the line "what is my cgp".
185. **The rules answer whenever the model cannot.** A suggestion is a
    nicety, and a nicety that fails must not take the answer with it.
    The same is true of the model's answer when it cannot be read: the
    rules answer, and the student never sees an empty strip.
186. **The student's own words stay on the screen.** The tailoring is
    behind the answer and not in it: the recommendation says the line
    back to them, the bubble shows what they typed, and the
    conversation is stored with their words and not with the model's.
187. **A question that points at the answer before it is written out in
    full.** "When?" and "why?" cannot be answered by anybody on their
    own, and PUPA answered them with the refusal that says the question
    is outside what she is here for.  They are questions about the
    answer that came before them.  So the model is asked to write the
    full question -- "When does the next semester start?" -- and that is
    the question that is asked.  And when there is no model, the
    question before it is asked again, which is the old answer and the
    right one.
188. **The questions the model wrote go in the row under the box.** They
    were being put on the welcome screen -- the one screen a student
    sees once -- and the row under the box is where the student is
    looking.  A chip that repeats a command is left out, because the
    commands are already in that row and saying "Classrooms" twice says
    nothing twice.
189. **The cards are ordered by what the student needs now.** The
    score says whether a thing matters **at all** -- the words in it --
    and the need says whether it matters **today**.  Ordered by the
    score alone, a message from last month about marks sat at the top
    of the list, above the assignment that was due tomorrow, because it
    said the word "exam" and nothing else did.  So there is a second
    number, and the two ladders are interleaved on purpose: an action
    needed today outranks information, and information from today
    outranks work that is due next week.  Work that is past its due
    date is the most needed thing there is, and work that has already
    been handed in is not needed at all.
190. **The cards are asked for again from time to time.** What matters
    now is not the same thing at nine in the morning as it is at nine at
    night, and a message that arrives while the drawer is open is a
    thing the student needs to see.  So the panel is asked again every
    two minutes while it is open, and again the moment the student
    comes back to the tab; and the row under the box -- the questions
    the model wrote from the student's own record -- is asked again
    every two minutes too.
191. **A question about the student's own work is answered out of that
    work.** "What do I need to include in the Assignment on Pathao's Web
    Technologies for 263 CSE403.17 Internet and Web Technologies?" was
    answered with the courses, the timetable, the profile, the register
    and the classroom quoted one after another, and no answer.  Three
    faults, one question.  The course code in the question made the
    register be read as well -- but the register is not what answers a
    question about the work in a course, and the model was handed six
    passages and answered none of them.  So a question about the
    coursework reads the coursework and nothing else.  And "Internet
    **and** Web Technologies" is a course title, not two questions: the
    two halves of a question have to be about different things before it
    counts as two.
192. **The coursework is not the record.** The record holds the
    student's facts: their CGPA, their dues, the courses on their
    register.  The coursework holds what the teacher **wrote**, and what
    the work itself asks for.  A model told to answer from the record
    read the coursework as more of the same and declined -- "I could not
    find that in the Presidency University documents I have" -- while
    the teacher's own post, in front of it, listed the very topics the
    assignment was about.  So the model is told what those sources are
    for, and the rule is said as an order, not as a permission: a model
    that is allowed to decline, declines.  Measured on the same
    question, on the passage the service really sends: worded as a
    permission, six answers out of eight; worded as an order, eight out
    of eight.
193. **A reading that holds less is not a newer truth.** The classroom
    is read live, and the reading is not always whole: the cards
    sometimes come back empty, and the coursework and the stream
    sometimes come back with half of what they held last time.  Such a
    reading was written over the copy that held everything, so the copy
    held nothing, and the answer was built on a classroom with one post
    and no words in it.  So a reading is weighed -- the courses, the
    assignments, the posts, the words in them -- and a reading that
    weighs less than the copy already kept is not kept.  The kept copy
    is used instead, and the student is told that they are reading an
    older one.
194. **A connection that says nothing is not a connection.** The SIMS card
    showed a green badge and the words "password saved".  The badge said
    the credentials were saved, and nothing else: not when the record
    was last read, not how much came back, and not why it failed when
    it failed.  A student with a working SIMS account and an empty
    record could not tell those two apart.  So the record is read when
    the connector is connected, and what came back is kept beside it --
    when it was read, how many records, and what went wrong.  And the
    card says it, with a button that reads the record now: "241000001 ·
    last read 6 Dec, 00:23 · 93 records · last error: attendance: SIMS
    did not answer in time" is an answer, and a green badge is not.
195. **The sign-in is the form's own sign-in, and the reason for a
    failure is said.** CakePHP carries a token in the hidden fields of
    its forms and checks it when the form is posted; a post without
    them is not the post the form makes, and the sign-in then fails
    quietly -- the page comes back, it is neither the login form nor
    the student area, and there is nothing to say why.  So the form is
    read first and its own fields are sent back with it.  And a failed
    read says what failed: the reason travels **with the reading** and
    not in the notes, because the notes are shared and a reason that
    sits in them belongs to whoever collects them next.  "SIMS signed
    in, but no record could be read from it", said about a sign-in that
    never happened, is a false thing to tell a student.
196. **The state of the re-index is said.** "Saved" is not the end of
    it: the index is rebuilt in the background, it takes about half a
    minute, and a rebuild that fails looks exactly like one that
    worked -- the error goes into the state and nothing else happens, so
    a student whose file did not reach the index was told it had.  So
    the state is asked for and it is said: "indexing", then "ready" --
    or the error, which is the one thing that must not be swallowed.
    And an answer that was made while the index was being rebuilt says
    so, because a question asked in those seconds is answered from a
    corpus that does not have the new document in it yet, and the
    student would be told the document was not there -- which is true
    of the index and false of their file.
197. **A document the student taught was never outranked.** It was said
    that the official pages can outrank an uploaded PDF, and the
    measurement said otherwise: the document was the **first** result,
    every time, for every wording.  What refused the question was the
    gate's coverage rule, which measures the question in **words** -- and
    a paraphrase shares no words with the document: "how fast" is not
    "41 cubic metres per hour", and "what should I write about it" is an
    instruction no document can hold.  Loosening that rule for the
    student's own material loosens it for the whole corpus, so it is a
    decision about the gate, and it is not made quietly.
198. **A deleted chat stays deleted.** The delete used to take the
    entry off the sidebar first, fire two requests and swallow any
    failure -- so a refused delete brought the chat back on the next
    refresh, and nothing was said about it.  Now the server is asked
    **first**, and the entry goes when the server says so; and there is
    **one** endpoint, `DELETE /chat/history`, because it is the one
    that forgets the conversation in the service's memory *and* in the
    student's account, and it works for a signed-out student too,
    whose chat lives in the browser.  A refusal is said: "The chat
    could not be deleted: ...".  A chat made while signed out lives in
    the browser's own list, so that list is cleaned as well -- otherwise
    signing out brought the ghost chat back, and the service had never
    heard of it.  And an answer that was **already on its way** does
    not put the chat back: the service asks, before it writes a chat
    back, whether that chat is still the one under the key; and the
    browser stops the request that belonged to the deleted chat, and
    only that one -- a chat that is merely open must not have its
    answer cut off.  A stopped answer is not reported as "the service
    is not running", because the service is running fine: the student
    asked for the answer to stop.  And the browser's **own** list of
    chats is not put back either: the turn remembers the chat it
    belongs to, and a chat that has been deleted is not added to the
    sidebar when the answer that was on its way finally arrives.
199. **A failure of the backend is said, not filed under "check the
    sources".**  The answer carries the reason it could not be made --
    `error` and `failed` -- and the interface read **neither** of them,
    so a backend that was down, an allowance that had run out and a
    model Google had retired all came to the student as an empty bubble
    labelled "answered".  And every warning was shown under the heading
    "Check the sources", so a spent allowance read like a fault in the
    corpus -- and the student was sent to look at documents that were
    never the problem.  So the backend keeps its own notes apart from
    the warnings about the sources (`backend_notes`), the interface
    says them under their own heading, and what can be **done** about
    the failure is said above the reason: a key that is wrong or an
    allowance that is spent is fixed in the panel in the top bar, a
    network that is down is waited for, and a model that has been
    retired is changed in Settings.  A reason that is already said is
    not said again -- the same sentence twice, under the same heading,
    reads as a fault in the reply -- and an answer that was not made is
    never labelled one.
200. **The instructions must say what the code does, and the versions
    must be pinned.**  The code is Gemini-only -- there is no local
    model runtime, nothing to pull, and the answers are written by
    Google -- but `requirements.txt` said that everything runs locally,
    that there is no API key and no cloud service in the default path,
    and that the whole system runs offline; the notes called the
    assistant "a local, offline assistant"; and the command that starts
    it called itself that too.  A student who read those would have
    installed it expecting to work with the network off, and the page
    would have been told that a local model was writing the answers.
    So the files say what is true: the corpus, the index, the
    embeddings and the account are on this machine and stay there, and
    the **answers** are written by Google Gemini -- with the offline
    extractive answerer quoting the passages it finds when there is no
    key.  The drift is pinned by a test, because a file that says a
    thing once can say it again by accident.  And
    `requirements.lock` pins every version that is known to work:
    fastembed and playwright move fast enough that a new release can
    break an install that was fine yesterday, so a fresh install gets
    the same thing that works here rather than the newest thing.  The
    service listens on `127.0.0.1` and on nothing else unless it is
    told otherwise, and that is pinned too: `/knowledge/upload`,
    `/corrections` and `PUT /settings/llm` ask for no sign-in, which
    is fine on this machine and is not fine on a LAN.
201. **The address of SIMS is a setting, not a word in the code.**  It
    was written down in the connector and in the two places that open
    a session, so a deployment that keeps its student record somewhere
    else could not say so -- and the end-to-end test of the sign-in and
    the attendance had no way to exist.  So the address is a setting
    (`CAMPUS_PU_SIMS_BASE_URL`), the default is the university's own,
    and the test points the service at a SIMS of its own making: a real
    HTTP server on a real port that only accepts the sign-in the form
    makes, with a token that has no quote in it, because the reader of
    a hidden field stops at one.  That test walks the whole road -- the
    sign-in, the read, the facts, the question, the answer -- and
    checks that the answer carries the attendance, that the source is
    the student's own record and not the university's documents, and
    that a question which is not about the student is not answered out
    of the record.  The number of records is asserted as the reader
    really makes them, because a test written to fit the answer is not
    a test.
202. **The diagnostics folder holds tools, not the history of the
     work.**  There were over six hundred files in it once, and most
     of them were scripts that did **one** job: patch this file,
     update that report, print this measurement once.  They were the
     history of the work, and the history is in the git log -- every
     one of them is in it, and `git log --diff-filter=A --name-only --
     diagnostics/` finds them all.  So the one-offs were **moved** out
     of the tree, not deleted, and what stays is what can be run again
     and means something on its own: a script whose name says what it
     looks at, a script that points at a **running** service and looks
     at it, and anything another file refers to.  The rule is one
     script -- `diagnostics/archive_the_one_off_scripts.py` -- so that
     there is one source of truth, and the test runs it and says so,
     because a folder fills up again one round at a time and nobody
     notices while it happens.  `diagnostics/README.md` says what the
     folder holds and where the moved files are.
     The fifty-one scripts that spliced the page are in that history
     too.  They were each one splice, and they are replaced by one
     standing tool -- `diagnostics/splice.py` -- which keeps the CRLF
     endings and the byte order mark, is idempotent, and stops loudly
     when its anchor has moved.  A new one-off splice script is not
     written; the standing tool is used.
203. **A service that is exposed is behind a password.**  On this
     machine the service listens on the loopback address and nothing
     outside it can be reached, so ``/knowledge/upload``,
     ``/corrections`` and ``PUT /settings/llm`` ask for no sign-in and
     that is fine -- the only person who can reach them is the student
     at the keyboard.  On a LAN or on a server it is not fine: anybody
     who can reach the service can teach it something, correct it, or
     point it at another model, and the answers are the university's and
     the student's own.  So the password is a **setting**
     (``CAMPUS_PU_ACCESS_PASSWORD``) rather than a word in the code,
     and when it is set every answer, every upload and every change to
     the settings is behind it.
     The password is given in the ``X-Campus-PU-Password`` header --
     that is for scripts -- or in the ``campus_pu_access`` cookie --
     that is for the browser, which asks for it once and is given a
     cookie that says it has been let in.  **The cookie is not the
     password**: it is derived from it, because a cookie that carried
     the password would be a password written on a piece of paper that
     everybody can pick up.  The comparison is in constant time, so a
     wrong password does not take longer when more of it is right.
     Three things are deliberately **not** behind the password: the
     page and the files it loads, because without them there is
     nothing to ask the password with; the health check, because a
     monitoring check has to be able to ask whether the service is
     alive; and the WhatsApp webhook, because Meta posts to it from
     the internet and cannot be given a password -- it has its own
     verification token.
     And the command will not expose the service without one: a
     non-loopback ``--host`` with no password is refused, with the
     reason and what to do about it, rather than being allowed to
     happen by accident.
204. **The student's uploads stay out of the repository, and so does
     anything copied out of them.**  The repository is public.  The
     uploads are the student's own files -- a marks sheet that carries
     the names and the marks of real students, an exam routine, a viva
     notice, a CV that belongs to somebody else -- and the student puts
     them into the corpus through the app.  They are not kept in the
     tree, and neither is a row copied out of them: a fixture that
     quotes a real row is the same leak, one row at a time.
     So a test that needs a row of a marks sheet **invents** one, and so
     does a document that needs a row of a routine.  The shape is kept --
     a row is still a row, and the code still parses it -- and the
     values are nobody's.  The names of the university's staff are the
     one thing that stays as they are: they are on the university's own
     pages, which are in the corpus, and they are public there.  In a
     row of a routine they are replaced as well, because a row that
     names them is the upload's content.
     The **built index** is the worst of it: it holds the text of every
     document, the uploads included, so it is a build output and not a
     source, and it is not tracked.
     The student's own address is read from the machine as well
     (``data/student_account.txt``, which git ignores), because a public
     repository should not carry a student's university address either.
     And the guard that holds all this up keeps the strings **as
     digests**: a guard that named them would put them straight back
     into the repository, which is the one thing it is there to stop.
205. **When the record and a document disagree about the student's own
     exam, the record wins.**  The record is read now and a document is
     a copy made earlier, and an exam can be moved: the routine the
     student uploaded said CSE403 was on the 11th, their own record
     said the 18th, and the answer gave the 11th because the passage
     held both and said nothing about which was which.
     So the join that decides which row is the student's own says
     **which** row is current, and the row the passage calls the
     student's own is the record's row.  The document's row is still
     said -- as the older copy's -- because the student uploaded it and
     it is not hidden from them; and the passage says which one to
     believe.
     Two rows that do not name a day are never called different, and
     two spellings of one day ("4 January 27" and "4 Jan 27") are one
     day: the comparison is on the day and the month, not on the words.
206. **A subprocess that reads bytes must decode them itself.**  On
     Windows the locale is cp1252, and ``subprocess.run(...,
     capture_output=True, text=True)`` without an ``encoding=`` decodes
     the child's output with it.  A byte that cp1252 cannot read kills
     the reader thread, the child then writes into a pipe that nobody
     drains, and it blocks -- and a child that blocks is a reindex that
     never finishes and a service that wedges.
     So every call that reads a child's output passes
     ``encoding="utf-8", errors="replace"``.  A character that is not
     UTF-8 is replaced rather than fatal: the bytes are replaced, not
     the work.
207. **A correction is the student saying the answer was wrong, and it
     may carry no word of complaint.**  "That's wrong" is a correction
     and says so.  "i am section 19 403" is also a correction -- it
     gives a course and a section, and the answer gave that course a
     different section -- and it carries no word of complaint at all.
     It was refused with "I could not find that in the Presidency
     University documents I have", which is the one answer that helps
     nobody.
     So the shape is read on its own: a course and a section, and the
     answer gave that course a different section.  And when the last
     question is asked again, the student's own words go with it: the
     model has no way of knowing that the answer it is about to write
     is a **second** one, and without the words it writes the first
     one again -- the answer that was objected to.
208. **A rebuild reads a document once.**  The exam routines are PDFs,
     a PDF is read by OCR, and reading the fifteen of them takes half
     a minute -- every time, even when nothing has changed since the
     last build.  And a rebuild is started by every message that
     arrives in a group chat, so the index was almost always being
     rebuilt and a question that waited for the rebuild waited a
     minute.
     So the text of a document is kept between builds, against the
     file it came from: its size and the moment it was last written.
     A document that has not changed is read from the cache, and one
     that has changed is read again -- and the cache is thrown away
     with the rest of the machine's caches, so a cache that has gone
     stale is never the reason an answer is wrong.
     And the wait for the rebuild is **short**: a question is answered
     from the index that is already there -- the one the student was
     looking at a moment ago -- and the student is told when the index
     is behind.
209. **The next exam is named in the passage, not worked out by the
     model.**  The model is told the day it is, and a model is good at
     reading a date -- but when the question is "next exam" it takes
     the **first** row it is given, and the first row of a schedule is
     the first row of the document, which is often an exam that has
     already been.
     So the join names the next one, in code, where it is known: the
     rows of the student's own record that are still to come, ordered
     by the day and then by the hour, with the ones on the same day
     named after it.  And a row that has already been says so, so it
     is never read as the next one.
210. **One student on a machine, and several Google accounts.**  The
     panel used to keep a list of the students on this machine and a
     form to add another one, and the machine kept a SIMS record, a
     Google account and a phone for each of them.  That is gone: a
     laptop belongs to one student, and the list of students is the
     list that has been taken away.
     What a student has more than one of is their **Google account**:
     the course Gmail of their own and the Gmail of a group they sit
     in are both classrooms worth answering from, and the answer is
     read from all of them.  The connections are kept as **slots** --
     `google`, `google:2`, `google:3` -- so the connection that was
     there first is not moved, no table is added and no migration is
     needed, and the account that is already on this machine keeps
     working.  A slot that is not connected is not made: an empty row
     would be a connection the panel would offer to remove.
211. **A session belongs to the account that made it.**  The cookies of
     one Google account are not the cookies of another, so every Google
     helper carries the name of the slot it is reading, and a token or
     a cookie goes back where it came from and not into somebody
     else's connection.
     The classroom record is stored **once, after the merge**: each
     account is read on its own, the courses are put together, and the
     "a reading that holds less than the one kept" check is against
     the whole reading and not against one account's share of it.
     Taking one account away throws the classroom record away too,
     because it holds the courses of the account that was just removed.
212. **The login panel is the login and nothing else.**  A student who
     has come to sign in does not need the list of chats on the left or
     the list of what the assistant can answer underneath.  Signed out,
     the sidebar is gone and the welcome screen is empty, and the page
     is the sign-in card.
213. **PUPA comes first.**  The sign-in box is not the first thing on
     the screen: she is.  She walks in, says hello, and only then do
     the boxes the student has to fill in come down, one after the
     other.  A sign-in box that is there before anything has said
     hello is a form, and a form is not a welcome.  It happens once: a
     student who signs out and comes back finds the boxes where they
     were, because she has already said hello.
214. **An identifier is never a name.**  A WhatsApp group is named by
     the name the student knows it by, and a message is sent by a
     person.  A group's identifier -- "120363427483115102" -- is a number
     the phone keeps, not a thing the student can look up, and it must
     never be written where a name goes: neither as the name of the
     group nor as the name of whoever sent the message.  Where the
     phone does not know the name of a group there is **no name**, and
     no name is better than a number.
     A group's identifier is recognised **with or without** its "@g.us"
     suffix, because the protocol sometimes leaves the suffix off, and a
     group that has lost its suffix is still a group.  The name of a
     group is looked up in the list of groups the phone has, and the
     person who sent a message inside a group is read from the
     participant the protocol keeps for them.
215. **The chips follow the chat, and nothing in the row is cut.**  The
     questions under the box are the questions the student would ask
     next, so they are written from the conversation as well as from the
     student's own record -- and they are asked for again after every
     answer, because the answer has changed what comes next.
     The row of chips is **one line that slides sideways**, and it says
     that it slides: the edge of the row fades when there is more of the
     row that way, and the wheel slides it.  A row that scrolls sideways
     cuts the chip at the edge in half, and a scrollbar that is hidden
     does not even say that there is more of the row to the right -- and
     a row that **wraps** is a wall of chips above the box, which the
     student said looked ugly.  So it is one line, it slides, and the
     fade says that there is more.
216. **The phone is what connects WhatsApp.**  There is one door to
     WhatsApp, and it is the door the student's own phone opens.  A
     second door -- a Meta business account, a phone number id and a
     permanent access token -- asks the student for a secret they do not
     have, and the token it asks for never expires.  So that card is
     gone, and the card that links the phone stays.
217. **An exam is not an assignment.**  The classroom holds the work and
     the register holds the exams, so a command that says what is due
     looks in **both**: a student with three assignments due tomorrow and
     two exams on Friday is to be told about both of them, in one
     answer, and never "nothing is due".  The university writes its dates
     in two digits -- "18 Dec, 26" -- and its own page writes the days
     around today by name -- "Tomorrow, 6:00 AM" -- and a date that is
     not read is a piece of work the student is never told about.
218. **The glass is held.**  The searching glass is drawn **after** the
     arm, so that the arm cannot paint over the handle and leave a ring
     floating beside her head.  The handle goes down into the paw, and
     the glass sweeps about the paw that holds it: a glass that swings
     about its own middle flies out of the paw.
219. **A command may be asked about something.**  "Give me everything
     about CSE401" is a command, and the subject of the request is in
     the line the student typed -- so the line is handed to the command,
     and the command pulls the subject out of it.  The page and the
     service agree on the rule: a line that names a subject is that
     command, and a line that names nothing in particular -- "everything
     about my assignments" -- is a question for the assistant.
220. **A course code is three letters and three digits.**  That is how the
     university writes one: CSE, MAT, PHY, EEE, ENG, ACC.  The letters
     were two to five once, and "everything about 401" was read as the
     course ABOUT401; an ordinary word with a number after it is not a
     course, and the course is confirmed against the student's own
     record before anything is gathered.
221. **A file that arrives is read, and what it says is answerable.**  A
     university tells a student a great deal through files -- the exam
     notice is a PDF, the marks sheet is a spreadsheet, the circular is a
     Word document -- and a file that is only kept is a file that cannot
     help.  So it is read with the corpus's own readers, saved as the
     student's own material with the file's own name as its title, and
     indexed: the answer is built from the file's own words and cites it
     by name.  The old ``.doc`` and ``.xls`` are refused **by name**
     rather than mis-read, and a file that cannot be read says why and
     stays on the phone.
222. **A course that is not the student's is answered plainly.**
     "Everything about CSE999" gets "I do not have CSE999 in this
     account" and the list of the courses they do have -- not a
     confident gathering of nothing, and not a code that was never a
     course in the first place.
223. **A record read a moment ago is not signed in for again.**  A personal
     question took twenty to thirty seconds because the record was signed
     in for twice -- once by the pull before the answer and once by the
     collection that follows it -- and the question after that signed in
     a third time.  So a reading that is **fresh**, read within the
     source's own interval, is used as it stands, and a reading older
     than that is read live again, as it always was.  One clock, in one
     place: `SOURCE_INTERVALS`.  A stale answer still says it is older.
224. **A question about a day is answered from that day's block, however
     the day is named.**  A document laid out by date -- a study plan, a
     routine, a diary -- answers "what do I need to study tomorrow?", "on
     Monday", "a day after tomorrow", "Day 2" and "13 Dec" all from the
     block for that day, because the document says "13 Dec" and never the
     words "tomorrow", "Monday" or "Day 2" in the form the question
     uses.  So every way of naming a day is resolved to the date it
     means -- a relative word, a weekday, an explicit date, a numbered
     day counted by the document's own blocks, and a misspelling of
     any of them ("tommory" is "tomorrow", and a name merely similar to
     a date word is not) -- that date is searched for and judged by,
     and only that day's block may be quoted: another day's block is
     never an answer to this day's question, a date mentioned inside
     another day's block is not that day, and a day the document does
     not cover is refused rather than filled in from its neighbours.
     A taught document's passage is marked as the student's own in the
     prompt, so the fallback quotes that day's block whole instead of
     the single sentence that shares the most words with the question.
225. **An unrelated SMS is not an answer.**  The messages passage carries
     the newest message of every group, so a fallback that quotes it
     answers any question with a wall of text -- the canteen's biryani
     price standing in for an answer about the lab report.  So the
     messages passage is quoted as an answer only when it holds at
     least **two** of the question's content words (two words is a
     subject, one is a coincidence), or when the question is about the
     contents of the student's own service -- "what did they say in the
     group?" is answered by the messages whether or not they repeat the
     question's words.  The passage's own scaffolding -- the header and
     the "Message from ..." prefix -- does not count toward the two:
     only what the students actually wrote is matched.  And a passage
     that honestly says the record holds nothing yet passes the gate,
     because "no message has arrived yet" **is** the answer to a
     question about the messages.
226. **The question leaves the machine only when the assistant can
     answer it.**  A machine with no Gemini key and no configured
     provider has no way to answer a question from the web, so the web
     search is off unless a key is configured (`websearch.enabled()`
     reads the keys): the question is answered from the corpus alone and
     nothing leaves the machine.  And a question about **other**
     universities is not given this university's name: "Presidency
     University" is added to a query only when the question is about
     this university, so a search about other universities is not
     narrowed to the one the student was not asking about.
227. **The test suite never touches the student's real data.**  The
     accounts live in one shared place on the machine, and a test that
     builds `Settings()` without an override gets that place by default
     -- so the suite writes a test account into the real one unless the
     place is moved first.  `run_tests.py` and `conftest.py` (loaded by
     pytest before it collects a test) both set `CAMPUS_PU_ACCOUNTS_DIR`
     to a temporary directory and `CAMPUS_PU_WEB_SEARCH=0`, so the
     isolation holds no matter how the suite is run.  And a test that
     depends on a tool the machine may not have -- node, a browser --
     **skips** when the tool is absent rather than failing: a test that
     passes only on the author's machine is not a test.
228. **A personal answer comes from the student's own rows, nowhere
     else.**  A scanned marksheet in the corpus is somebody's marks,
     not the student's.  Every path that quotes a row for a personal
     question -- the row that carries the question's words, the row a
     course code pins, the document the question names -- first has to
     say whose row it is: the register's join, or the student id
     printed beside the row.  Signed out, there is no join and no id,
     so nothing in the corpus can be the student's row and the answer
     is to sign in.
229. **A refusal shows no sources.**  The list under an answer means
     "this is the evidence for what you were told".  A refusal is not
     evidence for anything, and a refusal that arrived with a
     classmate's marksheet in the list read as though the marksheet
     were the answer.  The documents that were looked at and set aside
     stay in the retrieval list, for anyone who wants to see them.
     This holds for the model's own decline as much as for the gate.
230. **A table is never cut inside a row.**  An answer that stopped
     inside a table -- the token cap, or the repetition cut, landing
     mid-row -- used to be shown as it stood, and a row with its last
     cells missing reads as a full answer with the columns dropped:
     the student reads a figure out of the wrong column and never
     knows.  The half-written row is removed, the removal is reported
     in the warnings, and the row is never finished by guessing: a
     guessed cell is a wrong number that looks right.
231. **A connector's state is the best of every account of it.**  A
     student connects more than one Google account -- their own course
     Gmail and the Gmail of a group they sit in -- and each one is
     stored under its own slot.  The note that decides "connected or
     not" used to read only the first slot, so a second account with a
     working session read as "not connected".  The state is now the
     strongest of every slot: token beats session beats linked beats
     none.
232. **A half-written file is not an empty one.**  The index is a
     JSON-lines file, and a reader that stopped halfway through a
     write leaves a file that opens but does not decode.  The reading
     of it used to raise out of /health and take the whole service
     down; it now falls back to "no index" instead of a 500.
233. **A file is remembered by its name, not by its stem.**  Two files
     of the same group used to collide when their stems were equal:
     ``BSS.Bkash`` and ``BSS.Steadfast`` both asked for
     ``whatsapp-media-BSS.md``, so every pass found the other one
     missing, read it again, overwrote the document and rebuilt the
     whole index -- forever.  The document name now carries the
     file's whole name, and "remembered" checks the name as well as
     the size.
234. **A question that names another university is not answered by
     this university's own documents.**  "how does the grading system
     work at MIT" was answered with the student's CSE401 document --
     the question's few content words matched its rows by chance.
     A question that names another institution gets an honest "this
     is about Presidency University" answer, not somebody else's
     grading system dressed as their own.
## Things that are known to be awkward

* **The local model is gone.** Gemini is the only real backend, and there is
  no Ollama runtime, no local model weights and no local embedding server.
  The offline extractive answerer is still the fallback when no API key is
  configured, and it is the reason the assistant can be handed to a student
  with nothing set up. `llm/http_providers.py` is the Gemini client.
* **The corpus is web pages.** The admissions page was saved ten times under
  different addresses, which is now handled -- the content is indexed once
  and the other addresses are kept on the citation. What is still missing
  is the *other* documents: the academic calendar, the examination
  regulations and the course outlines are not in the corpus at all, and
  until they are, page-level citation stays theoretical. The university
  publishes no grading policy, no library opening hours and no CSE
  curriculum -- the curriculum PDF is marked "Coming soon" -- so those
  questions are refused, and the refusal is the correct answer.
* **The corpus has no page numbers.** Every document in it is a web page,
  so a citation names a section, not a page. This is the single thing
  that most limits the honesty of the citations today.
* **Keyword recall is a proxy, not a judgement.** It cannot see a correct
  paraphrase. The proposal's two-rater protocol is the real measurement.
* **The refusal threshold is hand-calibrated** against this corpus. A
  different corpus needs a different value, and the value must be
  reported alongside any evaluation.
