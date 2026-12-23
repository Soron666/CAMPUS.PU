# CAMPUS.PU

**A university-specialised AI assistant for the Department of CSE, Presidency University.**

CAMPUS.PU keeps a curated corpus of official university documents on the
student's own machine and hands it to a language model at answer time. The
model is not asked to memorise the university; it is given the documents, and
every claim it makes is tied back to the document and location it came from.
When the corpus does not contain the answer, the assistant says so and points
at the office that would know, rather than producing a confident guess.

This repository is the implementation for the Capstone Project 1 proposal.

---

## Install

CAMPUS.PU runs on the student's own machine: the corpus, the index, the
accounts and the encrypted passwords are all local. There is no server to
call and no account to make. A free Google Gemini API key is what turns the
grounded fallback into a written answer, and it is optional.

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

### 2. Add a Gemini API key

The answers are written by **Google Gemini**. There is no local model runtime any
more and nothing to pull: a free API key is all that is needed.

Get one at [aistudio.google.com/apikey](https://aistudio.google.com/apikey) and
paste it into the **AI model** panel in the top bar of the chat. The key is
stored encrypted on this machine and is never shown again.

Both shapes of Google key are accepted — the older `AIza...` one and the
newer `AQ....` one — and a key that arrives with the invisible byte order
mark a Windows editor adds is cleaned up rather than refused. Google retires
models for some keys and not for others, so when a model is refused the
assistant tries the next one instead of failing the question; the model that
answered is remembered, so the next question does not pay for the failed
attempt again.

Without a key the assistant still works: it falls back to the offline answerer,
which quotes the passages it finds and refuses what they do not cover. The
answers are shorter and less well shaped, but nothing is invented and no
question is sent anywhere.

### 3. Run the launcher

| | |
|---|---|
| **Windows** | double-click **`run_campus_pu.bat`** |
| **macOS / Linux** | `chmod +x run_campus_pu.sh` then **`./run_campus_pu.sh`** |

The launcher finds a Python on the machine, creates a `.venv` beside itself,
installs whatever is missing, builds the index if it is missing, and opens the
chat in your browser.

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

`requirements.txt` says what is needed; `requirements.lock` pins the
versions that are known to work, so a fresh install gets the same thing
that works here — fastembed and playwright in particular move fast
enough that a new release can break an install that was fine yesterday.

`requirements.txt` says what is needed; `requirements.lock` pins the
versions that are known to work, so a fresh install gets the same thing
that works here — fastembed and playwright in particular move fast
enough that a new release can break an install that was fine yesterday.

### What the machine needs

| | |
|---|---|
| OS | Windows 10/11, macOS, or Linux |
| Python | 3.9 or newer (3.11+ recommended) |
| Memory | 4 GB is the floor; 8 GB is comfortable |
| Disk | about 200 MB — 67 MB for the embedding model, the rest for the project |
| Network | for the packages on the first run, and for each question once a Gemini key is set. Without a key the assistant answers from the corpus alone and nothing leaves the machine. |

### Where the data lives

The accounts, the signed-in sessions and the encrypted SIMS passwords are
written to `data/` on the machine, which is created on first use and is **not**
in this repository. Nothing is uploaded. What does leave the machine is the
question and the passages found for it, and only when a Gemini key has been
configured — the panel says so before the key is saved.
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

### Local, and why it stays local

This was asked as a straight question — one app on every student's
computer, or one website for the whole university — and the answer was
**local**, for three reasons that are about trust rather than about
effort.

**The SIMS password never leaves the student's machine.** The account
holds the login to the student's own university record. On a student's
own computer that login is encrypted with a key that lives beside it and
never travels; on a shared server it becomes a credential the operator
holds, and the operator is not the student. Everything else — the
corpus, the index, the retrieval, the model — can be shared without a
problem, and this is the one thing that cannot.

**The WhatsApp bridge reads a phone.** It is linked to the student's own
WhatsApp account and it runs on the student's own machine, next to the
session that holds the linked device. A hosted version would either
carry the phone's session to a server or ask every student to trust one
with it.

**There is nothing to host, and nobody to answer for.** A university
that puts a shared assistant behind its name carries the duty to keep it
up, to keep it safe, and to answer for what it says. A student running
it on their own laptop carries that duty themselves, and the tool can be
replaced when it is wrong.

The cost is real and it is reach: only students who install it have it,
and a first-year student has to install it before they can use it. That
is the trade, and it was chosen.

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
 │   GENERATION    │   Gemini / extractive            campus_pu/llm/provider.py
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

### The arithmetic is made in code

Some questions are not retrieval at all. "If I take three more courses at
three credits each, how many credits will I have?" is a sum over the
credit column of your own register — a column that is already in hand.

`campus_pu/calculate.py` makes that sum and hands the result to the
model as evidence, exactly like a retrieved passage. The model is not
asked to add three numbers: a model shown "1.00, 3.00, 3.00" and asked
for the total will sometimes add them and sometimes not, and when it
does it may be out by a credit. A credit total that is wrong looks
right, so it is not left to the model.

Two rules keep it honest. The numbers come from your record or from a
document, never from the model. And **no numbers, no calculation** —
when the figures are not there, the calculation does not happen and the
assistant says so rather than estimating.

### The open web fills a gap; the university answers the university

Most questions are the university's to answer, and for those the corpus
is the only source that is used. The open web is asked about one thing
only: a question about **this** university that the university's own
documents did not answer. It fills the gap, and the answer says which
page it came from and gives its URL.

It is not a general search engine behind a university corpus. A question
about another university -- what they charge, how their grading works
-- is not searched and not answered: this assistant is for one
university, and it does not answer for anybody else. The weather in
your own city is the one thing outside it that is still answered,
because it is a lookup of where you are standing rather than a search.

The decision is made **in code**, not by the model. A question about
your own record is never searched: no web page is the authority on you.

A question about *this* university's own business — its admissions
rules, its fees, its courses — is searched **only when the university's
own documents did not answer it**. That rule is written down because
its absence was expensive: the search answered "the admission
requirements for CSE" with Harvard's and Yale's, and "the fees for msc"
with the price of an MSC **cruise**. Handed two universities' answers
and this university's own, the model declined — because they did not
agree.

So the order does not change: the university's own documents are still
what you are given when they hold the answer, and the corpus passages
are still dropped when they do not. What has changed is that a question
the corpus cannot answer is **no longer refused** when the web holds
one — the answer is given, it is labelled as somebody else's words, and
it carries the URL it came from. A question about *another* university is
not answered at all: their rules are not this university's rules, and
"the fees of other private universities in Bangladesh" is a question this
assistant does not answer for anybody else.

A web result is evidence like any other passage, labelled `E` for
**external**, and the answer says plainly that it came from outside the
university and gives the URL. It never enters the official corpus: it
is quoted once and it is not indexed, collected or versioned alongside
the university's own documents. The search runs only when the corpus
had no answer, so a question the university can answer never waits on a
search engine.

The weather is the one question the ordinary web could not answer: the
weather pages are JavaScript-rendered, and the readable text of
weather.com is 458 characters of navigation with no temperature in it.
So the weather is asked of a service that answers in plain text —
`wttr.in` — and its one line ("Dhaka: ✨ +19°C +20°C 78% ↘7km/h") is
quoted like any other external source, with its URL. It is still the
open web, and it still never enters the corpus. It is also the **only**
result kept for that question: the pages behind the other results are
weather sites the model cannot read, and a model shown a list of
headings and one reading reads the headings and declines the reading.

**The web is reached through Agent Reach**
([github.com/Panniantong/agent-reach](https://github.com/Panniantong/agent-reach)),
a router for internet access, when it is on the machine. Two of its
paths are used: **Exa**, a search that answers with the page's own
words rather than a description of the page — a search for the CSE
tuition fee comes back with the university's own fee table, which is
the answer, instead of a list of links to it — and the **Jina Reader**,
which fetches a page as markdown rather than as HTML to be stripped, so
that a page which draws itself with JavaScript can be read at all.

Both are optional. A machine without them still gets the old behaviour:
the DuckDuckGo endpoint and the tag stripper. A backend that is not
there is a backend that is not used, and a search that fails is
reported as a failure rather than turned into an empty-but-successful
search.

Two things had to be true before the web could answer anything. The
**refusal sentence** had to fit the sources — the model was told, once,
to answer "I could not find that in the Presidency University
documents I have" when the sources did not hold the answer, and it said
exactly that, about the weather in Dhaka, while it was holding the
weather in Dhaka in its hand. A question answered from the web now
gets its own system prompt, whose refusal is about the web and whose
rule 9 says that a page from the open web is an answer. And the
**query** had to be the student's own question: rewriting "who won the
last CSE programming contest?" into "…Presidency University CSE…"
stopped the search answering with other universities' contests, and it
also stopped it finding the winner of the CSE Carnival, which the web
does hold.

Turn it off with `CAMPUS_PU_WEB_SEARCH=0`.

**The page is kept.** A question the web answered leaves a note: the
question, the title of the page, its address, a piece of the page's own
words, and the answer that was given at the time — with the date it was
given. The next time the same question comes, that page is used again
instead of the web being searched a second time, so the answer does not
depend on whether the search engine is up, and you are given the same
address.

A remembered page is labelled `E` like any other external source — a page
from the open web is somebody else's words whoever read it — and the
answer says plainly that the page was read before, because a page read
last week is not a page read today. The note is **not** corpus: a web
page is never indexed, collected or versioned alongside the university's
own documents, and it is not filed among them either. `what did you look
up` lists the pages with their dates and their addresses, so you can go
to one yourself.

### The heading a passage is filed under is evidence

The university files each passage under a heading it wrote: "Required
Documents at Time of Admission", "Tuition Fees & Waiver", "Minimum
Grade Requirement". That heading says what the passage is *about*, and
it says it more plainly than the body does — the body of the admission
requirements is a list of photocopies and transcripts, and a question
about the admission requirements shares almost no words with it.

So the retrieval runs a third channel beside the lexical and the dense
one: a passage whose own heading covers the question's words is the
passage the university meant, and it is put in front of the model even
when the scores would have put it further down. A careers page headed
"Requirements" is not the answer to a question about admission
requirements, however many job advertisements in it mention CSE.

Two rules keep that channel honest. The **best** heading match wins,
whatever rank the scores gave it — the rule used to take the best one
that was *not* already in the cut, which skipped the best passage of all
and answered "What is the tuition fee for CSE?" with the Business
Administration's fee table. And a heading-matched passage is shown **on
its own** only when the evidence behind it is as good as the best
passage's, because every department files its fees under the same
heading: "Tuition Fees & Waiver" says a passage is about fees, not
about *this* department.

The question the model reads is the student's question with its
spelling put right — the corpus's own repair, applied to the copy the
model reads. The gate still judges the words the student actually
used, and the student is still shown their own question. It matters
because the model reads the question as well as the passages: "What is
the requirment for taking admission?" was refused with the answer
sitting in the passages, and the same passages were answered when the
word was spelled correctly.

## Requirements

* Python 3.11+ (developed on 3.14)
* `numpy` — the only hard dependency
* `fastembed` — dense embeddings, ONNX, runs offline after one download
* `fastapi` + `uvicorn` — the local HTTP service
* `pdfplumber` or `pypdfium2` — reading PDF documents

```bash
pip install numpy fastembed fastapi uvicorn pdfplumber pypdfium2
```

There is nothing to pull and nothing to download beyond the Python packages:
the model is Google's, and the key is a line of text.

There is no local model runtime any more. The answers are written by Google
Gemini, and the key is pasted into the panel in the top bar — it is stored
encrypted on the machine and is never shown again.

Everything degrades gracefully. If `fastembed` is missing, the retrieval
layer falls back to a deterministic hashing embedder. If no API key is
configured, the system falls back to an extractive answerer that can
only quote the corpus — it cannot hallucinate, because copying is the only
thing it knows how to do.

### How fast is an answer?

The answer is written by Gemini, on Google's hardware, so the wait is a
network round trip rather than the minutes a small model takes on a
laptop's CPU. Two things around that were still worth fixing, and both are
kept:

- **The answers were running to the token cap.** One question in ten wrote
  all 900 tokens — 47 seconds of padding. The cap is 1500 now: high enough
  for a fee schedule to be laid out as a table, and low enough that a
  runaway cannot fill the screen.
- **A loop was being written in full and then thrown away.** The generation
  now stops the moment the answer starts repeating itself, using the same
  rule the post-hoc cut uses, so the answer is the same answer — it just
  arrives sooner.

The prompt is the other half of the wait: the model reads the retrieved
passages before it writes anything, and how many of them it reads is a
choice with a real cost.

**One speed lever was tried and thrown away, and the reason is worth
knowing.** Showing the model four passages instead of five takes about 240
fewer tokens to read. Over the benchmark it looked harmless — the
refusals, the retrieval hit rate and the citation accuracy all held. But
asked *"What is the tuition fee for the BSc in CSE programme?"*, the model
with four passages quoted the **total** in 7 runs out of 8 and the
labelled per-credit figure in **none**; with five passages it quoted the
labelled per-credit figure in **8 out of 8**. The fifth passage is the row
of the fee table that says which column is which, and a student told the
total when they asked the fee walks away with the wrong number.

So the shipped configuration keeps five passages, and the speed comes
from the two changes that cost the student no evidence: an answer is not
allowed to run to the token cap, and a loop is stopped while it is being
written rather than afterwards.

The measurements quoted in `docs/BUILD_REPORT.md` §5.45 are of the local
1B model and describe *that* model. They are kept as the record of why
the token cap and the repetition stop are where they are; they are not a
measurement of Gemini.

## Running it on any PC

CAMPUS.PU runs on a laptop it has never seen. There is no server to
call, no key to buy and no account to make.

**What the machine needs**

| | |
|---|---|
| OS | Windows 10/11, macOS, or Linux |
| Python | 3.9 or newer (3.11+ recommended) |
| Memory | 4 GB is the floor; 8 GB is comfortable |
| Disk | about 200 MB — 67 MB for the embedding model, the rest for the project |
| Network | for the packages on the first run, and for each question once a Gemini key is set. |

**To install it**

1. Unzip `CAMPUS.PU.zip` anywhere — a folder on the Desktop is fine. The
   path does not have to be short and it does not have to be in English.
2. **Windows:** double-click `run_campus_pu.bat`. **macOS or Linux:** open a
   terminal in the folder and run `./run_campus_pu.sh` (the first time,
   `chmod +x run_campus_pu.sh`).
3. That is all. The launcher finds a Python, makes a `.venv` beside itself,
   installs what is missing, builds the index, and opens the chat.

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
creates a local `.venv` and installs them if needed, builds the index if
it is missing, and then opens the chat in your browser. Nothing is asked
of you. The only thing that leaves the machine is the question itself, and
only once a Gemini key has been pasted in.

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
because the page must not depend on anything that is out there: the
chat, the styles and the scripts are all in this folder.

* **The answer is typed out**, token by token, as the model writes it.
* **The sources arrive before the answer.** The passages the assistant is
  reading are on screen while it writes, so you can see what it is
  working from.
* **Every citation is a button.** Click `[S3]` and the passage behind it
  opens beside the conversation, with its section, its locator and the
  URL it came from. A citation that does not support the sentence is
  marked, and the passage still opens — you can see for yourself.
* **The assistant polls every connected source on a ten-second schedule.**
  This is its polling target, not a guarantee that a remote service will
  respond or publish new data within ten seconds. The live bar reports the
  time of the last successful read, so stale or unavailable sources are not
  presented as current.
* **The bar in the top bar says whether it is working**, with the
  clock on it -- **live 4s ago**, or the truth when it is not.  A
  working assistant and a dead one answer the same way, so the page
  tells you which one you are talking to.
* **Every message carries the time and the date it was asked at**, on
  the face of it and in full in the tooltip, so a thread reads like a
  record and not like a list.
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
* **You have to sign in.** The page will not answer until you do: the
  sign-in card stands where the composer would be, and the composer is
  not there until there is an account. The HTTP `/chat` endpoint stays
  public, because the corpus is public — anybody may ask a question
  about the university.
* **The `PUPA` button opens her panel.** What she knows about you, the
  reminders that are waiting, what is worth your attention right now, and
  the conversations she has kept — one call, so the panel and the page
  cannot disagree about any of it. The reminder form in it goes to the
  server, not to the browser: a reminder that only exists in one tab is
  a reminder that is lost when the tab closes.
* **It understands how you write.** A misspelling is a misspelling, not
  a different question: "couse", "semister" and "scheuled" are repaired
  from the corpus's own vocabulary, and the repair is only used to find
  the passage — the answer is still judged on the words you wrote. The
  copy of the question **the model reads** is repaired as well, because
  the model reads the question as well as the passages, and a model
  that cannot read the question decides it does not know what is being
  asked and declines.
* **A question with two parts has two answers.** "What is my CGPA and
  my attendance?" is answered with the CGPA and a line saying what the
  record does not hold — not refused whole, because half of it was
  answered. And "tell me about the scholarship" is a question about the
  university, while "show me my results" is a question about you: the
  request is not a possessive.
* **It understands Bangla.** A question asked in Bangla is searched for
  in English, because the documents are in English, and it is answered
  in Bangla, because that is how you asked — including when the answer
  is that the documents do not say. The glossary of university terms is
  offline and free, so a question it can read costs nothing and is
  answered the same way every time; the model is only asked about the
  words the glossary does not have.
* **It can listen and it can speak.** The microphone in the composer
  takes a question you speak — the little **EN** chip next to it says
  which language it is listening for, and it remembers. The speaker
  reads the answer back, using the machine's own voice where there is
  one, which is free and offline. Both are optional: a browser without
  the Web Speech API simply does not show them.
* **There is a cat.** PUPA lives on the page, and she is not a picture:
  she walks, she leaps, she turns to face where she is going, she sits
  down when she is bored and she licks her paw when she has finished
  answering. **Drag her anywhere on the screen** and she stays where you
  put her. She is drawn in CSS, so she arrives with the page and needs
  no network. See [PUPA](#pupa-the-cat).
* **She moves like a cat, not like a cursor.** The stride is set from
  the walk, so she always finishes on her feet — a walk that is not a
  whole number of strides slides for its last half stride, and that is
  what she used to do. When she is still she breathes, and her ears
  move now and then.
* **She shows that she has learnt.** Teach her a word — "remember that
  hw means homework" — and she takes it in visibly: wide eyes,
  sparkles, and a bubble that names what she has just learnt. The
  service says what was learnt, so the page draws the learning rather
  than guessing at it.
* **She corrects you while you are typing.** Start to write a command
  and she reads the line and offers what she thinks you meant —
  "asignments" gets you *Your assignments* — before you press send.
  The offer sits above the composer and never takes your line away:
  pressing it **puts the phrase in the composer**, so you can send it,
  change it, or ignore it.
* **She wears what you asked for.** A question about money puts on the
  accountant's green visor and a calculator; a question about how
  something is done puts on the teacher's coat, glasses and pointer; code
  and arithmetic put on the engineer's hard hat and wrench; the library
  puts on a waistcoat. The letter on her badge says which one she is.
* **You can talk to the cat.** `@pupa` is for PUPA herself: `@pupa
  help`, `@pupa dance`, `@pupa sit`, `@pupa sleep`, `@pupa jump`,
  `@pupa wave`, `@pupa come here`, `@pupa what have I missed`. The last
  one is the real thing: she hands it to the assistant and the answer
  comes from your own account.
* **She can do things, not only answer questions.** The row of chips
  above the composer — *Today, Plan, Classrooms, Assignments, Missed,
  Due this week, Turned in, Next classes, Messages, CGPA* — are
  commands, and they are **not** questions: they read your own Google
  Classroom, your calendar and your WhatsApp groups and write the
  answer in code. See [The commands](#the-commands).
* **Two of them are the one-stop ones.** **Today** answers with your
  day — the classes that are left, the work that is waiting, the
  reminders that are due, what is worth knowing and how much is unread
  on your phone — in one answer, and says so when a source could not
  be read rather than letting an empty list look like an empty day.
  **Plan** lays your week out by deadline, nearest first, names your
  heaviest day, and offers to keep a reminder for the nearest one.
  Both are made **in code** from the deadlines you actually have.
* **The chips change.** The three cards under the title are built from
  *your* record: the classroom with open work in it, the group that has
  said something, the tools that work on your own record, and a pool of
  university questions that moves round. They are asked for again after
  every answer, so the row is never the same row twice.
* **She says what she has been reading.** PUPA pulls from every
  connector all day. Every couple of minutes she says what is new —
  *"I read 3 new assignments from Google Classroom"* — and when a
  source cannot be read she says that too, because "no new messages"
  and "I could not look" are different facts.
* **She learns your way of writing.** Say *"remember that hw means
  homework"* and from then on *"hw due"* is read as *"homework due"*.
  The shorthand belongs to your account, it survives a restart, and
  *"forget hw"* takes it away again.
* **A wrong command is a small mistake, not a dead end.** If what you
  typed is close to one of the commands but not quite, PUPA says which
  one she thinks you meant and gives you a button to press. The
  question is still answered as a question.
* **Your CGPA.** *CGPA* works it out from the marks in your classrooms
  and the credit hours in your register. A course whose credit hours
  are not known is left out of the weighting and **named**, rather than
  counted as a zero.
* **She remembers you.** *"Remember my name is Rasel"*, *"remember I am in
  semester 5"* — she keeps what you tell her about yourself, with your
  account, and says what she knows when you ask. *"Forget my semester"*
  takes it back. It is kept apart from the shorthand on purpose: a wrong
  word changes what the question is about, and a missing fact about you
  only makes the answer less personal.
* **She sets reminders.** *"Remind me to submit the ENG 105 assignment
  tomorrow at 11"*, or *"remind me in two hours to call home"* — she
  keeps it with your account and tells you when it is time. **Once**, not
  every minute. A line with no time in it is refused rather than guessed
  at, because a reminder that fires at the wrong moment is worse than no
  reminder at all.
* **She tells you what matters.** She reads your classrooms and your
  groups all day and triages them: a deadline, an exam, a notice, a file
  somebody sent. Each thing she names comes with **the reason it was
  named** — *"it mentions a deadline, and it is in a group of this
  university"* — so you are entitled to ask why.
* **She surprises you.** Once a day, on her own, PUPA does something
  small: a true thing about your own data, or a drawing of a cat.
  Nothing she brings can be wrong — it is either a fact about your
  record or a picture of a cat. Say *"surprise me"* and you get one
  without using up the day's.
* **She keeps your chats.** Every conversation is kept with your account,
  so the thread you left is the thread you come back to, and *Earlier
  chats* lists them.
* **She tells you what she can answer.** The welcome screen carries the
  catalogue — *your own record*, *the university*, *the tools* — and she
  rotates a tip through her bubble every nineteen seconds while the
  conversation has not started. It is one catalogue on the server, so the
  screen, her bubble and the commands cannot disagree about it. See
  [PUPA, the cat](#pupa-the-cat).
* **She reads the files that arrive on your phone.** An exam notice that
  arrives as a PDF, a marks sheet that arrives as a spreadsheet and a
  noticeboard that arrives as a photograph are all things a university
  says, and all of them are read — with the corpus's own readers, so **a
  picture is read by OCR** — and saved as your own material under the
  file's own name. It can then be answered from, cited by name, and taken
  away again like anything else you supplied. A file that cannot be read
  says why, and is tried again later rather than quietly forgotten.
* **You can take things away.** The account panel has a section, **What
  is stored on this machine**, that lists what is being kept: the
  accounts you have attached, the copies of the documents that have been
  made, and the facts she has learned about you. Each one can be
  detached, removed or forgotten on its own, and the copies can be
  cleared at once. Removing a copy is not the same as detaching the
  account: the first is *"I do not want that here any more"*, the second
  is *"stop bringing it"*.

The terminal chat (`run_campus_pu.bat chat`) keeps the same thread.

### PUPA, the cat

PUPA is drawn in the page — one SVG, no image files, no network — and she
is not a picture of a cat. She walks, she leaps, she turns to face where
she is going, she sits down when she is bored and she licks her paw when
she has finished answering. **Drag her anywhere on the screen** and she
stays where you put her.

* **She sleeps as a loaf.** `@pupa sleep` does not squash the standing
  cat: it puts the standing shape away and draws a **loaf** in its place
  — a low round mound, the head sunk and tipped to one side, the ears
  laid back, the front paws tucked at the corners of the chest, the
  collar and the bell under the chin, and the tail curled round the
  front along the ground. A squashed standing cat has its arms in the
  air and its legs sticking out, which is the one thing a sleeping cat
  never looks like.
* **She is never quite still.** A cat that stands perfectly still is a
  picture of a cat. She breathes, she shifts her weight from one leg to
  the other, her head sways, her eyes blink and glance at something now
  and then, an ear turns, and her tail moves — slowly enough that you
  notice it only when you look for it.
* **She greets you in an outfit.** When you sign in she puts on a party
  hat with a pom and a blue bow tie and says hello, and she goes back to
  her everyday collar after a while. The bow is the deep blue of the
  header, because a bow in the colour of the collar is a bow you cannot
  see.
* **You can pet her.** Move the mouse over her and you are stroking her:
  a stroke is a short movement of the mouse, a few strokes together are a
  cat being petted, and she closes her eyes, leans into your hand and
  purrs, with hearts going up over her head. A finger on a screen is a
  drag and not a stroke, so touch is left for carrying her.
* **She says hello when you click her.** *Hello, I am PUPA. How can I help
  you?* -- the same line every time, because a cat that greets you
  differently each time is not greeting you.
* **She wants to get out.** She is not patient about being carried. The
  body wriggles, the legs kick out of phase with each other, the arm
  paws at the air for the floor, the paw slides off her eye and
  scrabbles, the head turns away to look back over her shoulder, the
  ears go flat and the tail lashes -- and she **says so, over and
  over**, in the bubble: *"I am being carried. Say nothing."*, then
  *"Put me down."*, *"Put me down."*, *"I want down."* A cat that wants
  down says it once and then says it again.
* **She is carried the way a cat is carried.** Pick her up and she does
  not hang limply: one arm goes straight out to the side, the other paw
  comes up over her face, and her head is cocked over towards that paw.
  She is **not standing on anything**: the legs that reach the floor are
  put away and two legs that dangle are shown instead, bent at the knee
  with the feet turned back. A cat that is carried and still has her
  feet on the floor is a cat that is standing with a hand in the way.
  **The somebody who is carrying her is not part of the cat** -- the hand
  that was drawn round her chest read as a second creature grabbing her,
  and it is gone. Put her down and she shakes herself off.
* **She looks for things with a glass.** While she is searching she holds
  a magnifying glass in her paw and sweeps it about, and her eyes go with
  it -- and when the passages come back she tells you **where** she was
  looking: *"Looking in your Google Classroom..."*, not *"Reading 3
  passages"*.
* **Her eyes follow your mouse.** A cat watches the thing that is moving.
  The eyes slide a little towards the cursor, and less when it is far
  away; the whole head does not turn, because a head that turns with the
  mouse looks like a puppet.
* **She falls asleep when you leave.** Close the tab or switch to another
  one and she curls up; come back and she stretches and says *"I was
  dozing. Hello."*
* **She does not put a white card on the page.** Her speech is words,
  not a white bubble floating above a white chat box: a card with a
  border and a shadow is the one shape on that screen that looks dropped
  there by accident.
* **She says what she can answer.** The welcome screen carries the
  catalogue — *your own record*, *the university*, *the tools* — and she
  rotates a tip through her bubble while nothing else is going on. It is
  one catalogue, in one place on the server, so the screen, her bubble
  and the commands cannot disagree about what she can do.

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
| `campus-pu stop` | Stop a service that was left behind and is still holding the port |
| `campus-pu status` | What is installed, what is indexed, which backends are live |

### Stopping the service

Closing the window it was started in stops it: Ctrl+C, the window being
closed, and the launcher going away are all handled, and the port is free
again afterwards. `campus-pu stop` is for the other case — a service that
was started in the background, or from a window that has already gone.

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

### The one-stop answer

A student does not want four questions and four answers; they want to
know what today is. So there are two commands that do the joining:

> **Today** — *Here is today, 29 Nov 2026:* the classes that are left,
> the work that is waiting (and how late it is), the reminders that are
> due, what is worth knowing and why, and how many unread messages are
> on the phone.

> **Plan** — *Here is your week, nearest deadline first:* the work you
> have, grouped by the day it is due, with the days left spelled out,
> your heaviest day named, and an offer to keep a reminder for the
> nearest one.

Both are made **in code**, from the deadlines in your own record — not
by a model writing study advice — and both are honest about a source
that could not be read: an empty list is never allowed to look like an
empty day.

And the reminder that **Plan** offers is not a guess either. "Remind
me about the lab report" names something in your record, and the
record knows when it is due, so the reminder is set for the morning of
the day before it — the deadline, read out of the record, rather than a
time invented for you. A reminder about anything that is *not* in your
record is still refused, and you are asked when.

### The data is pulled fresh, not cached

Your record changes without notice: a result is entered in the office, a
teacher posts a syllabus, a deadline moves, a message arrives in a group,
a notice appears on the university website. So the assistant does not
answer from a copy of your record taken hours ago.

**Every pull is live.** A question reads the source it needs, now, and
the answer is made from what came back. Ask "what is my CGPA" and SIMS
is read first; ask what the teacher posted about an exam and the
classroom is read first — its coursework *and* the stream of the course,
which is where a syllabus and its suggested topics actually live. Only
the sources the question names are pulled, and a question that names a
course reads that course and not the others.

Three rules keep this from making the assistant slow or wrong:

- **The kept copy is the fallback, and it says so.** A source that
  cannot be read leaves the record it had, and the answer is made from
  it with a note that it is an older reading. A week-old answer that
  says it is a week old beats no answer — and an answer that pretends
  to be live when it is not is worse than both.
- **A failure is a failure, not an empty record.** A source that fails
  never empties the record it had, so a question is never answered from
  a record that a timeout cleared.
- **A reading waits for the content, not for the clock.** Google's pages
  draw themselves after the page has loaded, so the reader waits for the
  thing it is going to read — the course card, the list of assignments,
  the post itself — and reads it as soon as it is there. A live reading
  of a whole classroom went from 76 seconds to 37, and a reading of the
  one course a question names is a third of that again.

**Each source has its own clock in the background.** WhatsApp messages
are collected every minute — it is a local file. SIMS, the classroom and
the calendar are read every five minutes in the background and again on
demand by a question. The live reading of the phone does not take the
messages away from the collector: it reads the file from the beginning
and leaves the collector's position where it was, so a question and the
background pass can both see the same messages.

Turn the background pass off with `CAMPUS_PU_ON_DEMAND_REFRESH=0`, and
change the intervals with `CAMPUS_PU_CONNECTOR_REFRESH_SECONDS`.

### The connectors

| Connector | What it gives | What it needs |
|---|---|---|
| **SIMS** | Your attendance, results, schedule, fees and exam record | Your SIMS username and password |
| **Google Classroom** | Your courses and their coursework | **Your Google address and your Google password** — nothing else |
| **Google Calendar** | Your timetable, and a new Meet link on request | The same Google connection |
| **Zoom** | Your meetings, and the ability to create one | Your own access token |
| **WhatsApp** | Share an answer into a group, and read the groups you are in | Your Meta business account — **or nothing at all**: a QR code links your own phone |
| **Your phone** | The messages in the WhatsApp groups your phone is in | Node.js, and a code you scan with your phone |
| **University website** | The pages you watch, collected and kept up to date | Nothing — the pages are public |
| **Facebook page** | The posts of a page — notices, exam dates, results | A page access token with `pages_read_engagement` |

**Google needs no Cloud project.** The Classroom and Calendar APIs want
an OAuth token, and an OAuth token wants a client id and a client
secret, and a client id wants a Google Cloud console — four things to
ask of a student who only wants their own coursework in a chat window.
So the connector signs in the way a browser does: your Google address and
your Google password, posted to Google's own sign-in form. What is kept
is the session that comes back, and — encrypted, in the same place, and
never shown again — the password beside it. The classroom and the
calendar are then read out of your own pages with that session.

**The password is kept because Google asks for it again.** The session
Google hands out is a session: Google checks it, and every so often it
asks for the password once more. A student who has to type that
password into the panel every few weeks has not really connected
anything — so the reader answers Google's question itself. When Google
asks which account and then for the password, the reader picks your
account and types the password it kept, and carries on reading your
classroom. Nothing is asked of you, and nothing is shown to you.

**Your calendar is your calendar.** The university publishes an academic
calendar, and a question about *your* calendar is never answered with
it. When your calendar cannot be read, the answer says so, says why,
and names the one thing that fixes it.

**The class links your teachers send.** A teacher posts the sheet of a
class, or the meeting of a class, or the Zoom room of a class, in a
message on your linked phone. PUPA finds those links, keeps them with
your record, and tells you when one arrives -- and the notification
opens the link when you click it. Afterwards they are yours to ask for:

```
you> what was the class sheet link?

  The class sheet from CSE403 -- Section 17, posted on 30 November:
  https://docs.google.com/spreadsheets/d/1AbC/edit
```

The **Sign in again** button on the Google card is there for the times
you want to do it yourself: press it and a browser window opens with
Google's own form, or leave the password box empty and the assistant
signs in with the password it kept. The cookies that are alive after a
reading are the ones that are kept, so the session is not written down
once and left to go stale.

**The connection stays until you take it apart.** Google hands out a
session and then checks it, and every so often it asks for the password
again -- so the reading answers that question itself, from the password
it kept, and the session is renewed without you. The renewal is kept
even when the reading that asked for it failed, because the cookies
Google handed out on the way to the failure are the session that is
alive. Nothing but the **Disconnect** button on the Google card takes
the connection away.

**The panel and the answer say the same thing.** They used to ask
different questions -- the panel asked whether there was a connector
record, and the answer asked whether there was a session that worked --
so the panel could say CONNECTED while the answer said *"Google Classroom
is not connected for this account"*. Both now ask the same question, in
one place, and give the same answer. The record drawer shows **the
reading the answer was built from**, rather than making a reading of its
own: a plain HTTP reading cannot renew a session that has gone old, so
it used to tell the student to sign in again while the answer, read a
moment later in a browser, worked.

**A password session is read in a browser.** Google's own web apps draw
themselves with JavaScript: the Classroom home page is a shell that
fills itself in once the page has loaded, and the calendar is a grid
that is drawn afterwards. A program that downloads the HTML gets the
shell — and a reader that reads only the shell finds no coursework in
it, and has to tell a student who connected Google an hour ago that
"Google Classroom is not connected". So the session is read the way the
student reads it: in a browser, with the session's own cookies, once
the page has drawn itself. The courses come from the cards on the
Classroom home page, the coursework from the Classwork tab, and the
events from the calendar's own weeks — walked forward, because the week
that opens is often empty.

**The stream is read as well as the coursework.** The Classwork tab
holds the list of assignments; the **stream** of a course holds what the
teacher wrote — the announcements, the materials and the questions. A
course's exam syllabus and the topics the exam will be asked on are a
post, and they are nowhere else: *"CSE437 final exam syllabus"* was
answered with last term's exam schedule because the stream was never
read, and the teacher's own post about it sat unread in the same
classroom. So the stream is read too, and a post is read apart — the
name of the thing, who posted it, the day of it, and what it says. The
page's own furniture is not a post: the options button and the comment
box beside every post are not things the teacher wrote, and a reader
that took them for posts would say the teacher posted "More options".

**The sign-in happens in a window, because Google will not let a script
in.** Asked as a program, Google's sign-in answers with a captcha, and a
captcha cannot be solved by a program; asked by a browser that says it
is being automated, it answers *"This browser or app may not be
secure"*. So the assistant opens **your own Chrome** — started with a
temporary profile and nothing on the command line that announces
automation — fills in Google's own form with the address and password
you gave it, and waits there. If Google asks for a captcha or a
verification code, the window stays open and you answer it. The panel
says what the window is doing (*"waiting for Google to answer"*, *"typing
the password"*) and says when the session is in. The password is typed
into Google's form and forgotten; the temporary profile is deleted
afterwards.

Google does not always let the sign-in through, and each refusal is
detected and named — *"Google asked for a second factor"*, *"Google
wants to check it is not a robot"*, *"Google does not know that
address"* — rather than being reported as a wrong password, because a
student must not be sent to change a password that was fine. The OAuth
route is still there for anyone who already has a client id; it is
simply not required.

The **WhatsApp share** needs no configuration and works today: the
answer is put into a `wa.me` link that opens WhatsApp with the message
ready to send. The Cloud API adapter is there for when you want it to
post by itself.

### Connecting WhatsApp

WhatsApp is used in three ways, and they need different amounts of work.

**Linking your own phone, and reading your own groups** — the QR code.
This is the one that needs no Meta account at all.

There is no API for reading a personal WhatsApp account: Meta's Cloud API
is for businesses and cannot see one. So the phone is linked the way
WhatsApp Web links it — you scan a code and the machine follows that
link, and the groups you are in become a source the assistant reads.

It needs **Node.js** and two small packages, which are not bundled (they
are a few megabytes and only the students who want this need them):

```
cd "<the install>/campus_pu/whatsapp_bridge"
npm install
```

Then open the account panel → **Your phone** → **Show the code**, and in
your phone: **WhatsApp → Linked devices → Link a device** and scan it.
The code changes every half a minute, so the panel refreshes it while it
waits.

**You scan once.** The linked session is kept on this machine, so the
bridge reconnects by itself afterwards — after a restart of the service,
or after the machine sleeps. It only asks for a new code if you unlink
the phone, or if the session is no longer accepted.

If something does go wrong, the bridge keeps a log of what it saw:
`whatsapp/bridge.log`, beside the session it belongs to. It is written
in plain words as well as the library's own chatter, and the whole
protocol conversation can be turned on with `CAMPUS_PU_BRIDGE_DEBUG=1`
when the reason is still not obvious.

What it does and does not do:

| | |
|---|---|
| **Reads** | the messages in the groups your phone is in |
| **Reads the files** | a PDF, a spreadsheet, a picture or a document that arrives in a group is downloaded and read, so *what did they send about the exam* has an answer |
| **Never sends** | the link is one-way. Posting into a group is still the share link and the Cloud API below |
| **Is kept** | the linked session is encrypted with the same master key as your SIMS password, and it never goes to the browser |
| **Is yours to remove** | **Unlink** stops the bridge and deletes the session |

**The group names are the real ones.** A phone does not tell you a
group's name until it has synced its chats, so a group written down
before the sync finishes ends up under its own identifier —
`120363410108310459@g.us` — and a column of identifiers is not a list of
groups. The bridge therefore asks the phone for the names **again once
the history sync has finished**, and again for any group that still has
no name when the phone tells it about a new chat. A group whose name
has been found is marked as named, and a group whose name has not been
found is still shown, but honestly.

**The files are read, not just listed.** A notice that arrives as a PDF,
a marks sheet that arrives as a spreadsheet, and a noticeboard that
arrives as a photograph of a printed page are all things a university
tells its students, and all of them are read with the same readers the
corpus uses — so a scanned PDF is read by OCR, and a spreadsheet is
read as rows. A file that cannot be read says so, with the reason, and
is never reported as an empty file.

**A file that arrives is remembered.** Its text is saved into the corpus
as your own material, under the file's own name, so it can be answered
from and cited by name — *"The CSE402 viva will be held in the
Examination Hall on the fourth floor of Block B"*, with **Exam
Notice.txt** named in the sources. The same file is not read twice, but
a file that has changed is read again, because a changed size is a
changed file. Both doors end in the same folder: the files the linked
phone drops and the files Meta's webhook delivers.

The messages are kept with your own record, not in the shared corpus:
they are yours, and they are shown to you and to nobody else. The most
recent two hundred are kept, which is what a question like *what did
the group say about the exam* wants — what was said, not everything
that ever was.

**Posting an answer into a group by itself** — the Cloud API. Two
values are needed, both from a Meta business account:

| What | Where it comes from |
|---|---|
| **Phone number id** | Meta Business Suite → the number → *Account settings* → **Phone number id** |
| **Permanent access token** | Meta Business Suite → the number → *Account settings* → **Access tokens** → create a **permanent** token (not the 24-hour one) |

Paste both into the **WhatsApp** card in the account panel and press
**Connect**. The token is encrypted on this machine before it touches
the disk, and it is never sent back to the browser.

**Reading the messages that arrive** — the webhook. Meta pushes the
incoming messages to the assistant, and Meta can only reach an address
on the internet. So this needs two more things.

1. **A public address for this service.** It listens on
   `127.0.0.1:8077`, which nothing outside this machine can see. Put a
   tunnel in front of it — `ngrok http 8077`, or
   `cloudflared tunnel --url http://127.0.0.1:8077` — and give the
   address to the service. Put it in the `.env` file beside the code:

   ```
   CAMPUS_PU_PUBLIC_URL=https://your-tunnel-address
   ```

2. **The token Meta's handshake is checked against.** Any string will
   do, as long as Meta is given the same one:

   ```
   CAMPUS_PU_WHATSAPP_VERIFY_TOKEN=the-same-string-you-give-meta
   ```

Then, in Meta's WhatsApp product → *Configuration* → *Webhooks*:

| | |
|---|---|
| **Callback URL** | `https://your-tunnel-address/whatsapp/webhook` |
| **Verify token** | the same string you put in the settings |
| **Subscribe to** | the `messages` field |

The account panel shows the webhook address to copy, and says when the
handshake token is not set yet. Every incoming message says which
business number it arrived on, and that number is matched against the
one you connected: a message that cannot be matched belongs to nobody
and is shown to nobody, rather than shown to the wrong student.

The **website** and the **Facebook page** are the collectors the
capstone paper describes ([arXiv:2511.04172](https://arxiv.org/abs/2511.04172),
section III-A): the pages are fetched, the text is hashed with SHA-256,
and the hash decides whether anything changed. A page that has not changed
is not collected again; a page that has changed becomes a new document
and the earlier text is kept as a version. The documents go into the
corpus, where they can be cited; the record of the collection — the
hashes, the timestamps and the earlier versions — goes into **your
profile**, next to your SIMS record and your coursework.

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
POST /me/connectors/google/reconnect   sign in again, in a browser
DELETE /me/connectors/{name}
GET  /me/google/authorise      the Google consent URL (OAuth; optional)
GET  /oauth/google/callback
GET  /personal/summary          your record, your coursework, your calendar
POST /personal/share            {"text"} -> a WhatsApp link
GET  /personal/links            where Meet, Zoom, Classroom and SIMS are
POST /personal/meet             create a calendar event with a Meet link
POST /personal/zoom             create a Zoom meeting
POST /personal/whatsapp/send    post into a group through the Cloud API
POST /whatsapp/webhook          Meta's webhook

GET  /api/commands              every command, and the phrases that reach it
POST /api/commands/run          {"command"|"text"} -> the answer, in code
GET  /api/commands/notices      what is new since PUPA last looked
POST /api/suggest               {"text"} -> the commands a line was probably meant as
GET  /api/suggestions           the chips, built from the student's own record
GET  /api/memory                the shorthand this student has taught
POST /api/memory                {"phrase", "expansion"} -> teach it a word
DELETE /api/memory              forget every phrase
DELETE /api/memory?phrase=...   forget one phrase
GET  /api/pupa/announcements    what PUPA has read, and what she has learned
GET  /api/pupa/capabilities     what she can answer: the catalogue, in one place
GET  /api/pupa/cached           the copies of the documents kept on this machine
DELETE /api/pupa/cached         remove every copy
DELETE /api/pupa/cached/{key}   remove one copy
GET  /api/pupa/status           what PUPA can see right now, in one line
GET  /api/pupa/panel            what she knows about you, in one answer
GET  /api/pupa/surprise         the small thing she does on her own
GET  /api/profile               what she knows about you
POST /api/profile               {"fact": "my name is Rasel"} -> keep it
DELETE /api/profile?key=name    take it back
GET  /api/reminders             the reminders you have asked for
POST /api/reminders             {"text", "when"} -> set one
DELETE /api/reminders/{id}      take one away
DELETE /api/reminders           take every one away
GET  /api/important             what matters right now, and why it does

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

### What is not in this repository

The repository is public, and the documents in `corpus/manual/` are your
own: the marks sheet with the names and the marks of your classmates, the
exam routine you were given, a notice, and a CV that belongs to somebody
else. The app puts them into the corpus, they are yours, and they are
**not** kept in the repository — and neither is anything copied out of
them.

So the tests that need a row of a marks sheet invent one, and so does
anything that needs a row of a routine. The shape is kept — a row is
still a row, and the code still parses it — and the ids, the names and
the marks are nobody's.

The built `index/` is the same rule from the other side: it holds the
text of every document, your uploads included, so it is a build output
and not a source. It is made by `python -m campus_pu ingest` and made
again whenever the corpus changes, and it is not tracked.

`tests/test_the_uploads_stay_out_of_the_repository.py` keeps all of this
true. It holds the strings that must never come back **as digests**,
because a guard that named them would put them back.

And your own account address is not in the repository either: the
diagnostics read it from `data/student_account.txt`, which git ignores.

### Two names, one file

The same file can reach the corpus twice, under two names, and the names
are not always right. The CSE exam routine was first uploaded as "LAB Exam
routine CSE" and later, the very same file, as "CSE Weekend FINAL
Schedule - Fall 2026 (theory)" — and the second name is the correct one,
because the file's own header says "FINAL Examination Schedule (CSE
Weekend) Fall 2026".

De-duplication keeps the name it meets first, so the written (theory)
schedule was called "LAB Exam routine CSE" and answered questions about
the theory examination with the laboratory date, the laboratory room and
the laboratory teacher. The name a document is *called* is now the one
its own words agree with (`campus_pu/corpus/naming.py`); the other name
is kept, stays searchable, and is shown as "also filed as".

### The two exam schedules

The university publishes a laboratory schedule and a written one for the
same programme, and they say almost the same words: the laboratory
schedule's header is "LAB. FINAL Examination Schedule", the written one's
is "FINAL Examination Schedule". A question that says "lab" asks for the
first; a question that says "theory" or "final" asks for the second.

The word that tells them apart is the corpus's own, and it is used as it
is: the passages of the other schedule are not evidence for the question
and are taken out of the cut (`campus_pu/kinds.py`). They used to be
handed to the model together, and it answered a theory question with the
laboratory rows — right words, wrong schedule.

### The eight questions that came back wrong

A student asked eight questions in one sitting. All eight came back
wrong. They are in the catalogue (R050–R057) and in
`tests/test_transcript_fixes.py`, and this is what each of them does now.

| question | before | now |
| --- | --- | --- |
| "What is the tuition fee for the BSc in CSE programme?" | two totals — 7,47,800 and 7,29,800 — and no way to tell which one the university charges | **7,47,800**, the figure the admissions pages, the academic calendar and the CSE department's own fee page publish, with the one page that differs named in a note |
| "আমার ফাইনাল পরীক্ষার তারিখ কবে?" | the **laboratory** date | the written schedule, and the student's own row of it |
| "theory" | an answer that was not a row | the student's own row: 18 January 27, 10:30–12:30, room 215 |
| "only 18" | the open web — and adult video directories | the rows of the 18th, in the student's own schedule |
| "give me theory exam routine" | every row of the table, the other students' included | the student's own row |
| "only for my courses" | the laboratory rows | the student's own row |
| "I want theory" | "I could not find that in your own record" | the student's own row |
| "I dont have ENG 105" | "I could not find that in your own record" | "That is correct; ENG 105 is not on your register" |

Five rules came out of them.

**A course code is a subject.** "I dont have ENG 105" says nothing that
is a topic word — no "course", no "register", no "taking" — so it read no
topic at all, the register was never read, and the student was told their
own record held nothing. The code is the subject, and the register is
what answers it. The code is found with or without a space ("ENG 105",
"CSE401"), and the letters of the spaced form have to be upper case, so
that "the 105 deadline" is not read as a course called THE105.

**The word alone names the schedule.** "theory" on its own, and "I want
theory", name the written schedule — but only when the question says
nothing else. "Theory of computation" is a course; "the final fee" is a
fee. A question that says something else names no kind, and the kind is
then taken from the conversation.

**The register decides whose row a row is.** A schedule holds one row
for every student of a programme, and the model was quoting the other
students' rows — CHE101, CSE109 — as if they were the student's own.
The passage that joins the schedule against the register says which rows
are theirs, and the prompt now says to answer with those.

**A fragment is not a web question.** "only 18" was searched, and the
web answered with adult video directories. Two words carry no question:
they continue something the student has already said. The count is of
the **student's own words**, not of the query the retrieval ended up
with — "only 18" was widened to "only 18 theory" by the schedule it was
continuing, and the widened query has three words.

**A figure the university publishes in two versions is resolved by
hand.** The pages were read and compared, and the outcome is written
down in `campus_pu/figures.py`: which figure the university publishes,
which page carries the other one, and what to say when both are in front
of the model. A curator can be wrong; a heuristic that picks the largest
number cannot be argued with.

### Three doors

The assistant has three ways to answer, and the question says which one
it wants.

* the **corpus** — the university's own documents, and the open web for a
  question about this university that they did not answer;
* the **record** — the signed-in student's own SIMS record, their
  coursework, their messages;
* the **redirect** — for a question that is about none of them.

The third door had no name, and questions fell into the wrong one.
"Write me a poem about the rain" contains the word "me", and the word
made it a question about the student's record: the answer came back
*"I could not find that in your own record"*, which is a true sentence
about a poem. The word "me" is a pronoun before it is a possessive
(`campus_pu/scope.py`), and a question about neither the university, nor
the student, nor the world is now answered with a redirect that says
what this assistant is for.

The same door explains the other two refusals. A web search that **did
not come back** is a fault here, and it is not the same as a search that
held nothing — the student is told which one happened, instead of being
told that the answer was not in the university's papers. And the search
is made **twice** when the first one comes back empty: the endpoint
throttles bursts, and a refusal caused by a throttle is a refusal caused
by us.

### A document that is a picture of a document

A PDF is either **written** — it carries the characters — or **scanned**:
it is a picture of characters. The loader reads the written ones by
pulling the characters out; a scanned page comes back empty, and the
document that was handed in arrives with nothing in it. The student is
then told their document held no answer, and the document did hold one.

So a page that cannot be read as text is read as an image
(`campus_pu/corpus/ocr.py`), and a picture of a document is a document.

* **OAR-OCR** — the Rust toolkit at github.com/GreatV/oar-ocr. It reads
  the characters with PP-OCRv6, finds the layout and the tables with
  PP-StructureV3, and has presets for Arabic (`ocria-nano`) and Thai
  (`openthai`). It is the better of the two on a page with a table on
  it, and a university document is mostly tables.
* **Tesseract** — the older, ubiquitous one, used when OAR is not
  installed, and asked for the languages that are actually installed.

Both engines are given **the same picture**: the page is rendered once,
by pypdfium2, so the two cannot disagree about what the page looked
like. The script of the page decides the preset and the language.
Neither engine is required — `campus_pu doctor` says which ones this
machine has — and both are found even when they are not on the PATH of
the shell that started the service: Tesseract by its known location on
Windows, OAR by the user's own `cargo bin` folder.

On a machine with both, a page of an exam schedule reads like this:

```
FINAL Examination Schedule
Course Code: CSE401 Section: 19
Date: 18 January 27 Monday Time: 10:30 AM - 12:30 PM
Room: 215 Invigilator. mustafizurrahman, wahid
```

Tesseract alone reads the same page as "Course **Cade**", "**Poom**: 324"
and "mubash**wuit**" — so the chain is OAR first, and Tesseract is the
one that answers when OAR is not installed or says nothing.

The language data (English, Arabic and Bangla — about six megabytes)
travels with the code in `tools/tessdata`, so a machine that has
Tesseract but no data of its own can still read a document. To install
the engines:

```
winget install UB-Mannheim.TesseractOCR     # Tesseract
winget install Rustlang.Rustup               # the Rust toolchain
cargo install oar-ocr-cli                    # OAR-OCR (about 15 minutes to build)
```

### A question asked back

"Which batch do you mean — Day, Weekend or Evening?" is a reasonable
question to ask a person and a poor answer to give a student who has
already said "the BSc in CSE programme". The passages in front of the
model held the three batches; the model asked which one it wanted and
gave the student nothing.

A counter-question is a **non-answer**, the same way a refusal is, so
the paths that answer a question the model did not answer are the paths
that answer it: the student's own document quoted, the record's note,
and the second attempt with the passages pointed at. What counts as one
is decided by the shape of the text and not by a list of phrases: it
ends in a question mark, it cites nothing, and **every** sentence in it
is a question. "Your exam is on the 18th. Which other courses do you
want?" answers and then offers to go on, and it is left alone.

## Evaluation

### The catalogue: every question a student can ask

`benchmark/student_questions.json` is the inventory of the question space —
91 questions in the words a student actually writes them: "my cgpa?",
"semister", "plz tell me the fees for msc", "আমার ল্যাব এক্সাম কবে?",
"what classes do I have on monday". Each entry says whether the answer is
**there** — and 15 of them say it is not, with the reason written down
(SIMS has no attendance page; the university does not award an MSc; the
library page publishes no opening hours). A refusal on one of those is the
correct behaviour, and the harness scores it as a pass.
`diagnostics/question_coverage.py` runs the catalogue against the running
service and judges every answer: **answered**, **refused**, or **wrong**,
where wrong means the answer came from the wrong side — a fact about
somebody else, or about the university, presented as the student's own.
The pass rate depends on whether the catalogue says the answer is there:
counting every refusal as a pass reported "65 out of 72" while 36
questions went unanswered, and the number was wrong about what should
have happened.

A timeout is a failed run and is retried — the first run "refused" four
questions the assistant answers in five seconds, and counting a slow
model call as a refusal is counting a broken measurement as a fact.

**A run in which the backend could not answer is not a measurement.**
It happened: the free-tier quota ran out in the middle of a run, the
provider fell back to the extractive answerer, and every question from
that point on came back as a refusal. The plain `/ask` response dropped
the error, so the run was scored as 31 refusals and a pass rate of
57/72. `AskResponse` now carries `error` and `failed`, the harness
retries those questions, and it prints a warning when a run is not a
measurement.

**Where it stands.** The last valid coverage run was **69 of 72**: 54 answered,
18 refused, 0 answered from the wrong source, 0 that could not run, 15 of the
refusals the honest kind (the answer is not there), and **3** questions that
could have been answered and were not — "is the admission deadline still
open?", "what are the library hours?" and "what is my scholarship status?".
Each of those three was answered in another run, with the same code and the
same corpus: the model reads a passage set as "not the answer" about half the
time, and the rescue (a second attempt that names the question's own words)
catches it about half of the time as well. So the number is a sample, and the
sample moves by two or three questions from run to run. The questions that
flip are the same ones each time: the admission requirements, the library
hours, the admission deadline, the scholarship status and the semester fee.

The catalogue has since grown to **91 questions** (76 of them answerable,
15 honest refusals) with the questions of this round added to it, and
those were checked **by hand against the running service** rather than
by the harness, because the model's daily quota was spent. What was
checked, and what it now answers:

| question | before | now |
| --- | --- | --- |
| "theory final" | refused | the student's own row of the written schedule |
| "my theory exam schedule" | the laboratory rows, in the laboratory document | the written schedule: 18 January 27, 10:30–12:30, room 215 |
| "final exam routine" | the laboratory rows | the written schedule, in a table |
| "when is my final exam" | the laboratory date | the written date |
| "my lab exam routine" | the laboratory rows | the laboratory rows, in the laboratory document |
| "what is the latest on WhatsApp?" | Meta's blog about WhatsApp's new features | the linked phone: no group message has arrived yet |
| "any new message in the CSE group?" | the Canadian Securities Exchange | the linked phone: no group message has arrived yet |
| "what have I missed?" | "I could not find that in your own record" | which page is missing, and what to connect |
| "How much have I missed so far? also shows unread whatsapp group messages" | the first part only | both parts: the record's gap **and** the unread messages of the groups |
| "what are my unread whatsapp messages?" | "I could not find that in your own record" | the newest messages of your groups, with the time they were sent |

### The WhatsApp history

The linked phone is read whole. WhatsApp pushes the conversations of a
phone to a device that is **newly paired**, so the bridge asks for the
whole history, and the messages are written with the time they were
**sent** -- a message of last week said last week, and "what did they
say last week?" can be told apart from "what is the latest?".

The groups are written down as the phone tells us about them, with their
names and their unread counts -- including the groups that have not said
anything, which no list built from the messages could hold. A group the
phone names only by an identifier is still recognised as this
university's if it talks about this university's courses ("CSE401" is
this university's course, whatever the phone calls the group).

Every one of the student's own groups is **shown**; only this
university's groups, naming one of its courses, are **learned from**
into the corpus.

Pulling the history again means pairing again -- the request for the
whole history travels with the registration of a device, not with an
ordinary connection. `POST /api/whatsapp/history` forgets the session
and shows a fresh code; scan it once in WhatsApp under **Linked
devices**, and the earlier conversations come in with it.

The harness has to be run again when the quota resets; the number above is
from the 72-question catalogue and is not a claim about the 83.

**The catalogue, for students.** `QUESTIONS-A-STUDENT-CAN-ASK.txt` is the
same inventory written out in plain text: every question a student can
ask, grouped by where the answer has to come from, with the ones that have
no answer anywhere listed at the end and the reason for each. It is
written from `benchmark/student_questions.json` by
`diagnostics/write_question_catalogue.py`, so it cannot drift away from
what is measured.

The retrieval side — which needs no model and is therefore always
measurable — stands at **114/120** answerable questions reaching the
model, **20/40** unanswerable ones getting through, and the expected
document in the top five for **110/120** and the top six for
**112/120**.

The free tier allows 500 requests a day and a coverage run can make two
calls per question, so a full run and a half is the day's budget. The
160-question model benchmark cannot be run on this key at all.

### The benchmark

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
  calculate.py         arithmetic over the record, made in code
  commands.py          the commands: fetch and format, in code, never through the model
  memory.py            the student's own shorthand, kept per account
  suggest.py           what a mistyped command was probably meant to be
  announce.py          what PUPA has read, said out loud
  capabilities.py      what she can answer: one catalogue, in one place
  media_memory.py      the files that arrive on a phone, read and remembered
  integrations/        sims, google, google_session, whatsapp, zoom, web, media --
                       the connectors, and the reader for what arrives on them
  corpus/              loading, chunking, boilerplate removal, the index
  retrieval/           BM25, dense embeddings, hybrid fusion
  llm/                 providers (Gemini, extractive) and prompts
  refresh.py           keeping a student's own record current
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
  student_questions.json  every question a student can ask, and whether the
                          answer is actually there
reports/               evaluation reports
diagnostics/           the scripts that measure things, and their output
  question_coverage.py runs the catalogue against the running service and
                      judges every answer: answered, refused, or wrong
  measure_retrieval.py measures the retrieval and the gate without the model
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

The folder used to hold over six hundred files, and most of them were
scripts that did one job each. Those were moved out of the tree -- not
deleted -- and the git log keeps every one of them, so
`git log --diff-filter=A --name-only -- diagnostics/` finds the whole
history. What stays is what can be run again and means something on its
own. `diagnostics/README.md` says what the folder holds and how to find
the moved files.

The web files are changed by splicing them, not by rewriting them, and
`diagnostics/splice.py` is the one tool for it: it keeps the CRLF line
endings and the byte order mark, it is idempotent, and it stops loudly
when its anchor has moved.

### Putting it on a LAN or a server

On this machine the service listens on `127.0.0.1` and nothing outside
it can be reached, so it asks for no password of its own. That is the
right default for a copy running on the student's own laptop.

If you put it somewhere other people can reach it, set a password:

```
set CAMPUS_PU_ACCESS_PASSWORD=the-password
python -m campus_pu serve --host 0.0.0.0
```

With a password set, every answer, every uploaded document and every
change to the settings is behind it. The page asks for the password
once and is given a cookie that says it has been let in; a script
carries it in the `X-Campus-PU-Password` header. The command refuses a
non-loopback `--host` with no password rather than exposing the
service by accident.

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
