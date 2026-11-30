# CAMPUS.PU — quick start

A local, offline assistant for the Department of CSE, Presidency
University. It retrieves from a curated corpus of official university
pages, answers with a citation to the source, and **refuses when the
corpus does not contain the answer** rather than inventing one.

Everything runs on your own machine: the corpus, the index and your account
are all local. The answers are written by **Google Gemini** — get a free key
at [aistudio.google.com/apikey](https://aistudio.google.com/apikey) and paste
it into the **AI model** panel in the top bar. Without a key the assistant
still answers, from the corpus alone, and nothing leaves the machine.

---

## Run it

Unzip the bundle anywhere you like, then:

| | |
|---|---|
| **Windows** | double-click **`run_campus_pu.bat`** |
| **macOS / Linux** | `chmod +x run_campus_pu.sh` once, then **`./run_campus_pu.sh`** |

or from a terminal:

```bat
run_campus_pu.bat
```

That starts everything that is missing and opens the chat in your browser:

```
  CAMPUS.PU
  http://127.0.0.1:8077

  Answers come from the local corpus, with the source attached.
  Close this window, or press Ctrl+C here, to stop the service.
```

The page looks like a chat, and behaves like one:

* you type a question and the answer is written out in front of you;
* **the sources arrive before the answer**, so you can see what it is
  reading while it writes;
* every `[S1]`, `[S2]` is a button -- click it and the passage behind it
  opens beside the conversation, with its section and its URL;
* a citation that does not support the sentence is marked, and the
  passage still opens, so you can judge it yourself;
* "what about the fees?" means the fees for whatever you were just
  discussing;
* and when the corpus does not cover the question, it says so, and names
  the office that would know.

That last one is the point of the whole thing. A system that invented a
Wi-Fi password would be more impressive and less useful.

```
you> What is the credit distribution of the BSc in CSE programme?

  The BSc in CSE programme has 134+6 Credit Hours [S1].
  [S2] provides information about tuition fees for the BSc in CSE ...

you> What is the Wi-Fi password on campus?

  [refused] The corpus passages do not cover the key terms of the
  question (password, wifi).  It says which office to ask instead.
```

That second answer is the point of the whole thing. A system that
invented a Wi-Fi password would be more impressive and less useful.

### Other things the launcher does

| command | what it does |
|---|---|
| `run_campus_pu.bat` | the chat, in your browser |
| `run_campus_pu.bat chat` | the same, in the terminal |
| `run_campus_pu.bat ask "How many ...?"` | one question, then exit |
| `run_campus_pu.bat doctor` | check the install **and prove it answers** |
| `run_campus_pu.bat setup` | install whatever is missing |
| `run_campus_pu.bat serve` | local HTTP API on `127.0.0.1:8077` |
| `run_campus_pu.bat test` | run the test suite (1067 tests) |
| `run_campus_pu.bat eval` | run the 160-question benchmark |

The launcher builds the index if it is missing. First run takes a few
minutes; after that it starts in seconds.

### On any computer

The bundle is written to run on a laptop it has never seen. It needs
Python 3.9 or newer, 4 GB of memory (8 GB is comfortable), about 2 GB of
disk, and a network connection **once**, for the packages and the model.
After that it is entirely offline.

Nothing in the project names a particular computer: the launcher finds a
Python the ordinary way, and the index names its documents relative to
the project (`corpus/web/about.html`), so a copy of the folder on
another machine produces exactly the same document ids. The one thing
that does not travel is `data/` — the student accounts and their
encrypted SIMS passwords — and it is created fresh on each machine.

`diagnostics/verify_portable.py` proves it: it unpacks the bundle into
a folder called *"Student Laptop"* on an unrelated path and checks that
the index names no absolute path, that a rebuild there produces the same
document ids, that neither launcher mentions a particular computer, and
that the service starts on that path and answers a real question.

If the local model is not running, the interface says **"fallback mode"**
in the corner rather than pretending. In that mode the assistant can
only quote the corpus -- it cannot hallucinate, because copying is the
only thing it knows how to do -- but it is not the same product, and you
are told which one you are talking to.

---

## Your own record

The corpus is public, so anybody may ask a university question from
the command line without an account. The **page** asks you to sign in
before it will answer, because the page is also where *your own* record
lives: the sign-in card stands where the composer would be, and the
composer appears when there is an account.

Click **Sign in** in the top bar. Signing up asks for your name, your
email, a password of your own choosing, and — if you have one — your
**SIMS username and password**. They are stored encrypted on this
machine and are never sent back to you.

After that the assistant answers for you as well as about you:

```
you> How much have I missed so far?

  Your attendance is 87 percent, with 4 classes missed. [P1]
```

`[P1]` points at your record. The university's own answers still come
with their own citations, `[S1]`, `[S2]`, and the two are drawn
differently so you can tell them apart.

### The class links

A teacher who posts the sheet of a class, or the meeting of a class, or
the Zoom room of a class, in a message on your linked phone -- PUPA
finds the link, tells you it has arrived, and keeps it. The
notification opens the link when you click it, and afterwards you can
simply ask:

```
you> what was the meet link for today's class?
```

**PUPA wears what the day is.** A knitted sweater in the cold, a
raincoat in the monsoon, a nightcap in the small hours. And when you
pick her up she behaves like a cat being carried: she hangs from your
hand, wriggles, leans with the movement, and shakes herself off when
you put her down.

### When the university has not published it

A question about **this** university that the university's own documents
do not answer is looked up on the open web, and the answer says which
page it came from and gives the address. A question about another
university, or about the world in general, is not answered at all.

The page is kept. The next time the same question comes, PUPA reads the
same page again instead of searching a second time, and she tells you the
page was read before. `what did you look up` lists them all:

```
you> what did you look up?

  I looked up 2 page(s) on the web for this account:

  - **what is the scholarship application deadline for CSE322?** --
    Scholarship notice -- [open the page](https://pu.edu.bd/scholarship)
    -- read on 2026-11-30
```

From the same panel you can connect:

| | |
|---|---|
| **SIMS** | your attendance, results, schedule, fees and exam record |
| **Google Classroom** | your courses and their coursework — **your Google address and your Google password**, and nothing else |
| **Google Calendar** | your timetable, and a new Meet link on request |
| **Zoom** | your meetings, and the ability to create one (your own access token) |
| **WhatsApp** | share an answer into a group — this one works with **no configuration at all** |

**Meet** and **Zoom** also open as one click from the panel, and a
meeting can be created and put on your calendar with its Meet link.

Three rules hold underneath all of it:

* your credentials are yours, encrypted, and never sent back;
* no part of this program can return another student's record — there
  is no URL that takes a student id;
* a university question never reads your account. "What is the
  attendance *policy*?" is answered from the corpus and never touches
  SIMS.

**Google is read in a browser.** Google's Classroom and Calendar draw
themselves with JavaScript, so the assistant reads them the way you
read them: in Chrome, with your own session, once the page has drawn
itself. That is why your coursework, your due dates and your calendar
appear without any Cloud project or OAuth key.

**Google asks for the password again every so often.** The session it
hands out is a session, and Google checks it. The assistant answers
that by itself — the password is kept encrypted beside the session —
so you are not sent to the panel every few weeks. If you would rather
do it yourself, the Google card has a **Sign in again** button and a
password box: press the button and a browser window opens with
Google's own form in it, or leave the box empty and the assistant signs
in with the password it kept.

**What is kept can be taken away.** The account panel has a section,
*What is stored on this machine*: the accounts you have attached, the
copies of the documents that have been made, and the facts she has
learned about you. Each one can be detached, removed or forgotten on its
own, and the copies can be cleared at once.

**The files that arrive on your phone are read.** A notice that arrives
as a PDF, a marks sheet that arrives as a spreadsheet and a noticeboard
that arrives as a photograph are read with the corpus's own readers — so
**a picture is read by OCR** — and saved as your own material under the
file's own name. They can then be answered from, cited by name, and
removed again like anything else you supplied.

---

## Teaching it

**It is not trained. You give it documents.**

```bat
run_campus_pu.bat add "CSE322-outline.docx" --source "the department's file"
run_campus_pu.bat correct "What is the CSE laboratory registration code?" --answer "The code is CSE-LAB-441." --source "the notice on the lab door"
run_campus_pu.bat question "When does the library close on Friday?" --answer "At 8pm."
run_campus_pu.bat teach
```

In the browser there are three doors, all in the top bar:

- **"Teach it"** — hand it a file, or paste the material into the page. A
  PDF, an Excel sheet, a Word document, a CSV, a PNG, a JPG: drop it on the
  box and the assistant reads it and cites it afterwards. A picture is read
  by a small model that can see, so a photograph of a notice becomes a
  document.
- **"That's wrong"** — under any answer, for when the answer itself is
  wrong. The correction is saved with the question it answers.
- **"What I taught it"** — the list, with the provenance and the date of
  everything on it.

Anything you supply is labelled `supplied` or `student correction` --
never `official` -- and the citation says so. A file the assistant
cannot read is refused with a message, not quietly ignored.

After anything is taught, the index is rebuilt in the background. That
takes about seven seconds, so the next question can reach it.

The full answer, including when fine-tuning *would* be right, is in
`docs/TEACHING_CAMPUS_PU.md`.

---

## What you need

| | |
|---|---|
| Python | 3.11 or newer |
| Gemini API key | free, from [aistudio.google.com/apikey](https://aistudio.google.com/apikey) — optional, and pasted into the panel rather than installed |
| RAM | 4 GB is enough |
| Disk | ~200 MB for the embedding model and the corpus |

The launcher creates a local `.venv` and installs the Python
dependencies itself if they are missing.

---

## Using it from a terminal instead

```bat
set PYTHONPATH=.
python -m campus_pu web
python -m campus_pu chat
python -m campus_pu ask "Who is the chairman of the CSE department?"
python -m campus_pu search "library fine" --explain
python -m campus_pu doctor
python -m campus_pu serve --port 8077
```

Every setting is an environment variable, e.g. `CAMPUS_PU_LLM_MODEL`,
`CAMPUS_PU_TOP_K_FINAL`, `CAMPUS_PU_REFUSE_THRESHOLD`.

---

## The HTTP API

```bat
run_campus_pu.bat serve
```

```bat
curl -X POST http://127.0.0.1:8077/ask ^
  -H "Content-Type: application/json" ^
  -d "{\"question\": \"What is the library fine for a late book?\"}"
```

`GET /health` · `GET /corpus` · `GET /search?q=...` · `POST /ask`

---

## The corpus

84 documents: pages of the public university website, fetched and stored
with their URL and retrieval time, so a citation can name its source.
`index/` (490 chunks) is what the program reads; `corpus/` holds the
pages it was built from. `python -m campus_pu ingest` rebuilds it.

The corpus is a crawl of the *English* site. The Bangla content in it is
the notice titles on two pages, so a Bangla question about admission
requirements is refused — correctly, because the corpus states those
requirements in English only.

Pages saved under several addresses are indexed once, with the other
addresses kept on the citation, so the retriever does not return ten
copies of the same passage.

---

## If something is wrong

`run_campus_pu.bat doctor` checks the interpreter, the index and the model
key, then **asks a real question** and shows the answer. A health check that
does not generate anything only proves the process is alive.

Full detail — how it is built, what was measured, and what broke along
the way — is in `docs/BUILD_REPORT.md`.
