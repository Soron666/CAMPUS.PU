"""The setup instructions must say what the code does.

The code is Gemini-only: there is no local model runtime, nothing to
pull, and the answers are written by Google.  But the files that tell a
student how to install it still said that everything runs locally,
that there is no API key and no cloud service in the default path, and
that the whole system runs offline -- and the command that starts the
assistant called itself "a local, offline assistant".

So a student who read the instructions would have installed it
expecting to work with the network off, and the page would have been
told that the local model was writing the answers.

What is true, and is now said: the **corpus, the index, the embeddings
and the account** are on this machine and stay there; the **answers**
are written by Google Gemini, and without a key the offline extractive
answerer quotes the passages it finds instead.

The files are patched with the bytes, so each one keeps its line
endings: ``requirements.txt`` and ``cli.py`` are LF, ``README.md`` and
``AGENTS.md`` are CRLF.  A piece that is already there is left alone,
so the script can be run twice without the second run failing.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REQUIREMENTS = ROOT / "requirements.txt"
AGENTS = ROOT / "AGENTS.md"
README = ROOT / "README.md"
CLI = ROOT / "campus_pu" / "cli.py"


def splice(data: bytes, old: str, new: str, eol: str) -> bytes:
    old_b = old.replace("\n", eol).encode("utf-8")
    new_b = new.replace("\n", eol).encode("utf-8")
    found = data.count(old_b)
    if found == 0 and data.count(new_b) == 1:
        return data  # already done
    if found != 1:
        raise SystemExit(
            "the piece to replace was found %d times in %s, so nothing was changed"
            % (found, old.splitlines()[0] if old else "")
        )
    return data.replace(old_b, new_b)


def patch_requirements() -> None:
    data = REQUIREMENTS.read_bytes()
    data = splice(
        data,
        """# Runtime dependencies for CAMPUS.PU
#
# Everything runs locally.  There is no API key and no cloud service in
# the default path.
#
#   python -m venv .venv
#   .venv\\Scripts\\pip install -r requirements.txt
#
# fastembed pulls in onnxruntime, which is why the download is large the
# first time; after that the embedding model (~67 MB) is cached locally
# and the whole system runs offline.
""",
        """# Runtime dependencies for CAMPUS.PU
#
# Everything except the model runs locally: the corpus, the index, the
# embeddings and the accounts stay on this machine, and nothing about
# them is sent anywhere.  The **answers** are written by Google Gemini,
# so a free API key is what turns the grounded fallback into a written
# answer -- and it is optional.  The README says how to paste one into
# the page.
#
#   python -m venv .venv
#   .venv\\Scripts\\pip install -r requirements.txt
#
# fastembed pulls in onnxruntime, which is why the download is large the
# first time; after that the embedding model (~67 MB) is cached locally
# and the index is built without a network.
#
# `requirements.lock` pins the versions that are known to work, so a
# fresh install gets the same thing that works here.
""",
        "\n",
    )
    REQUIREMENTS.write_bytes(data)
    print("requirements.txt patched")


def patch_agents() -> None:
    data = AGENTS.read_bytes()
    data = splice(
        data,
        """CAMPUS.PU is a local, offline, university-specialised assistant for the
Department of CSE, Presidency University. It retrieves from a curated
corpus of official documents, answers with citations, and refuses when the
corpus is silent. The academic write-up lives in
`../capstone-proposal/proposal.html`.
""",
        """CAMPUS.PU is a university-specialised assistant for the
Department of CSE, Presidency University. It retrieves from a curated
corpus of official documents, answers with citations, and refuses when the
corpus is silent. The corpus, the index, the embeddings and the student's
own account all stay on the machine; the **answers** are written by
Google Gemini, and without a key the offline extractive answerer quotes
the passages it finds instead. The academic write-up lives in
`../capstone-proposal/proposal.html`.
""",
        "\r\n",
    )
    AGENTS.write_bytes(data)
    print("AGENTS.md patched")


def patch_readme() -> None:
    data = README.read_bytes()

    # 1. The page does not need the network; the model does.
    data = splice(
        data,
        """The browser surface is a single page with no build step and no CDN,
because the assistant has to work with the network off.

* **The answer is typed out**, token by token, from the local model.
""",
        """The browser surface is a single page with no build step and no CDN,
because the page must not depend on anything that is out there: the
chat, the styles and the scripts are all in this folder.

* **The answer is typed out**, token by token, as the model writes it.
""",
        "\r\n",
    )

    # 2. The lock file, so that a fresh install gets what works here.
    data = splice(
        data,
        """pip install -r requirements.txt
python -m campus_pu ingest       # build the index from corpus/
python -m campus_pu web          # the chat, in your browser
```
""",
        """pip install -r requirements.txt
python -m campus_pu ingest       # build the index from corpus/
python -m campus_pu web          # the chat, in your browser
```

`requirements.txt` says what is needed; `requirements.lock` pins the
versions that are known to work, so a fresh install gets the same thing
that works here \u2014 fastembed and playwright in particular move fast
enough that a new release can break an install that was fine yesterday.
""",
        "\r\n",
    )

    README.write_bytes(data)
    print("README.md patched")


def patch_cli() -> None:
    data = CLI.read_bytes()
    data = splice(
        data,
        """        description="CAMPUS.PU -- a local, offline assistant for Presidency University CSE.",
""",
        """        description=(
            "CAMPUS.PU -- an assistant for Presidency University CSE. The "
            "corpus and the index are on this machine; the answers are "
            "written by Google Gemini."
        ),
""",
        "\n",
    )
    CLI.write_bytes(data)
    print("cli.py patched")


if __name__ == "__main__":
    patch_requirements()
    patch_agents()
    patch_readme()
    patch_cli()
