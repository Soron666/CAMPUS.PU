# CAMPUS.PU

**A local, offline, university-specialised AI assistant for the Department of CSE, Presidency University.**

CAMPUS.PU runs a language model entirely on the student's own laptop. The
model is not asked to memorise the university; it is given a curated corpus
of official documents at answer time, and every claim it makes is tied back
to the document and location it came from. When the corpus does not contain
the answer, the assistant says so and points at the office that would know,
rather than producing a confident guess.

This repository is the implementation for the Capstone Project 1 proposal.

---

## Install

CAMPUS.PU runs on the student's own machine. There is no server to call, no
API key to buy and no account to make.

### 1. Get the code

```bash
git clone https://github.com/Soron666/CAMPUS.PU.git
cd CAMPUS.PU
```

Or download the repository as a ZIP and unpack it. **The path does not
matter** — the index stores its document paths relative to the project, so it
works from the Desktop, from a folder with a space in its name, and from a
folder whose name is not in English. The document ids are the same on every
machine, so a citation points at the same document everywhere.

### 2. Install the model runtime, and the model

[Ollama](https://ollama.com) runs the language model locally. Install it for
your platform, then pull the model — 806 MB, once:

```bash
ollama pull gemma3:1b
```

`gemma3:1b` is the *floor* of the laptop tier: it runs on an 8 GB machine
with no GPU. The proposal targets a 3B model for that tier, so a run with the
1B model is a lower bound on what the tier delivers, not the tier itself.

### 3. Run the launcher

| | |
|---|---|
| **Windows** | double-click **`run_campus_pu.bat`** |
| **macOS / Linux** | `chmod +x run_campus_pu.sh` then **`./run_campus_pu.sh`** |

The launcher finds a Python on the machine, creates a `.venv` beside itself,
installs whatever is missing, starts Ollama if it is down, checks that the
model is pulled (without re-downloading 800 MB that are already there),
builds the index if it is missing, and opens the chat in your browser.

```bash
run_campus_pu.bat chat          # the chat, in the terminal
run_campus_pu.bat ask "How many credits does the CSE programme have?"
run_campus_pu.bat doctor        # check the installation end to end
run_campus_pu.bat setup         # install or fix whatever is missing
```

### 4. Check that it works

```bash
run_campus_pu.bat doctor        # Windows
./run_campus_pu.sh doctor        # macOS / Linux
```

`doctor` asks the assistant two real questions and prints the answers, so it
cannot pass with a backend that answers with nothing.

### Installing it by hand

If you would rather not use the launcher, or you want to control the
environment yourself:

```bash
python -m venv .venv
.venv\Scripts\activate           # Windows
source .venv/bin/activate        # macOS / Linux
pip install -r requirements.txt
python -m campus_pu ingest       # build the index from corpus/
python -m campus_pu web          # the chat, in your browser
```

### What the machine needs

| | |
|---|---|
| OS | Windows 10/11, macOS, or Linux |
| Python | 3.9 or newer (3.11+ recommended) |
| Memory | 4 GB is the floor; 8 GB is comfortable |
| Disk | about 2 GB — 800 MB for the model, 67 MB for the embedding model, the rest for the project |
| Network | needed **once**, on the first run: to install the packages and to pull the model. After that it is offline. |

### Where the data lives

Nothing is uploaded and nothing is sent anywhere. The accounts, the signed-in
sessions and the encrypted SIMS passwords are written to `data/` on the
machine, which is created on first use and is **not** in this repository.
The model answers only from the corpus in `corpus/` and the documents the
user teaches it, and every answer carries the source it came from.

---

## Why it is built this way

Two ways to give a language model university knowledge:

| | Reading A — memorise it | Reading B — retrieve it |
|---|---|---|
| How | fine-tune on university documents | index the documents, retrieve at answer time |
| Citable | no | yes, to the document and page |
| Updates | retrain | re-index |
| Evaluable | hard | measurable with a question set |
| Local cost | fine-tuning needs a GPU | indexing needs one CPU pass |

CAMPUS.PU is Reading B. The proposal argues the case in full; the short
version is that a cited answer is worth more to a student than a fluent
one, and that a system you can measure is worth more than a system you can
only admire.

## Architecture

```
   question
      │
      ▼
 ┌─────────────────┐   BM25 over an inverted index      campus_pu/retrieval/bm25.py
 │   RETRIEVAL     │   + dense vectors (fastembed)       campus_pu/retrieval/dense.py
 │                 │   fused with RRF                    campus_pu/retrieval/hybrid.py
 └────────┬────────┘
          │  top-k passages + confidence
          ▼
 ┌─────────────────┐   three independent conditions     campus_pu/grounding/answerer.py
 │   REFUSAL GATE  │   must all hold to proceed
 └────────┬────────┘
          │  evidence sufficient
          ▼
 ┌─────────────────┐   narrow prompt, sources only       campus_pu/llm/prompts.py
 │   GENERATION    │   Ollama / OpenCode / extractive    campus_pu/llm/provider.py
 └────────┬────────┘
          │  answer text
          ▼
 ┌─────────────────┐   every [Sn] resolved to a passage   campus_pu/grounding/citations.py
 │   VERIFICATION  │   support measured by containment
 └────────┬────────┘
          │
          ▼
   answer + citations, or a refusal
```

The gate matters most. When the retrieved evidence is thin, the model is
**never called**. A model handed thin evidence will still write a confident
paragraph; the only reliable way to prevent that is not to ask it.

## Requirements

* Python 3.11+ (developed on 3.14)
* `numpy` — the only hard dependency
* `fastembed` — dense embeddings, ONNX, runs offline after one download
* `fastapi` + `uvicorn` — the local HTTP service
* `pdfplumber` or `pypdfium2` — reading PDF documents
* **Ollama** — the local model runtime

```bash
pip install numpy fastembed fastapi uvicorn pdfplumber pypdfium2
```

The model itself is pulled once, and it is the only large download:

```bash
ollama pull gemma3:1b     # 806 MB, runs on an 8 GB laptop with no GPU
```

`gemma3:1b` is the *floor* of the laptop tier. The proposal targets a 3B
model for that tier, so a run with the 1B model is a lower bound on what
the tier delivers, not the tier itself.

The OpenCode CLI is **not** used as a completion backend. It is an agent:
it prepends its own system prompt and answers "what would you like me to
do?" instead of the question. See `docs/BUILD_REPORT.md` §5.1.

Everything degrades gracefully. If `fastembed` is missing, the retrieval
layer falls back to a deterministic hashing embedder. If no model runtime is
available at all, the system falls back to an extractive answerer that can
only quote the corpus — it cannot hallucinate, because copying is the only
thing it knows how to do.

### How fast is an answer?

The honest answer is: **as fast as a one-billion-parameter model on a CPU
can be**, and the work that was done was to stop asking it for more than it
needs.

On the reference machine (an i5-1135G7, four cores, no GPU) `gemma3:1b`
writes about **fifteen tokens a second**, and a grounded answer averages
**87 tokens** — so about six seconds of writing is the floor, and no amount
of code changes that. Three things around it were removable:

- **The model was being reloaded.** Ollama unloads a model a few minutes
  after the last question, so the next question paid for loading it again.
  Every request now carries `keep_alive`, and a question's wall clock fell
  from about 14.5 s to about 8.5 s.
- **The answers were running to the token cap.** One question in ten wrote
  all 900 tokens — 47 seconds of padding. The cap is 400 now, which is
  above the measured average of 87.
- **A loop was being written in full and then thrown away.** The generation
  now stops the moment the answer starts repeating itself, using the same
  rule the post-hoc cut uses, so the answer is the same answer — it just
  arrives sooner.

The prompt is the other half of the wait, and it is where the remaining
time is: the model reads about 1 200–1 600 tokens before it writes
anything. `docs/BUILD_REPORT.md` §5.45 has the measurements, including the
one that is not a fix but explains a number — a *repeated* prompt costs
80 ms to read against 13 s the first time, because Ollama keeps the last
prompt's key/value state.

**One more speed lever was tried and thrown away, and the reason is
worth knowing.** Showing the model four passages instead of five takes
about 240 fewer tokens to read: the median question went from 16.3 s to
11.6 s and the whole benchmark from 46 minutes to 35. Over the
benchmark it looked harmless — the refusals, the retrieval hit rate and
the citation accuracy all held. But asked *"What is the tuition fee for
the BSc in CSE programme?"*, the model with four passages quoted the
**total** in 7 runs out of 8 and the labelled per-credit figure in
**none**; with five passages it quoted the labelled per-credit figure
in **8 out of 8**. The fifth passage is the row of the fee table that
says which column is which, and a student told the total when they
asked the fee walks away with the wrong number.

So the shipped configuration keeps five passages, and the speed comes
from the three changes that cost the student no evidence: the model is
not reloaded between questions, an answer is not allowed to run to the
token cap, and a loop is stopped while it is being written rather than
afterwards. The median question is **17.1 s**, and the
question that used to take 87 seconds now takes 56.

## Running it on any PC

CAMPUS.PU runs on a laptop it has never seen. There is no server to
call, no key to buy and no account to make.

**What the machine needs**

| | |
|---|---|
| OS | Windows 10/11, macOS, or Linux |
| Python | 3.9 or newer (3.11+ recommended) |
| Memory | 4 GB is the floor; 8 GB is comfortable |
| Disk | about 2 GB — 800 MB for the model, 67 MB for the embedding model, the rest for the project |
| Network | needed **once**, on the first run: to install the packages and to pull the model. After that it is offline. |

**To install it**

1. Unzip `CAMPUS.PU.zip` anywhere — a folder on the Desktop is fine. The
   path does not have to be short and it does not have to be in English.
2. **Windows:** double-click `run_campus_pu.bat`. **macOS or Linux:** open a
   terminal in the folder and run `./run_campus_pu.sh` (the first time,
   `chmod +x run_campus_pu.sh`).
3. That is all. The launcher finds a Python, makes a `.venv` beside itself,
   installs what is missing, starts Ollama, pulls the model, builds the
   index, and opens the chat.

**To move it to another computer**

Copy the folder. The index travels with it and names its documents
relative to the project — `corpus/web/about.html`, not
`C:\Users\Someone\...` — so the document ids on the other machine are
the same ones, and a citation points at the same document on both. The
one thing that does not travel is `data/`: that is where the student
accounts and their encrypted SIMS passwords live, and it is created
fresh on each machine.

`diagnostics/verify_portable.py` is the test of all this: it unpacks the
bundle into a folder called *"Student Laptop"* on an unrelated path, and
checks that the index names no absolute path, that rebuilding the corpus
**there** produces exactly the same document ids, that neither launcher
mentions a particular computer, and that the service starts on that path
and answers a real question.

## Quick start

### One command (the usual way in)

On Windows, double-click **`run_campus_pu.bat`**. On macOS or Linux, run
**`./run_campus_pu.sh`**. It finds a Python that has the dependencies,
creates a local `.venv` and installs them if needed, starts Ollama if it
is down, checks the model is pulled, builds the index if it is missing,
and then opens the chat in your browser. Nothing is asked of you and
nothing goes to the cloud.

```
run_campus_pu.bat                    the chat, in your browser
run_campus_pu.bat chat               the same, in the terminal
run_campus_pu.bat ask "How many credits does the CSE programme have?"
run_campus_pu.bat doctor             check the installation end to end
run_campus_pu.bat setup              install and fix whatever is missing
run_campus_pu.bat serve              local HTTP API on 127.0.0.1:8077
run_campus_pu.bat test               run the test suite
run_campus_pu.bat eval               run the 160-question benchmark
```

`doctor` does not merely report that the process is alive: it asks the
model two real questions and shows the answers, because a health check
that never generates anything cannot tell a working install from a broken
backend.

### The chat interface

The browser surface is a single page with no build step and no CDN,
because the assistant has to work with the network off.

* **The answer is typed out**, token by token, from the local model.
* **The sources arrive before the answer.** The passages the assistant is
  reading are on screen while it writes, so you can see what it is
  working from.
* **Every citation is a button.** Click `[S3]` and the passage behind it
  opens beside the conversation, with its section, its locator and the
  URL it came from. A citation that does not support the sentence is
  marked, and the passage still opens — you can see for yourself.
* **It holds the thread.** "What about the fees?" means the fees for
  whatever you were just discussing, and the conversation is carried into
  the answer.
* **It refuses when the corpus is silent**, and says which office would
  know.
* **It answers for you, once you sign in.** The `Sign in` button in the
  top bar asks for your account and, if you have one, your SIMS
  credentials; after that your own attendance, results and schedule
  come back with their own citations, marked `[P1]`. See
  [Your account, and your own record](#your-account-and-your-own-record).

The terminal chat (`run_campus_pu.bat chat`) keeps the same thread.

### From the command line

```bash
# 1. fetch the public university pages into the corpus
python scripts/seed_corpus.py --max-pages 75

# 2. build the index
python -m campus_pu ingest

# 3. ask something
python -m campus_pu ask "What is the credit distribution of the CSE programme?"
python -m campus_pu search "tuition fee" --explain

# 4. run the benchmark
python -m campus_pu eval --output reports/eval.json

# 5. start the local service
python -m campus_pu serve
```

## Command line

| Command | What it does |
|---|---|
| `campus-pu web` | Open the chat interface in the browser |
| `campus-pu chat` | The same, in the terminal, keeping the conversation |
| `campus-pu doctor` | Check the environment and prove the assistant really answers |
| `campus-pu ingest` | Build the index from `corpus/` |
| `campus-pu search <q>` | Show the retrieved passages and why they were retrieved |
| `campus-pu ask <q>` | Ask a question, with citations and the refusal reason |
| `campus-pu add <file>` | **Teach it a document** |
| `campus-pu correct "<q>" --answer "..."` | **Teach it an answer it got wrong** |
| `campus-pu question "<q>" --answer "..."` | **Teach it a hand-written question and answer** |
| `campus-pu teach` | **List everything you have taught it** |
| `campus-pu eval` | Run the benchmark and print the report |
| `campus-pu serve` | Start the FastAPI service on `127.0.0.1:8077` |
| `campus-pu status` | What is installed, what is indexed, which backends are live |

Every option has an environment-variable form, `CAMPUS_PU_<NAME>`:
`CAMPUS_PU_LLM_PROVIDER`, `CAMPUS_PU_EMBEDDING_BACKEND`,
`CAMPUS_PU_REFUSE_THRESHOLD`, `CAMPUS_PU_TOP_K_FINAL`, and so on.

## Teaching it

**CAMPUS.PU is not trained. You give it documents.**

That is the design, not a limitation. A document you add can be cited,
quoted, dated, corrected and removed again; a fact memorised into a
model's weights can do none of those things. Fine-tuning the weights
would also make the assistant unable to cite a passage it had been
trained on — and the citation is the whole point.

In the browser there are three doors, and they are all in the top bar:

- **"Teach it"** — hand it a file (drag it onto the box, or choose one) or
  paste the material straight into the page. A PDF, an Excel sheet, a Word
  document, a CSV, a Markdown file, a PNG, a JPG — it reads what is in the
  file, says where it came from, and the file becomes a document the
  assistant can read and cite.
  A **picture** is read by a small model that can see (`moondream`), and
  what is read out of it is what gets indexed — the picture is kept beside
  it for the record. A small model reads the *shape* of the writing, so it
  gets most of a notice right and not every character of a registration
  code; the document names the model that read it, so nothing is passed off
  as exact. For a string that has to be right, type it.
- **"That's wrong"** — under any answer, opens a form for the right answer
  and its source. The correction is saved with the question it answers.
- **"What I taught it"** — lists everything with its provenance and the date
  it was supplied.

```bash
# give it a document -- PDF, Excel, Word, Markdown, text, HTML or CSV
python -m campus_pu add "CSE322-outline.docx" --source "the department's file"

# tell it an answer it got wrong
python -m campus_pu correct "What is the CSE laboratory registration code?" \
    --answer "The code is CSE-LAB-441." --source "the notice on the lab door"

# write a question and its answer by hand
python -m campus_pu question "When does the library close on Friday?" --answer "At 8pm."

# see everything you have taught it
python -m campus_pu teach
```

The index is rebuilt in the background after every change. It used to take
four minutes — long enough that a student who taught the assistant something
and asked about it straight away was told the corpus did not know — so the
embeddings of the passages that have not changed are now kept and only the
new ones are computed. A rebuild after one correction takes about **seven
seconds**.

**Material you supply is never labelled official.** It carries the
authority `supplied` or `student correction`, and that travels into the
citation and into the interface, where a non-official citation is drawn
with a dashed border. A system that turns a student's guess into an
official fact has thrown away the one property that makes its citations
worth reading.

The self-learning loop — the assistant answers wrongly, you say so, the
correction becomes a citable document, and the next question reaches it —
is verified end to end against the real corpus by
`diagnostics/verify_teach_loop.py` (11/11 checks), and the whole browser
surface by `diagnostics/ui_check.py`, which drives a real browser through
the three doors. The full answer to "how do I train it", including when
fine-tuning *would* be the right answer and the recipe for that branch, is
in **[`docs/TEACHING_CAMPUS_PU.md`](docs/TEACHING_CAMPUS_PU.md)**.

## Your account, and your own record

The corpus is public: anybody can ask a question about the university
without an account, and nothing about that changes. What needs an
account is **your own record** — your attendance, your results, your
schedule, your coursework — because that belongs to you and to nobody
else.

**Sign in** is in the top bar. Signing up asks for your name, your
email, a password of your own choosing, and — if you have one — your
**SIMS username and password**. There is no separate step to "link"
SIMS: the account and the connection are made in the same breath, and
a student who does not know their SIMS username yet can sign up
without it and connect it later from the same panel.

Then the assistant answers for you as well as about you:

> **How much have I missed so far?** — *Your attendance is 87 percent, with 4 classes
> missed. [P1]*

`[P1]` is a citation like any other, but it points at **your** record
rather than at a university document, and it is drawn in a different
colour so you can tell at a glance which is which. The university
rules come back with their own citations, as `[S1]`, `[S2]`.

### The connectors

| Connector | What it gives | What it needs |
|---|---|---|
| **SIMS** | Your attendance, results, schedule, fees and exam record | Your SIMS username and password |
| **Google Classroom** | Your courses and their coursework | Your own Google Cloud client id and secret |
| **Google Calendar** | Your timetable, and a new Meet link on request | The same Google connection |
| **Zoom** | Your meetings, and the ability to create one | Your own access token |
| **WhatsApp** | Share an answer into a group, and read the groups you are in | Your Meta business account — **or nothing at all** |

The **WhatsApp share** needs no configuration and works today: the
answer is put into a `wa.me` link that opens WhatsApp with the message
ready to send. The Cloud API adapter is there for when you want it to
post by itself.

**Meet** and **Zoom** open from the account panel as one click, and a
meeting can be created and put on your calendar with its Meet link, or
created in Zoom, with your own credentials.

### How the scoping works

Three rules, and they are enforced in the code rather than left to the
interface:

1. **Your credentials are yours.** They are encrypted with a key held
   on this machine, before they touch the disk, and they are never sent
   back to the browser — not in full, not in part.
2. **No endpoint takes a student id.** Every read of a personal record
   goes through the signed-in session. There is no URL anywhere in this
   project that returns somebody else's attendance.
3. **A university question never touches your account.** "What is the
   attendance *policy*?" is a question about the university and is
   answered from the corpus; "What is *my* attendance?" is a question
   about you and is answered from your record. The distinction is
   decided before any connection is touched, and
   `diagnostics/verify_personal.py` checks it — including that a
   policy question reads **no** account at all, and that a second
   student never sees the first student's numbers.

The conversation is scoped the same way: a signed-in student's thread
belongs to their account, not to whatever the browser calls the
session.

## HTTP API

```
GET  /               the chat interface
POST /chat           {"question": "...", "session_id": "..."}  as a stream of events
GET  /chat/history?session_id=...
POST /ask            {"question": "...", "top_k": 6}
POST /search         {"query": "..."}
GET  /knowledge      everything you have taught it, with its provenance
POST /knowledge      {"text": "...", "title": "...", "source": "..."}
POST /knowledge/upload   multipart: file, title, source — a PDF, an Excel sheet,
                         a Word document, a CSV, a PNG, a JPG
POST /corrections    {"question": "...", "answer": "...", "source": "..."}

POST /signup         {"name", "email", "password", "sims_username", "sims_password"}
POST /login          {"email", "password"}
POST /logout
GET  /me             who is signed in, and what is connected
GET  /me/connectors
PUT  /me/connectors/{name}     {"account", "secret", "extra"}
DELETE /me/connectors/{name}
GET  /me/google/authorise      the Google consent URL
GET  /oauth/google/callback
GET  /personal/summary          your record, your coursework, your calendar
POST /personal/share            {"text"} -> a WhatsApp link
GET  /personal/links            where Meet, Zoom, Classroom and SIMS are
POST /personal/meet             create a calendar event with a Meet link
POST /personal/zoom             create a Zoom meeting
POST /personal/whatsapp/send    post into a group through the Cloud API
POST /whatsapp/webhook          Meta's webhook

GET  /health
GET  /corpus
GET  /api            what this service is
```

`/ask` returns the answer, whether it was refused and why, the citation
report, the sources with their locators, and the retrieval diagnostics.

`/chat` is the same answer as a stream: a `meta` event with the sources,
then a `delta` event per fragment of the answer, then a `done` event with
the citations. `/health` reports which backend will answer, so a service
that has fallen back to quoting the corpus says so instead of pretending
to be the same thing.

`/corrections` is the self-learning door: it records the correction and
rebuilds the index in the background, so the next question can reach it.
`POST /knowledge` is the same door for material the assistant has never
seen: it is saved as the student's material, never as an official document.

## Corpus

```
corpus/
  local/    documents the team holds (notes, handouts, PDFs)
  web/      pages fetched from the public website, with .meta.json sidecars
  manual/   everything you have taught it -- never labelled official
```

Each document may carry a sidecar `<name>.meta.json`:

```json
{
  "title": "Academic Calendar 2025",
  "authority": "official",
  "publisher": "Presidency University",
  "url": "https://...",
  "published": "2025-01-01"
}
```

A chunk never spans a page boundary, so a citation can name one page and
be honest about it. Site furniture that repeats across pages is removed
before indexing — see `campus_pu/corpus/boilerplate.py` — but the
material you supplied is never filtered, and identical pages saved under
several addresses are indexed once with the other addresses kept on the
citation.

## Evaluation

`campus-pu eval` runs the benchmark in `benchmark/questions.json` and
reports:

* **retrieval hit rate** — did the right document come back?
* **mean keyword recall** — did the answer contain the required facts?
* **mean citation accuracy** — do the citations point at passages that
  actually support the sentence?
* **fully cited rate** — did every claim carry a citation?
* **refusal accuracy** — on questions the corpus cannot answer, did the
  system refuse?

The runner reports misses, including refusals on answerable questions. It
also checks the benchmark itself: an "unanswerable" question whose own
expected document was retrieved is reported as a defect in the question,
not as a success.

**The refusal gate's thresholds are measured, not guessed.** They have to
be: the gate decides whether the assistant is allowed to speak, and a
corpus change can quietly make it more forgiving about questions the
corpus does not cover. `diagnostics/calibrate_gate.py` runs the retriever
over all 160 benchmark questions and sweeps the two thresholds, so the
operating point can be chosen from the distribution instead of from
experience — and so the next corpus change can be checked in a minute
rather than discovered in an hour-long evaluation.

The Bangla and English subsets are scored separately, so a weak result for
one language is visible instead of being averaged away. This is not
decoration: the Bangla half of the system was quietly broken for a while
— the accent stripper was removing Bangla vowel signs, and the English
embedding model was out-voting a perfect lexical match on Bangla
queries — while the English numbers stayed perfectly healthy. `docs/
BUILD_REPORT.md` §5.14 has the whole story.

### The benchmark is validated too

A benchmark is a measuring instrument, so it has its own checks. A
question whose expected answer the corpus never states would be scored
as if the model had failed — so that is checked mechanically:

```bash
python scripts/validate_benchmark.py     # every expected answer vs. the corpus
python scripts/coverage_sweep.py         # retrieve evidence for every question
```

`validate_benchmark.py` reports **0 blocking, 0 repairable** defects on
the shipped set, and `tests/test_benchmark_validity.py` fails the build
if that stops being true. The coverage sweep writes the retrieved
evidence for every question to `diagnostics/` so the unanswerable half —
which needs a human to read the evidence, not a heuristic to pass it —
can be checked properly.

The first audit of the 160-question set found **30 defective questions**
(14 whose expected answer was not in the corpus at all, 16 pointing at
the wrong document, plus silent ones where the expected keyword matched
an unrelated passage). `docs/BUILD_REPORT.md` §3.1 has the full list and
what each one was.


## Tests

```bash
python run_tests.py          # everything
python run_tests.py test_bm25 -v
```

The suite never needs the network, a model, or a GPU.

## Layout

```
campus_pu/
  config.py            settings, all overridable from the environment
  textproc.py          English + Bangla tokenisation and light stemming
  conversation.py      the thread: follow-ups, context, the prompt block
  knowledge.py         the teaching layer: documents, corrections, question pairs
  accounts.py          student accounts, passwords, sessions, per-user scoping
  secrets.py           encrypting a credential at rest
  personal.py          what counts as a personal question, and the evidence for it
  integrations/        sims, google, whatsapp, zoom -- the connectors
  corpus/              loading, chunking, boilerplate removal, the index
  retrieval/           BM25, dense embeddings, hybrid fusion
  llm/                 providers (Ollama, OpenCode, extractive) and prompts
  grounding/           the refusal gate, the prompt, citation verification
  eval/                the benchmark, the metrics, the runner
  api/                 the FastAPI service and the chat interface
    accounts.py        the account and connector endpoints
    web/               index.html, styles.css, app.js, logo.svg -- the interface
scripts/
  seed_corpus.py       fetches the public pages
  build_benchmark.py   writes the question set
  validate_benchmark.py checks every expected answer against the corpus
  coverage_sweep.py    retrieves the evidence for every question
  rescore_eval.py      re-scores a stored report without re-running the model
benchmark/             the question set
reports/               evaluation reports
diagnostics/           the scripts that measure things, and their output
tests/                 the test suite
docs/
  BUILD_REPORT.md      what was built, what was measured, what broke
  TEACHING_CAMPUS_PU.md  how to teach it, and why it is not trained
```

`diagnostics/` holds the scripts that keep the claims honest. They are
not throwaway: `chunk_coverage.py` proves the chunker loses no text,
`verify_teach_loop.py` proves the teaching loop end to end against the
real corpus, `compare_evals.py` measures how far a metric moved between
two runs, `measure_echo_effect.py` isolates one change from another,
`verify_index_unchanged.py` proves that a change to the corpus did
not move the index, `compare_extraction.py` proves that the loader's
furniture rule removes navigation and nothing else, and `ui_check.py`
drives the real chat interface in a real browser and fails on any console
error. Each one answers a question that a report would otherwise only
assert.

## Limitations

* The corpus is small. A real deployment needs the academic calendar, the
  course outlines, the examination regulations and the fee schedules as
  documents, not as web pages.
* The extractive fallback cannot paraphrase. It is a floor, not a product.
* Bangla support is real at the retrieval layer (the tokenizer handles the
  script) and weaker at the generation layer, which depends on the model
  being chosen well.
* The refusal threshold is calibrated by hand against this corpus. A
  different corpus needs a different calibration, and the threshold should
  be reported with every evaluation.
* Teaching the assistant something does not check that it is true. The
  material you supply is reachable and citable; whether it is correct is
  your judgement, and it stays labelled as yours.
* Page-level citation is still theory: the corpus is web pages, and no
  chunk carries a page number. Section-level citation is real.
* **The university's own website disagrees with itself about the fees.**
  `academics-cse.html` puts the BSc in CSE day-batch total at 7,47,800/- and
  `academics-cse-programs.html` puts it at 7,29,800/-; the per-credit figure,
  4,700/-, is the same on every page. The assistant answers with the page it
  retrieved and cites it, so the citation is where the disagreement shows —
  but a student paying a fee should confirm it with the admission office.
  `diagnostics/audit_conflicts.py` finds all eight such pairs.
* The personal layer reads the pages it knows about. The SIMS student area
  has several screens, and only those the connector names are read; a screen
  it cannot reach is reported as an error against that page rather than
  silently skipped.
