# CAMPUS.PU — quick start

A local, offline assistant for the Department of CSE, Presidency
University. It retrieves from a curated corpus of official university
pages, answers with a citation to the source, and **refuses when the
corpus does not contain the answer** rather than inventing one.

Everything runs on your own machine. No cloud inference, no API key, no
account. The only thing that leaves the machine is the one-time download
of the embedding model and the Ollama model weights.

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
| `run_campus_pu.bat test` | run the test suite (304 tests) |
| `run_campus_pu.bat eval` | run the 160-question benchmark |

The launcher starts Ollama, pulls the model if it is missing, and builds
the index if it is missing. First run takes a few minutes; after that it
starts in seconds.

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

The corpus is public, so anybody can ask a university question without
an account. **Your own** record needs one.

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

From the same panel you can connect:

| | |
|---|---|
| **SIMS** | your attendance, results, schedule, fees and exam record |
| **Google Classroom** | your courses and their coursework (your own Google Cloud client id and secret) |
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
| Ollama | [ollama.com/download](https://ollama.com/download) — or `winget install --id Ollama.Ollama -e` |
| Model | `gemma3:1b` (~800 MB, pulled automatically on first run) |
| RAM | 8 GB is enough; the model is 1B and runs on CPU |
| Disk | ~1.5 GB for the model, the embedding model and the corpus |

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

`run_campus_pu.bat doctor` checks the interpreter, the index, the Ollama
server and the model, then **asks a real question** and shows the
answer. A health check that does not generate anything only proves the
process is alive.

Full detail — how it is built, what was measured, and what broke along
the way — is in `docs/BUILD_REPORT.md`.
