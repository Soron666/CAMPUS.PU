"""The interface says what the re-index is doing.

"Saved" is not the end of it.  The index is rebuilt in the background,
it takes about half a minute, and a rebuild that fails looks exactly
like one that worked -- the error goes into the state and nothing else
happens, so a student whose file did not reach the index was told it
had.

So the state is asked for and it is said: "indexing", then "ready" --
or the error, which is the one thing that must not be swallowed.  Both
places that save something into the corpus watch it: the upload and
the correction.

    C:\\Python314\\python.exe diagnostics\\_patch_the_interface_says_the_state.py
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def splice(path: pathlib.Path, old: str, new: str, *, why: str) -> None:
    """Replace ``old`` with ``new``, in the file's own line endings."""

    data = path.read_bytes()
    text = data.decode("utf-8")
    eol = "\r\n" if "\r\n" in text else "\n"
    old_block = old.replace("\n", eol)
    new_block = new.replace("\n", eol)
    if old_block not in text:
        if new_block in text:
            print(f"  already done: {why}")
            return
        raise SystemExit(f"  NOT FOUND in {path.name}: {why}")
    if text.count(old_block) != 1:
        raise SystemExit(f"  ambiguous in {path.name}: {why}")
    path.write_bytes(text.replace(old_block, new_block).encode("utf-8"))
    print(f"  patched: {why}")


def main() -> int:
    web = ROOT / "campus_pu" / "api" / "web" / "app.js"

    # -- 1. the helper ----------------------------------------------------
    splice(
        web,
        '''  // ── what it has been taught ──────────────────────────────────
  function loadKnowledge(replace) {
''',
        '''  // What the re-index is doing, in the words the student reads.
  //
  // "Saved" is not the end of it: the index is rebuilt in the
  // background, it takes about half a minute, and a rebuild that fails
  // looks exactly like one that worked -- the error goes into the
  // state and nothing else happens.  So the state is asked for, and it
  // is said: "indexing", then "ready" -- or the error, which is the one
  // thing that must not be swallowed.
  function reindexWord(reindex) {
    if (!reindex) return "Saved.";
    if (reindex.running) {
      return "Indexing... the index is being rebuilt. This takes about " +
        "half a minute.";
    }
    if (reindex.error) {
      return "The index could not be rebuilt: " + reindex.error;
    }
    return "Ready -- the next question can reach it.";
  }

  function watchReindex(intro) {
    var tries = 0;
    function poll() {
      fetch("/knowledge").then(function (r) { return r.json(); })
        .then(function (data) {
          var reindex = data.reindex || {};
          intro.textContent = reindexWord(reindex);
          if (reindex.running) {
            intro.className = "correction-note";
            if (tries < 180) {
              tries += 1;
              setTimeout(poll, 1000);
            }
            return;
          }
          intro.className = reindex.error
            ? "correction-note error"
            : "correction-note saved";
          loadKnowledge(false);
        })
        .catch(function () {
          if (tries < 180) {
            tries += 1;
            setTimeout(poll, 2000);
          }
        });
    }
    poll();
  }

  // ── what it has been taught ──────────────────────────────────
  function loadKnowledge(replace) {
''',
        why="the state of the re-index is said",
    )

    # -- 2. the upload watches it ----------------------------------------
    splice(
        web,
        '''          title.value = "";
          source.value = "";
          loadKnowledge(false);
        })
        .catch(function (error) {
          intro.textContent = "It could not be uploaded: " +
''',
        '''          title.value = "";
          source.value = "";
          loadKnowledge(false);
          // The re-index is watched, and said: the student is told when
          // it is ready, and told when it failed.
          watchReindex(intro);
        })
        .catch(function (error) {
          intro.textContent = "It could not be uploaded: " +
''',
        why="the upload watches the re-index",
    )

    # -- 3. the correction watches it too ---------------------------------
    splice(
        web,
        '''          note.parentNode.appendChild(row);
        }
        loadKnowledge(false);
      }).catch(function (error) {
        note.textContent = "It could not be saved: " +
''',
        '''          note.parentNode.appendChild(row);
        }
        loadKnowledge(false);
        watchReindex(note);
      }).catch(function (error) {
        note.textContent = "It could not be saved: " +
''',
        why="the correction watches the re-index",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
