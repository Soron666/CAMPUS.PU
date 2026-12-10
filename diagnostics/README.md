# `diagnostics/` -- the scripts that keep the claims honest

This folder holds the tools that measure things. They are not throwaway:
`chunk_coverage.py` proves the chunker loses no text,
`verify_teach_loop.py` proves the teaching loop end to end against the
real corpus, `compare_evals.py` measures how far a metric moved between
two runs, `measure_echo_effect.py` isolates one change from another,
`verify_index_unchanged.py` proves that a change to the corpus did not
move the index, `compare_extraction.py` proves that the loader's
furniture rule removes navigation and nothing else, and `ui_check.py`
drives the real chat interface in a real browser and fails on any
console error. Each one answers a question that a report would
otherwise only assert.

## What stays, and why

There were over six hundred files here once. Most of them were scripts
that did **one** job: patch this file, update that report, print this
measurement once. They are the history of the work, and the history is
in the git log.

**What stays** is what can be run again and means something on its own:

* the checks and the measurements -- a script whose name says what it
  looks at (`verify_`, `measure_`, `check_`, `probe_` and so on);
* the scripts that point at a **running** service and look at it -- the
  live checks, the shooters, the questions to a live copy; and
* anything another file refers to.

**What went** is what did one job. It is not in the tree any more.

## Where the moved scripts are

Nothing was deleted. The files were moved out of the tree, to a folder
outside the repository, and **the git log keeps every one of them**.

To find a script that is not here any more:

```
git log --diff-filter=A --name-only -- diagnostics/
```

That lists every file that was ever added to this folder. To see the
history of one of them:

```
git log --oneline -- diagnostics/_splice_pupa.py
```

The commits that touched this folder are the history of the work:
thirty of them at the time of writing.

## The rule, and the tool that keeps it

`archive_the_one_off_scripts.py` is the tool that did the archiving, and
it can be run again. It prints what would stay and what would go, and
moves the one-offs out of the tree:

```
python diagnostics/archive_the_one_off_scripts.py --dry-run
python diagnostics/archive_the_one_off_scripts.py
```

It moves files and never deletes one. The house rule is that a file is
never deleted outright; it is moved.

## Splicing a change into a file

The web files (`index.html`, `styles.css`, `app.js`) are edited by
*splicing*: the old block is found, the new one is put in its place, and
nothing else moves. `splice.py` is the one standing tool for that --
the fifty-one scripts it replaces were each one splice, and they are in
the git log.

```
python diagnostics/splice.py campus_pu/api/web/app.js \
    --old old.txt --new new.txt --marker "// the marker"
```

Each splice is idempotent and fails loudly if its anchor is missing, so
a file that has moved is an error rather than a silent double-insert.
**Every backslash in a splice is built with `chr(92)`**, which
`splice.py` exports as `B`.

## The account the live checks sign in as

The live checks point at the service running on this machine and sign in
as the student who owns it. The address is **not** in the repository:
it is read from `data/student_account.txt`, which git ignores because it
belongs to the machine and not to the project.

```
data/student_account.txt      one address on one line
```

`find_the_local_account.py` reads it, and falls back to the environment
(`CAMPUS_PU_ACCOUNT`) and then to a placeholder. The password is a
secret and is never written down at all.

## Looking at the page with your own eyes

`shoot_the_login_screen.py` drives the real page in a real browser
against a service that is already running, and writes two pictures: the
login panel as a stranger sees it, and the account panel as the student
sees it. It is how the login panel and the account drawer are checked
by eye rather than by reading the source, because the student judges
PUPA and the panel by eye.

```
python diagnostics/shoot_the_login_screen.py --port 8077 \
    --email you@pu.edu.bd --password ...
```

The port is given to it because there are twenty copies of CAMPUS.PU on
this machine and they are all on different ports. The password may be
given in the environment instead (`CAMPUS_PU_SHOT_PASSWORD`), so it need
not sit in a command that is kept. The account is the one on this
machine unless another is named.
