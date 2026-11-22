# Teaching CAMPUS.PU

*How to train it, how to make it learn, and how to feed it your own
material — answered honestly.*

---

## 1. The short answer

**CAMPUS.PU is not trained. You give it documents.**

That is not a dodge, and it is not a consolation prize. It is the whole
design. The knowledge lives in a corpus that is *read* when a question is
asked, not memorised into a model's weights. A document you add can be
cited, quoted, dated, corrected and removed again. A fact memorised into
weights can do none of those things.

So when the question is "how do I train it", the answer is:

```bash
campus-pu add lecture-notes.pdf --source "CSE 322, week 3"
```

That is the training. The document is copied into the corpus with its
provenance, the index is rebuilt, and from the next question onwards the
assistant can find it, quote it and point at where it came from.

Everything below is that one idea, worked through.

---

## 2. Why not fine-tune the weights

The proposal's §3 commits to **Reading B — retrieval** rather than
**Reading A — memorisation**. The reason is that the four things this
system promises depend on it:

| The promise | Retrieval (Reading B) | Fine-tuning (Reading A) |
|---|---|---|
| *Every answer cites a source* | The answer is built from retrieved passages, so the citation is the evidence. | The model has memorised a fact; it can cite a document that does not contain it, and nothing in training detects that. |
| *Wrong answers can be corrected* | Remove or replace the document; the index rebuilds and the wrong answer disappears. | You cannot un-train a fact. You need more data, more epochs and a fresh evaluation to push it down. |
| *The corpus can be updated on the day it changes* | The tuition fee page changes; re-index and the answer changes. | The old fee is in the weights. It keeps coming back. |
| *It can be evaluated* | Retrieval recall, citation accuracy and refusal rate are all measurable against a corpus. | You can measure it, but only by running the whole model, and the corpus stops being the thing under test. |

There is also a practical constraint that settles it: **a 1B model
fine-tuned on a campus corpus cannot cite a passage it was trained on.**
Training flattens a document into parameters. The document — its page,
its section, its heading, its wording — is gone. The model can say
"the tuition fee is 4,700 taka per credit" and be right, and be unable
to say *where* it knows that. The whole point of this project is the
"where".

### 2.1 When fine-tuning *would* be the right answer

The rule is not "never fine-tune". It is: **fine-tune the behaviour, not
the facts.**

Fine-tuning is the right tool when the corpus is stable, the task is
fixed, and the *form* of the answer is what needs teaching — for example:

* the house style of a formal university answer ("in formal administrative
  English, with a single closing sentence");
* a classification head: "is this question about admission, fees,
  examination or facilities?";
* a question-type router: "is this answerable from the corpus at all?",
  trained on the 40 unanswerable questions in the benchmark.

The recipe for that branch, when it is wanted:

1. **Keep the corpus as the source of facts.** Fine-tune only the
   behaviour on top of it. Retrieval first, then the tuned model.
2. **Build the training set from the benchmark**, which already exists:
   120 answerable questions with their evidence spans, 40 unanswerable
   ones. Label the *behaviour* on them (answerable / not, category,
   expected refusal), not the answers themselves.
3. **Quantised LoRA on the same model you ship** (`gemma3:1b` for the
   8 GB tier, a 3–4B model for a 16 GB machine). Full fine-tuning a 1B
   model on a laptop is not worth the thermal throttling.
4. **Hold out the benchmark.** Never train and evaluate on the same
   160 questions. Split them, or the number measures memorisation.
5. **Keep the refusal gate outside the model.** The gate is code and it
   is what makes the system safe to point at a university. A fine-tuned
   model that learns to answer more often has made the system worse.
6. **Re-run the same evaluation** and report it beside the current
   numbers. If fine-tuning moves citation accuracy *down*, the honest
   conclusion is that it did not help.

None of this is built. It is written down because the proposal's §7
promises it, and because a section that promises something must say what
is not there.

---

## 3. What "self-learning" means here

Not weight updates. **Learned corrections.**

The loop, which is implemented and tested end to end:

```
   student asks a question
            |
            v
   the assistant answers, and cites its sources
            |
            v
   the student says "that's wrong"  (in the browser, or `campus-pu correct`)
            |
            v
   the student supplies the right answer and where it came from
            |
            v
   the correction is written as a document, labelled "student correction"
            |
            v
   the index is rebuilt (in the background, in the service)
            |
            v
   the next question about that topic reaches the correction
```

Two properties make this worth having, and both are tested:

1. **The correction has to become retrievable.** A correction the
   assistant cannot find is a notepad, not a learning loop. Verified by
   `tests/test_knowledge.py::test_the_correction_becomes_retrievable` and
   end to end by `diagnostics/verify_teach_loop.py`.

2. **The correction must stay labelled as the student's.** A system that
   turns a student's guess into an official fact has thrown away the one
   property that makes its citations worth reading. Verified by
   `tests/test_knowledge.py::test_the_citation_says_where_the_answer_came_from`.

### 3.1 It never becomes official by accident

The authority of a document is carried through to the chunk, into the
citation, and into the browser interface:

| Material | Authority shown | Never shown as |
|---|---|---|
| A page from `presidency.edu.bd` | `official` | — |
| A document the student supplied | `supplied` | `official` |
| A correction the student supplied | `student correction` | `official` |
| The signed-in student's own live record | `personal` | `official` |

In the browser, a citation from material that is not official is drawn
with a dashed border, and the "What I taught it" drawer lists everything
with its provenance and the date it was supplied.

**Your own record is a fourth kind, and it is not taught at all.** The
attendance figure the assistant quotes when you sign in is read live from
your SIMS account at the moment you ask, and it carries the authority
`personal` — it is neither official nor supplied, and it is not in the
corpus and not in the index. It is also the only kind of source that
cannot be seen by anybody else: it is read with your own credentials,
through your own signed-in session, and no part of this program can
return it for a different student. It is described in the README under
*Your account, and your own record*.

---

## 4. Feeding it your own material

Three doors, for three different things — and all three are in the browser's
top bar as well as on the command line.

### 4.0 The browser: "Teach it"

The top bar of the chat page has a **"Teach it"** button. It opens a panel
with two ways in — **a file**, and **pasted text** — and the two fields
that go with either of them: what it is, and where it came from.

**A file.** Drop it on the box, or press *Choose a file*. PDF, Excel
(`.xlsx`), Word, CSV, Markdown, text, PNG, JPG. The file is read, its
provenance recorded, and it becomes a document the assistant can read and
cite from the next question onwards. A **picture** is read by a small
model that can see (`moondream`), and what was read out of it is what
gets indexed — the picture itself is kept beside it for the record, and
the citation points at the reading, because a picture has no text in it
to cite.

A small model reads the *shape* of the writing, so it gets most of a
notice right and not every character of a registration code: in the
measurements, "CSE322 laboratory registration code is CSE-LAB-441" came
back as "CSSE-232 Laboratory Registration Code is CSSE-Lab-41". The
document names the model that read it, so nothing is passed off as
exact. **For a string that has to be right, type it** — the pasted-text
door is two fields away. The picture door earns its place for the things
a student cannot retype: a notice on a door, a photograph of a
schedule, a screenshot of a form.

**Pasted text.** Paste the notice, the lecture notes, the table of course
codes, whatever you have.

The panel says what it is doing in plain words, and points at the other two
doors, because "how do I teach it?" should not need a search. The same
door is available over HTTP:

```bash
curl -X POST http://127.0.0.1:8077/knowledge \
     -H "Content-Type: application/json" \
     -d '{"text": "The CSE322 presentation is on 9 March in Room 301.",
          "title": "CSE322 presentation schedule",
          "source": "the department notice"}'

curl -X POST http://127.0.0.1:8077/knowledge/upload \
     -F "file=@CSE322-outline.pdf" \
     -F "title=CSE 322 outline" \
     -F "source=the department's own file"
```

A file the assistant cannot read is **refused by name**, with the way
out: an old-style `.xls` is a different format from `.xlsx` and needs a
library that is not installed, so it is told to save it as `.xlsx`
instead of being quietly accepted and then never indexed.

**After anything is taught the index is rebuilt.** It used to take four
minutes, which meant a student who taught the assistant something and then
asked about it was told the corpus did not know — the rebuild had not
finished. The embeddings of the passages that have not changed are now kept
on disk, so only the new passage is computed and a rebuild takes about
**seven seconds**. The panel says "the index is being rebuilt" so the wait
is visible rather than mysterious.

### 4.1 A document

A lecture note, a prospectus, a handbook, a screenshot of a notice, a
table of course codes.

```bash
campus-pu add "CSE322-outline.docx" --title "CSE 322 outline" --source "the department's own file"
```

Formats read: **PDF, Word (.docx), Excel (.xlsx), Markdown, text, HTML,
CSV, PNG, JPG**. The Word and CSV readers use only the standard library —
a `.docx` is a zip of XML and a `.csv` is text — so nothing extra has to
be installed for the assistant to read what you hand it. A spreadsheet
needs `openpyxl`, a browser upload needs `python-multipart`, and a
picture needs a model that can see.

A file the index cannot read is **refused with a message that says so**,
not copied in and quietly ignored. (That was a bug: the `add` command
promised Word and spreadsheet files, accepted them, and the index never
mentioned them again. There was no way to tell that apart from a
document that had been read and found empty.) The same is true of the
browser: a `.doc` comes back with the list of what is read, and an
old-style `.xls` is told to save itself as `.xlsx`.

### 4.2 A correction

The answer it got wrong.

```bash
campus-pu correct "What is the CSE laboratory registration code?" \
    --answer "The code is CSE-LAB-441." \
    --source "the notice on the laboratory door"
```

or, from the browser: the **"That's wrong"** button under any answer,
which opens a small form for the right answer and its source.

### 4.3 A question and its answer

A pair you wrote by hand, for a question you know the assistant will be
asked.

```bash
campus-pu question "When does the library close on Friday?" --answer "At 8pm."
```

### 4.4 Seeing what you have taught it

```bash
campus-pu teach
```

or the **"What I taught it"** button in the browser's top bar, which lists
every item with its kind, authority, source, who supplied it and when.

---

## 5. Why the correction document is shaped the way it is

This is a small thing that took a long time to get right, and it is worth
recording because it looks like a formatting choice and is not.

A correction is written as **one section, with the answer first**:

```markdown
# The correct answer

The CSE laboratory registration code is CSE-LAB-441.

**The question this corrects:** What is the CSE laboratory registration code?

**Where the correct answer comes from:** the notice on the laboratory door

**Provenance:** Recorded by Soron on 2026-11-15. This is a correction
supplied by a student, not an official document.
```

Two reasons, and both are about the answerer rather than the file:

**The answer comes first because the answerer quotes the sentence that
best matches the question.** A sentence that restates the question matches
it *perfectly* — every content word, no better candidate anywhere in the
passage. If the question came first in the document, the assistant would
quote the student's own question back at them. The question still goes in
the document, because the retriever needs it there to find the correction
at all; it simply does not come first.

**It is one section rather than several because the chunker files a
chunk under the section it came from.** A correction split into "The
question" / "The correct answer" / "The source" sections would produce
three chunks, and the chunk holding the answer would be filed under
"The correct answer" while the chunk holding the question sat beside it
competing for the same query.

---

## 6. Does it work?

`diagnostics/verify_teach_loop.py` runs the whole loop against a copy of
the real corpus and checks eleven things. The run that accompanied this
document:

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

Note the third-from-last check. **Teaching the assistant one thing must
not teach it everything.** A question nobody has supplied an answer for
is still refused.

---

## 7. What teaching does not fix

Honesty about the limits, because a student will otherwise spend a week
teaching a system to do something it cannot do.

* **Teaching cannot create a fact you do not have.** The loop makes
  supplied material reachable. It does not verify it.
* **The first re-index is not instant.** The service rebuilds the index
  in the background; a question asked in the second immediately after the
  correction may not see it yet. The next one will.
* **The retrieval still has to find it.** A correction whose wording has
  nothing in common with the question will sit in the index unseen. Write
  the correction using the words a student would actually use.
* **Material you never supply stays missing.** The corpus is still
  mostly web pages. The academic calendar, the course outlines and the
  examination regulations are still not PDFs.
* **It does not fix the corpus.** The corpus is still 86 documents of
  website. See `docs/BUILD_REPORT.md` §2 and §7.

---

## 8. Commands, in one place

| Command | What it does |
|---|---|
| `campus-pu add <file> --source "..."` | Teach it a document |
| `campus-pu correct "<question>" --answer "..." --source "..."` | Teach it an answer it got wrong |
| `campus-pu question "<question>" --answer "..."` | Teach it a hand-written question and answer |
| `campus-pu teach` | List everything you have taught it |
| `campus-pu ingest` | Rebuild the index by hand |
| `campus-pu status` | What is installed and indexed |
| `campus-pu doctor` | Check the environment and prove it answers |

In the browser: **"That's wrong"** under any answer, and **"What I taught
it"** in the top bar.
