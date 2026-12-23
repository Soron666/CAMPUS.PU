# Fixes (24-25 Nov 2026)

## Your phone, linked by a QR code

There was no way to read a personal WhatsApp account. Meta's Cloud API is
for businesses and cannot see one, so the only door was a business
account and a webhook, which is a lot of work for a student who wants
their own groups read.

The phone is now linked the way WhatsApp Web links it: a QR code the
student scans, and a session that follows.

**What was built**

* `campus_pu/whatsapp_bridge/bridge.js` — a small Node program that
  speaks WhatsApp's own protocol (Baileys), draws the QR code as a PNG
  and writes the messages it receives to a file. It listens on the
  loopback interface only and answers only to a token the Python side
  keeps to itself. It never sends anything.
* `campus_pu/integrations/whatsapp_link.py` — the Python side: it starts
  and stops the bridge, reads the QR code and the state, and keeps the
  token encrypted with the project's master key.
* `GET/POST/DELETE /api/whatsapp/link` — the three calls the interface
  makes. All three are behind the sign-in, because the QR code *is* the
  student's WhatsApp identity on this machine.
* A **Your phone** card in the account panel, with the code, the state,
  the groups and an **Unlink** button.
* The messages are kept with the account, in the same record the webhook
  deliveries go into, so the answering path reads one place whichever
  door they came through.

**Two things worth saying plainly**

* The Baileys version is **7.0.0-rc14**, not the 6.7.x line. npm warns
  that 6.7.9 has a zero-day that allows messages to be spoofed, and a
  feature whose whole job is to read messages cannot be built on it. The
  6.x line also pulls its crypto from a GitHub tarball, which is not
  reachable from every network; the 7.0 line takes it from the registry.
* The link is **one-way**. Reading a group and posting into one are
  still separate doors, and linking the phone does not give the
  assistant the ability to post.

## A Bangla question was refused three times out of four

Asked in Bangla, *"মেডিকেল সেন্টারের জরুরি নম্বর কত?"* — "what is the
medical centre's emergency number" — the assistant refused. Asked in
English, the same question was answered with the number.

**Two separate causes, and both of them were wrong.**

* **A question word was counted as a subject word.** "কত" means "how
  much", and no document says "how much". The English side never holds a
  question to its question words — the stopword list takes "what" and
  "how" out of the content before the gate sees it — but the Bangla
  side did, so every Bangla question ending in "how much" was a
  question the corpus could never satisfy. The rule is now written down
  once (`bilingual.is_question_word`) and both languages are held to it.
* **The glossary was missing the words.** "মেডিকেল", "সেন্টার" and
  "জরুরি" were not in it, so the question could only be read by asking
  the model — and the model's answer changed from one call to the
  next. Three times out of four the reading it produced was too thin
  to reach the passage, and the question was refused.

**The fix, and the rule behind it.** The common words are in the
glossary now, so that question is read **offline**: the glossary covers
it completely (1.0), the model is not asked at all, and the answer is
the same every time. The words added are the ones a student reaches for
when something has happened — medical, centre, emergency, contact,
hospital, doctor, health, address, email — because

> **The glossary is the reliable layer.** A word it does not know is a
> word the model has to be asked about, and the model's answer changes
> from one call to the next. A question that can be read offline is a
> question that is answered the same way twice.

## A refusal in Bangla was a refusal in English

A student who asked in Bangla and was refused was told so in English.
The refusal is the answer they get when the corpus is silent, so it has
to be an answer in their language too. There are Bangla refusals now —
for the corpus, for the student's own record, and for the signed-out
case — and a model that declines a Bangla question in English is
replaced by the Bangla text, with what the model said kept as a
warning so nothing is thrown away.

## The phone scanned the code and it still said "failed"

The phone showed the code, said it was loading, and then failed — every
time, in every language, for as long as the feature was there.

**It was never the phone.** The log shows the whole thing working:

```
the phone is paired as 8801783945308:36@s.whatsapp.net
reconnecting: Stream Errored (restart required)
the phone is paired as 8801783945308:36@s.whatsapp.net
connected
```

WhatsApp handed over the device, the client signed for it, and then
WhatsApp asked for a **restart (code 515)** — which is the ordinary way
a WhatsApp link finishes, not a failure. The phone, meanwhile, was
waiting for the link to complete and never heard it had.

**What was wrong was ours, and it was one line.** The close handler
cleared the saved session whenever the socket closed before it had
*opened*. But a socket that has just been paired never opens: WhatsApp
asks for the restart first. So the handler read "not yet connected" as
"not paired" and **deleted the session it had just been given**, the
new socket woke up as a stranger, said "not logged in", and asked for a
new code — so a link that had actually succeeded was reported to the
student as a failure, and to the phone as a failure too.

* **The rule: a session that holds an identity is a good session, and a
  connection that dropped is no reason to throw it away.** The decision
  is written down once (`sessionDecision` in
  `campus_pu/whatsapp_bridge/link_state.js`) and it knows three cases:
  the phone unlinked this device (401) → the session goes; the phone is
  paired → the session stays; nothing was ever paired → the session was
  refused, and it goes. It is checked by
  `tests/bridge_link_state.test.mjs`.

Two more things came out of the same hunt:

* **The session is written before anything else happens, and the write
  is awaited.** A new socket waits for the write, because the identity
  has to be on disk before the new socket goes looking for it.
* **The bridge now keeps a log** (`whatsapp/bridge.log`) instead of
  throwing its output away. A pairing that failed used to look exactly
  like a pairing that had not been attempted: the panel could say "the
  link is being made again" and nothing could say why. The log is
  written in plain words as well as the library's own chatter, and the
  whole protocol conversation can be turned on with
  `CAMPUS_PU_BRIDGE_DEBUG=1` for the times it is still not obvious.

**Verified live.** The phone paired, the service was restarted, and the
bridge came back **"connected"** — the same phone, with no new code to
scan. The student scans once, not once a day.

## The QR code never appeared, and the panel could not say why
Linking the phone worked exactly once and then stopped working for good.
The panel said **"the link to your phone is being made again"** and no
code ever came, and the student had no way out of it but to give up on
the feature.

**What was wrong.** Baileys hands the reason for a disconnect over as an
*object* — `{ statusCode, payload }` — and the bridge took it for a
string. Two things went wrong at once:

* `String(reason)` gave **"[object Object]"**, so the only thing the
  student was told was the word "Object";
* comparing that object with `DisconnectReason.loggedOut` was **never
  true**, so the one branch that has to clear a dead session never ran.

A session WhatsApp had refused therefore stayed on disk for ever. Every
later attempt loaded it, was refused again, and said the same thing.
The bridge was not failing; it was failing in a way it could not report
and could not recover from.

**Three fixes, and one rule.**

* The reason is read as a **number** (`disconnectInfo` in
  `campus_pu/whatsapp_bridge/link_state.js`), and the message is taken
  out of the payload where Baileys puts it.
* A session that is refused is **cleared**, and a fresh pairing is
  started — so the student gets a new code to scan rather than a dead
  end. The same is true when the phone unlinks the device.
* Baileys **does not reconnect by itself**: when the socket closes, the
  caller is expected to build a new one. The bridge now does, with a
  brake (five attempts) so that a network that is down does not spin it.

* **The rule: a bridge that cannot get out of a bad state must not
  leave the student in it.** The interface is allowed to say "the link is
  being made again" for a moment, but not for ever, and never without
  saying *why* in words a student can read.

The reasoning is checked by `tests/bridge_link_state.test.mjs` — in
JavaScript, because that is where the bug was, and because a Python test
could not have caught it. It runs as part of the suite
(`tests/test_whatsapp_link.py`), and it needs neither Node's packages
nor a phone.

## The JSON API could not speak the answer

The streaming endpoint the browser uses has always carried the speech
text. The plain `POST /ask` did not, so a client of the JSON API had to
take the answer apart itself to speak it — and the rule for what is
worth saying out loud was then in two places instead of one. `AskResponse`
carries `speech` now, from the same `Answer.to_dict()` the stream uses.

## A question in Bangla is a question asked in English

Half the students ask in Bangla, and the corpus is in English. The
question was read in English only, so it was refused, and the student
was told to contact the Controller's Office.

The question is now read in two languages at once.

* `campus_pu/bilingual.py` — a curated glossary of the terms a
  university student asks about, keyed on the Bangla word. It is offline
  and free, and it covers the closed set of terms that matter.
* The **retrieval** searches with the English reading of the question.
  The **gate** judges the Bangla words, and a passage covers a Bangla
  word by saying it in English: "পরীক্ষা" is covered by a passage that
  says "exam", and a passage that says "exam" does **not** cover "ফি"
  unless it says fee too.
* The **model** is asked for a word-by-word gloss, and only for the
  words the glossary cannot read. A gloss and not a translation,
  because the gate needs to know which English word stands for which
  Bangla word.

**The trap that was avoided.** The word "কত" means "how many", and it
is not a topic word. Letting the phrase trigger "how many classes"
match on its own word made every Bangla question that asked "how much"
a question about attendance — and a question about attendance is
answered from the student's own record, so a public question about the
exam fee was answered with "sign in to ask about your own record".

The rule now is the accurate one: a subject that exists only for one
student is the student's, and a subject the university publishes is the
university's.

## A misspelling is a misspelling, not a different question

The gate already forgave a word spelled differently from the document —
"medical centre" against "Medical Center". But the *search* gave the
misspelled word a score of zero, so the passage was never found in the
first place. "couse" found nothing; "course" found the courses.

`campus_pu/spelling.py` repairs the word from the corpus's own
vocabulary, and the repair is added to the *search* only. The gate still
judges the words the student wrote.

Three rules keep it from becoming a guessing machine:

* only a word the index has **never seen** is touched;
* the candidate must be at most two letters away and **clearly** the
  commonest one — five times the runner-up — or the word is left alone;
* a **stop word is never repaired**. "which" is absent from the index
  only because the index drops stop words, and repairing it turned a
  question about a credit distribution into a question about a "while"
  distribution.

Measured on the 160-question benchmark: 112 of the 120 answerable
questions pass the gate (up from 111), 18 of the 40 unanswerable ones
reach the model (unchanged), and the expected document is in the top six
for 111 of 120 (unchanged).

## A quoted row has to say that it is not the student's

The EEE lab routine is not the routine of a CSE student. The cross-check
knew that — the register says so, and the passage says so — but the
answer did not.

When the model declines, the row out of the student's own document is
quoted instead of a refusal. That row was the EEE311 row, with its time
and its room, and nothing in it said that it belonged to somebody else.
A student reading it would have taken it as their own exam.

The quoted row now carries the warning, and it names the register it
does not match:

```
Note: the courses in "LAB Exam routine" are not on your register
(your register lists CSE401, CSE402, CSE403, CSE437, CSE471, CSE491),
so that row is not yours.
```

Two other things were fixed in the same place.

**The document has to hold the question.** A row that carries one word
of the question is not an answer to it. The LAB routine carries
"examination" in its title, and a question about the exam fee was
answered with the LAB routine's title. The document now has to cover
the question before any of its rows can be quoted.

**A model that fails is not the student's fault.** The free tier runs
out, and the answer was an empty screen while the student's own record
sat there holding the answer. The record is now quoted when the backend
fails.

**The passages are one line per row.** A model handed
"SL: 2; Date: 19 January 27 Tuesday; Course Code: EEE311; ..." copies
it out, and a student reading the copy learns nothing they could not
have read off the page themselves. The rows are now
"EEE311, section 16, 2:15 PM - 3:45 PM, Room 404" — evidence the model
has to turn into an answer.

## The table in the routine PDF is read as a table
A PDF was read as prose and nothing else: `pdfplumber`'s
`extract_text()`. For a page of text that is right. For the **LAB FINAL
Examination Schedule** it produced this:

```
1 CSE207 15 8:00 AM 31 510 rakibuddin
9:30 AM
2 EEE311 15 30 513 sharminakter
```

The time on the second line belongs to the *second* course, and there
is no way to tell that from the text alone -- so "when is my EEE311 lab
exam?" could not be answered from it, and the answerer was right to
refuse. The rows were never rows. They were a grid with merged cells,
read as a sentence.

The loader now asks for the table as well as the text
(`campus_pu/corpus/loaders.py`):

* **the merged cells are resolved.** A column that spans two rows
  carries its text once, in the middle of the span, and the row
  underneath has nothing in it. The merged cell is carried down over
  the rows it spans.
* **two shapes of merged cell are told apart.** A column of values (one
  per row) and a value that wrapped (one for the whole span) look
  identical in the grid. They are told apart by their shape: the lines
  of a column of values have the same shape, and the lines of a wrapped
  value do not. "8:00 AM / 9:30 AM" over two rows is two times; "27
  November 26 / Friday" down the side of the table is one date.
* **each row keeps its column names.** The result is a row a question
  can match:

  ```
  SL: 1; Date: 19 January 27 Tuesday; Course Code: EEE311;
  Section: 16; Time: 2:15 PM - 3:45 PM; Total Students: 27;
  Room: 404; Course Teacher: rakibuddin
  ```

  Two courses ran in one slot -- three courses, in three rooms, between
  2:15 and 3:45 -- so the slot is written as a range on every row it
  covers.
* **the table is taken out of the prose.** Read as text, the columns do
  not line up, and a copy of that in the index competes with the rows
  that are right. The prose keeps the heading.

The rows of one table share a section, so a citation names the table.

## A question that names your own document is not refused
"my lab exam routine" and "what does the LAB exam routine say?" were
refused, although the routine was in the index and the answer was in
it. Two things had to change for that, and neither of them is about
the model.

**The name of the document was not searchable.** The index holds the
words of the *text* of each passage. The words that named the document
-- "LAB Exam routine" -- were in its title, which the index did not
carry, so a question that used the name matched the heading of the
page and nothing else. The rows of the table were not findable by the
only words the student had for them. The name of the student's own
document now goes into the index, and into the embedding, as well.

**The name was not evidence.** The coverage gate compares the
question's words with the *passage's* words, and the rows of the routine
do not say "lab" and "exam" in every row -- they say "Course Code",
"Time" and "Room". The name of the student's own document now counts
-- but only when the question is a **reference to it**, which is
decided by whether the name carries most of the question's meaning:

| Question | The name carries | Gate |
|---|---|---|
| my lab exam routine | 3 of 3 words | passes |
| when is my EEE311 lab exam? | 2 of 3 words | passes |
| what is the exam centre for the CSE semester final? | 1 of 5 words | refused |

The last row is the one that matters: a document called "LAB Exam
routine" does not answer a question about the exam centre, and a name
that shares one topic word with the question must not carry it past
the gate. The name of an **official** document is never counted -- it
is a label the corpus chose, not the way the student refers to
anything.

Measured on the 160-question benchmark, on the official corpus a fresh
install has, through the real gate:

| Rule | the expected document in the top 5 / top 6 | answerable passing the gate | unanswerable reaching the model |
|---|---|---|---|
| before | 101 / 120 and 106 / 120 | 111 / 120 | 14 / 40 |
| after | 101 / 120 and 106 / 120 | 111 / 120 | 14 / 40 |

**The same numbers on both sides.** The change costs the shipped
system nothing: the name is only counted, and only searched for, in the
student's own material, and a fresh install has none. It unblocks the
questions about the documents the student has uploaded, and that is
where the difference shows.

What it looks like now, in the browser, signed in:

> **when is my EEE311 lab exam?**
>
> | SL | Date | Course Code | Section | Time | Total Students | Room | Course Teacher |
> | --- | --- | --- | --- | --- | --- | --- | --- |
> | 2 | 19 January 27 Tuesday | EEE311 | 15 | 9:30 AM | 30 | 513 | sharminakter |
> | 1 | 19 January 27 Tuesday | EEE311 | 16 | 2:15 PM - 3:45 PM | 27 | 513 | rakibuddin |

Both slots, not one -- the second was in the sixth passage, out of
reach of the five the model is shown.

## When the model declines, your own document is quoted
The model read the passage of the routine and said the sources did not
answer the question. That happens: a model asked about "my EEE311 lab
exam" is looking for a sentence, and the passage is a table of rows.

The refusal that followed was false. "I could not find that in the
Presidency University documents I have" -- but the document was in the
student's own hands, it was in the index, and the row that answers the
question was in it.

So the row is quoted instead, with the citation pointing at the
document the student uploaded, and **nothing is inferred**: the words in
the answer are the words in the file. The answer is marked as
extractive rather than as the model's, and a warning says why.

It fires only when all of these hold:

* the passage is the student's own material -- the model's judgement
  about an official document stands;
* the passage carries the words of the question, so the row being
  quoted is about what was asked and not merely nearby.

A question about the student's own record is not excluded. The record
is one source of the answer and an uploaded document is another: a
student who uploaded their own exam routine and asks "when is my EEE311
lab exam?" is asking about their own record, and the routine answers it
even when SIMS does not. When neither the record nor the document says
anything about the question, the record's own refusal stands.

Which passage is quoted depends on what was asked. A question that names
the document -- "my lab exam routine" -- is asking for the document, so
the passage with the most in it is quoted: the table of rows, not the
heading above it. A question about something inside it -- "when is my
EEE311 lab exam?" -- is answered by the row that holds EEE311, and by
nothing else.

## Connecting WhatsApp
The Cloud API adapter was in the code and the credentials were not
reachable. Both are now.

**To post an answer into a group by itself**, two values from a Meta
business account, pasted into the **WhatsApp** card in the account
panel: the **phone number id** and a **permanent access token**. The
token is encrypted on this machine and is never sent back to the
browser.

**To let messages come in**, Meta has to reach the service, and the
service listens on `127.0.0.1:8077`, which nothing outside the
machine can see. So a tunnel is needed, and two settings:

```
CAMPUS_PU_PUBLIC_URL=https://your-tunnel-address
CAMPUS_PU_WHATSAPP_VERIFY_TOKEN=the-same-string-you-give-meta
```

Then Meta's WhatsApp product → *Configuration* → *Webhooks* points at
`https://your-tunnel-address/whatsapp/webhook`, with the same verify
token, subscribed to the `messages` field. The account panel shows the
address to copy and says when the handshake token is not set yet.

Each incoming message says which business number it arrived on, and
that number is matched against the one that was connected: a message
that cannot be matched belongs to nobody and is shown to nobody, rather
than shown to the wrong student.

**Sharing without any of this** -- the `wa.me` link -- still needs no
configuration, which is why it is the one the interface offers first.

## The server stops when the window stops
A leftover service keeps port 8077, and the next launch then finds
"something is already there" -- which reads as a broken install rather
than a leftover process. Three stop paths are now handled, and they all
end in the same place: uvicorn closes the socket, the port is free
again, and the next launch starts clean.

* **Ctrl+C** in the console.
* **The console window being closed.** On Windows the system sends
  CTRL_CLOSE_EVENT to everything attached to that console, and Python
  ignores that event by default -- the process is killed without a
  chance to tidy up. It is now handled explicitly.
* **The launcher going away.** A service started detached has no console
  to close and would keep running forever, so it watches the process
  that started it.

The pid is written to `data/server.pid` while the service runs, and
`python -m campus_pu stop` ends a service that was left behind. The
doctor says whether a service is running and how to stop it.

## The key you pasted works, whatever shape it is
Google issues two shapes of API key: the older `AIza...` one and the
newer `AQ....` one. Both are accepted, and a key that arrives with the
invisible byte order mark a Windows editor adds is cleaned up instead of
being refused -- a key that looks right in the field and fails at the
far end is the worst kind of bug.

The model was the second half of the problem. The default,
`gemini-2.5-flash`, has been retired for new keys: Google answers a
request for it with *"This model is no longer available to new users"*,
and every answer failed. The provider now **tries the next model**
when a model is refused -- a 404 that says a model is retired, a 503
that says there is no capacity for it, a 429 that says the allowance is
spent -- and remembers the one that answered, so the next question does
not pay for the failed attempt again. The default is now a model a free
or new key can actually reach.

The same rules were needed in two other places: the `thinkingConfig`
field is only sent to the models that understand it (the flash-lite
models answer a request carrying it with "invalid argument"), and the
picture reader now walks the same list of models.

## The record was refused while the record held the answer
The gate that protects a personal question -- "the corpus cannot answer
how much do I owe" -- was refusing every record question, including the
ones the student's own record could answer. "What are my results" came
back as *"I could not find that in your own record"* while the results
were sitting in the record, read and stored.

The gate now refuses only when the record holds **nothing**. A record
that holds the answer is the answer.

## The index was behind the corpus
The refresh rebuilt the index when a collected page *changed*. It did not
rebuild when a page was collected for the first time, or when the
installation arrived with an index built before the collection -- so a
whole website sat in the corpus and could not be cited by a single
question.

The index is now checked against the corpus itself: a document newer
than the index makes the index stale, and the rebuild happens in the
background. The service does the same when it starts, so the first
question after a restart already has the new material.

## The model that answers is the one that is reported
When every model was refused, the **last** failure was reported -- and the
last model on the list is one only a paying key reaches. So a student whose
allowance was spent was told "this model is no longer available to new
users", and sent looking in the wrong place.

The **first** failure is reported now: it came from the model that was
asked for. A model Google has retired for this key is also remembered, so
the next question does not pay for the attempt again.

## The corpus had the answer, and the gate refused it
"What is the emergency contact number of the medical centre?" came back
as *"I could not find that in the Presidency University documents I
have."* The corpus had it: the Medical Center document, with **Emergency
Contact: 01958-657249** in the top passage.

The gate that decides whether the corpus covers a question compared the
question's words with the passage's words, exactly. The document says
"Medical **Center**"; the student writes "medical **centre**". The word
the student used was never seen, the passage was judged not to cover the
question, and the answer was refused -- for a spelling.

A word spelled differently from the document now counts as covered, as
long as it is the same word: "centre" against "center", "admission"
against "admissions". It is measured, not assumed. On the 160-question
benchmark, with the same index and the same questions:

| the coverage rule | answerable questions that pass | unanswerable questions that reach the model |
|---|---|---|
| before (exact words only) | 110 / 120 | 16 / 40 |
| after (spelling variants count) | **113 / 120** | 17 / 40 |

Three more answerable questions reach the model -- the medical centre
questions, and the CSE notices page -- and one more unanswerable
question reaches the model, where the model has to refuse it on its own
instead of the gate refusing it first. A rule that also counted the
document's *title* as evidence was measured and dropped: it answered no
extra question and let one more unanswerable question through.

## The website and the Facebook page are collected now
The capstone paper ([arXiv:2511.04172](https://arxiv.org/abs/2511.04172),
section III-A) collects the university's website and its Facebook groups
with a crawler that hashes the extracted text with SHA-256 and keeps a
new version only when the content has actually changed. CAMPUS.PU now
does the same, for the pages and the page a student chooses to watch.

**Collecting the website.** The pages are fetched, the text is read by
the same reader the corpus uses, and the SHA-256 of that text is what
decides whether anything happened:

* a page whose hash has not moved is **not** collected again — no second
  copy of the same document enters the corpus and no version is written;
* a page whose hash has moved **is** collected again, and the text it had
  before is kept as a version, so the history the paper keeps is here too.

**Collecting the Facebook page.** The posts of one page, read through the
Graph API with a page access token (`pages_read_engagement`). Each post
becomes a document of its own, with its date and its link, so a question
about what the department announced can be answered from the post and
cited back to it. Facebook's own error is passed on rather than
flattened into "something went wrong" — "no permission" and "no such
page" need different answers, and the student is the one who can act on
both.

**The records live in the student's profile.** Everything collected —
the hashes, the timestamps, the earlier versions of the text — is kept
in `accounts.db` next to the SIMS record, the coursework and the
WhatsApp messages, and it is scoped to that account like everything
else. The documents themselves go into the corpus, where they are
chunked, embedded and made citable: the corpus holds what may be
quoted, the profile holds what this student collected.

Both are connectors, so they are managed from the same panel as SIMS,
Classroom, Zoom and WhatsApp, and both are re-read on the same schedule
as the rest of the record.

## Your own record was never read -- the wrong pages, the wrong words
Three questions a student actually typed came back as *"not in the
corpus"*:

* "last semister result"
* "what are my completed cources"
* "how much is my semister fee is due"

Each one had a different cause, and none of them was the model's fault.

**The pages were never read.** The connector looks for a menu link whose
text says "result", "schedule" or "fee". This SIMS calls them
**Completed Courses**, **Registered Courses**, **Semester Statement** and
**Class Schedule** -- so none of them matched, the results and courses
pages were never fetched, and the questions fell back to the corpus. The
connector now matches on the menu words that are really there, and reads
the semester headings in the courses table as the group they are, so a
row reads "Spring-24 -- Course: CSE107; Grade: A" instead of repeating
"(Spring-24)" in every cell.

**A PDF notice was being read as the fees.** The link "BRAC Bank Payment
Information - Click for Details" matched the word "payment", and a PDF
read as a page hands back the first bytes of the file -- which is worse
than no facts at all, because it looks like the student's record. A
document is never a section now, and neither is a link out of the record
("Create My Presidency Email Account!" matched the word "account").

**"cources" is not "course".** "What are my completed cources" found no
topic, so SIMS was never asked, so the question was answered from the
university's documents -- or refused. Trigger words are now matched
loosely (one or two letters in a word of five or more; "cat" is still
not "cgpa"), and "semister" is understood too.

**The refusal pointed at the wrong office.** A question about your own
record that the record could not answer was refused with the corpus's
words: "I could not find that in the Presidency University documents I
have -- please contact the Office of the Controller of Examinations."
That is the wrong building. A personal question is now refused as "not
in your record", and the answer says which page could not be read.

**And the corpus was answering questions that are not the corpus's.**
"Fees are payable per semester" is not an answer to "how much do I
owe". A question about a subject only your own record holds -- your
results, your attendance, your dues -- is now refused when the record
holds nothing, instead of being answered from the university's
documents. The narrowing is on the subject, not on the pronoun: "what
do I need to bring to admission?" also says "I", and that one is a
public question that the corpus still answers. Signed out, the answer
is simply to sign in.

All four questions now answer from the record:

| Question | Answer |
| --- | --- |
| what are my results | the courses and grades, semester by semester |
| last semister result | the last semester's courses and grades |
| what are my completed cources | the completed courses |
| how much is my semister fee is due | the dues, from the statement of account |

## The dense half of the retrieval was scoring noise
The index is built with fastembed (`BAAI/bge-small-en-v1.5`). On a machine
where fastembed is not installed, the queries were embedded by the
deterministic hash backend -- the same width, so nothing rejected them --
and the cosine of a hash vector against a fastembed vector was compared
as if it meant something. It does not.

That noise competed in the rank fusion exactly like a real score does, and
it cost real answers:

* the retrieval hit rate fell from **0.925 to 0.792**
* **three** questions passed the grounding gate with answers that did not
  contain the answer (mean keyword recall 0.008)

The retriever now reads the stamp in `index/manifest.json` and **refuses
the comparison** when this machine cannot produce vectors from the model
the index was built with. The dense half is switched off, the reason is
recorded, and `campus-pu doctor` and `campus-pu status` both say so
plainly instead of printing two contradictory lines. On a machine with
fastembed installed nothing changes: the stamp matches and the dense
half runs as before.

To get the dense half back on this machine: install fastembed, or rebuild
the index here with `python -m campus_pu ingest`.

## "Hi" is answered, not refused
Typing **hi** used to come back as *"I could not find that in the Presidency
University documents I have."* -- the grounding gate treated a greeting as a
question the corpus could not answer, which is the wrong answer to the first
thing a student types.

Greetings are now recognised and answered properly:

* **hi, hello, hey, good morning, salam, আসসালামু আলাইকুম, হ্যালো** and the
  rest of that family are answered in the language they were written in.
* **thanks** and **bye** get an answer of their own, in one sentence.
* The reply is **structured**: a sentence, then a list of what the student can
  ask about (courses and credits, fees, admissions and examinations, the
  library and campus life, and their own record when they are signed in).
* It costs nothing and waits for nobody -- no search, no model call, so the
  answer arrives as fast as the button can be drawn.
* It claims nothing about the university. There are no numbers in it and
  nothing to cite, because there is no document behind it.

The match has to be the **whole message**. *"hi, what is the fee for CSE322?"*
is still a real question, and it goes down the full path with the retrieval
and the citations.

## The local model is gone -- Gemini is the only backend
The Ollama runtime, the local model weights, the local embedding server and
the local vision model are all removed. There is nothing to pull and nothing
to install: a free Gemini key is pasted into the **AI model** panel and
stored encrypted on the machine.

Without a key the assistant still answers, from the corpus alone: the offline
answerer quotes the passages it finds and refuses what they do not cover, so
it cannot invent anything. The answers are shorter and less well shaped, but
no question leaves the machine.

## Answers are shaped for the question
A fee schedule is now laid out as a table, a procedure as numbered steps, a
single fact as a sentence. The model is told which to use, and the page
renders markdown tables properly (before, a table arrived as a paragraph of
pipe characters). The token cap moved from 400 to 1500: the old cap was
measured against a 1B model on this machine's CPU, where the cap *was* the
worst-case latency, and Gemini generates on Google's hardware.

## A light/dark switch
The button in the top bar cycles system -> light -> dark, and the choice is
remembered. The page is settled in that theme before the first paint, so
there is no white flash on a dark-mode screen.

## Chats belong to the account
A signed-in student's chats are written to the account database as they
happen. The sidebar is now the server's list rather than the browser's, so
the thread you reopen after a restart is the thread you left, and it is the
same on another machine. One chat can be deleted, or all of them. One student
still cannot reach another's chats.

## The student's own record is fetched correctly and regularly
* SIMS, Google Classroom and Google Calendar are re-read in the background
  every 15 minutes, and a question is answered from what was read rather
  than waiting for three other servers to answer three questions first.
* A read that produced **nothing** is no longer stored as your record -- an
  empty record looked exactly like a student with no results. The failure is
  reported instead, and the next attempt tries again.
* A course whose coursework cannot be read no longer hides the other
  courses: the rest are still read and the failing course is named.
* WhatsApp messages are now filed under the account they belong to, matched
  on the phone number id they arrived on. A message that cannot be matched
  is shown to nobody rather than to the wrong student.

`POST /personal/refresh` re-reads the record on demand and reports what
came back and what did not.

## Use Google Gemini instead of Ollama
Easiest: start the chat, click **AI model** (top right), paste the key, click
"Save and use Gemini". The key is checked with Google, stored encrypted in
`data/` and remembered next time. Or use a `.env` file:
1. Get a free key: https://aistudio.google.com/apikey
2. Copy `.env.example` to `.env` and put the key in it:
       GEMINI_API_KEY=your-key
3. Start with `run_campus_pu.bat` as usual. Ollama is no longer needed.
Questions and the retrieved passages are sent to Google when this is on.
Scanned PDFs and photos are also read with Gemini when a key is set.

## SIMS "connected" but nothing fetched
`SimsSession.read()` tested "looks logged in" the wrong way round, so every
page of a working session was discarded. Fixed. Page errors are now shown
to the student. Ask with "my attendance", "my result", "my fees"... (questions
like "what is the attendance policy" are answered from the corpus on purpose).
SIMS page addresses other than /students are guesses; if a section is
missing, the chat now says which address failed.

## Taught PDF not used
* A second upload during an index rebuild was never indexed. Fixed.
* A scanned PDF (pictures of pages) used to be "Saved" and silently ignored.
  It is now read page by page (with Gemini), or refused with a clear reason.
* The chat now waits for a running rebuild instead of answering from the old index.

## Deleting chats
Each chat now has an X button, plus "Delete all chats" at the bottom of the
list. A signed-in student's chats were all sharing one thread; each chat is
now separate.

## SIMS: "requested address was not found"
The addresses for results/fees/etc. were guesses. The connector now reads the
menu links on your own logged-in SIMS page and follows those. A SIMS "not
found" page is never shown as your record; if a section still cannot be
found, the chat lists the links it saw so the address can be set.

## Personal answers (SIMS)
* "my register courses", "my courses" now read your SIMS schedule/profile.
* A follow-up like "what are mine?" keeps the subject of your previous question.
* If a SIMS page cannot be found (e.g. results, exam), the chat says which one
  and lists the links it saw, instead of showing fees/schedule as the answer.
* The model is told the real citation labels ([P1]) so your own record is no
  longer reported as "unsupported".

## Your groups had numbers instead of names
The list of what matters showed `120363427483115102` where the name of your
group should have been. Two things were wrong. The protocol sometimes leaves
the `@g.us` off a group's identifier, and the bridge did not recognise a group
without it -- so it wrote the identifier where the name of the group should
have been, and, when the message carried no name of its own, where the name
of whoever sent it should have been. And when the phone does not know the
name of a group, the identifier was written down in its place.
Now a group is a group with or without the suffix, the name of a group is
looked up in the list of groups the phone has, and the person who sent a
message inside a group is read from the participant the protocol keeps for
them. Where there is no name to be found there is no name -- which is better
than a number.

## The chips under the box were cut off
The row of chips scrolled sideways and the scrollbar was hidden, so nine of
the seventeen commands were not there at all and the chip at the edge was cut
in half. Making it wrap fixed the cutting and made it ugly -- four lines of
chips above the box read as a wall. It is **one line that slides sideways**
now: the edge of the row fades when there is more of the row that way, the
wheel slides it, and every chip can be read whole.

## Nothing was due, and three assignments were due tomorrow
Google Classroom's own page writes the days around today by name -- "Tomorrow,
6:00 AM" -- and that was not read at all, so three assignments were not due
anything as far as the assistant was concerned. The two exams on 18 December
were missing for a second reason: an exam is in **your own register** and not
in the classroom, and the command only looked in the classroom. The university
also writes its dates in two digits -- "18 Dec, 26" -- and that was not read
either. "Due this week" reads the classroom **and** the register now, so it
tells you about the three assignments due on the 12th and both exams on the
18th.

## The panel asked for a WhatsApp business account
The account panel had two doors to WhatsApp: your phone, which you link by
scanning a code, and a Meta business account, which asked you for a phone
number id and a permanent access token. The second one is a longer road to
the same place, it asks for a secret you do not have, and the token never
expires. **Your phone is what connects WhatsApp**, so that card is gone and
the card that links your phone stays.

## The searching glass was not in her paw
PUPA's glass was drawn before her arm, so the arm was painted over the
handle and the glass read as a ring floating beside her head with nothing
holding it -- and it swept about the middle of the picture, so it swung out
of the paw as it moved. The glass is drawn **after** the arm now, the handle
goes down into the paw, and it sweeps about the paw that holds it.

## Answers took thirty seconds
A question about your own record signed in to SIMS twice -- once to pull
the record and once to read it -- and the question after that signed in
again. Each sign-in is twenty seconds. A record read within the last five
minutes is used as it stands now, and one older than that is read again,
exactly as before, and the answer still says when it is reading an older
copy.

## "What do I need to study tomorrow?" was refused
You taught PUPA your study timetable and the three exam documents, and
"tomorrow" was refused as not in your record and then as not in the
university's documents. The word "tomorrow" is in no document -- the
timetable says "13 Dec" -- so the search looked for a word the answer
does not contain, and the pages that happen to say "study" outranked
your plan. A day is now read however it is named -- today, tomorrow, a
day after tomorrow, a weekday, an explicit date, "Day 2", and their
misspellings ("tommory" is "tomorrow") -- resolved to the date it
means, and the plan is searched and judged by that date. And only that
day's block is quoted: "today" is never answered with a block that
merely mentions a date, and a day your plan does not cover is refused
rather than filled in from another day.

## "Give me everything about CSE401" was not a command
It went to the model as a question, and the model answered "I could not find
that in the Presidency University documents I have" -- while CSE401 was in
your classroom, in your register, in your exam schedule and in a marks sheet
that had arrived on your phone. There is a command for it now. It reads the
course out of the line you typed, gathers the work, the exam, the marks, the
class times, what your groups said about it and the files that arrived about
it, and it tells you the ones that are empty instead of leaving them out.

## The chips did not follow the chat
The questions under the box were written once, from your record, and stayed
the same all evening. They are written from the **conversation** now, and are
asked for again after every answer: the questions that come next are about
the answer that has just been given.

## The unrelated SMS
When PUPA could not find an answer, she answered with a WhatsApp message
that had nothing to do with the question -- the canteen's biryani price
standing in for an answer about the lab report. The messages passage
carries the newest message of every group, so a fallback that quotes it
answers **any** question with a wall of text. Now the messages are
quoted only when they hold at least two of the question's words (two
words is a subject, one is a coincidence), or when the question is
about the contents of your own service -- "what did they say in the
group?" is answered by the messages whether or not they repeat the
question's words. The passage's own scaffolding -- the header and the
"Message from ..." prefix -- does not count toward the two: only what
the students actually wrote is matched.

## Before release
* A request from another website, or through a rebound domain name, is refused.
* Passwords and keys in files arriving on the phone are blanked before they are learned.
* Three Bangla words were listed twice, and the second entry hid the first meaning.

* Questions about a named other university are no longer renamed or searched.
* The tests keep their own data folder and do not touch data/.
* The two phone-status tests no longer need the bridge installed.
