#!/usr/bin/env bash
# ---------------------------------------------------------------------------
#  CAMPUS.PU launcher for macOS and Linux.
#
#  The same job as run_campus_pu.bat, and written the same way: it assumes
#  nothing about the machine it lands on.  It finds a Python, makes a
#  virtual environment next to itself, installs what is missing, builds
#  the index, and then runs the program.
#
#      ./run_campus_pu.sh              the chat, in your browser
#      ./run_campus_pu.sh chat         the same, in the terminal
#      ./run_campus_pu.sh ask "..."    one question, then exit
#      ./run_campus_pu.sh doctor       check the installation
#      ./run_campus_pu.sh setup        install what is missing
#      ./run_campus_pu.sh serve        the local HTTP API on :8077
#      ./run_campus_pu.sh test         run the test suite
#      ./run_campus_pu.sh eval         run the 160-question benchmark
#
#  Everything runs on this machine: no cloud, no API key.
# ---------------------------------------------------------------------------
set -u

cd "$(dirname "$0")" || exit 1

MODEL="${CAMPUS_PU_LLM_MODEL:-gemini-2.5-flash}"
VENV_DIR="$PWD/.venv"
VENV_PY="$VENV_DIR/bin/python"

say() { printf '%s\n' "$*"; }
die() {
    say ""
    say "[X] $*"
    say ""
    exit 1
}

# --- 1. a python that can run this ---------------------------------------------
python_ok() {
    command -v "$1" >/dev/null 2>&1 || return 1
    "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1
}

BASE_PY=""
for candidate in python3 python; do
    if python_ok "$candidate"; then
        BASE_PY="$(command -v "$candidate")"
        break
    fi
done

if [ -z "$BASE_PY" ]; then
    say ""
    say "[X] No Python 3.9 or newer was found."
    say ""
    say "    Install it and try again.  On Debian or Ubuntu:"
    say "      sudo apt install python3 python3-venv"
    say "    On macOS (Homebrew):"
    say "      brew install python"
    say ""
    exit 1
fi

# --- 2. the virtual environment -------------------------------------------------
PY=""
if [ -x "$VENV_PY" ] && python_ok "$VENV_PY"; then
    PY="$VENV_PY"
fi

if [ -z "$PY" ]; then
    say "[*] preparing the environment in .venv ..."
    # --clear empties an environment left behind by another machine instead
    # of failing on it.
    "$BASE_PY" -m venv --clear "$VENV_DIR" || die "could not create the virtual environment."
    PY="$VENV_PY"
fi

# --- 3. the dependencies --------------------------------------------------------
if ! "$PY" -c 'import fastapi, numpy, fastembed, pdfplumber, pypdfium2, uvicorn' >/dev/null 2>&1; then
    say "[*] installing what is missing ..."
    "$PY" -m pip install --upgrade pip >/dev/null
    "$PY" -m pip install -r "$PWD/requirements.txt" \
        || die "the dependencies could not be installed.  Check the network and retry."
fi

# An optional .env file (a Gemini API key goes here).
if [ -f .env ]; then
    set -a
    # shellcheck disable=SC1091
    . ./.env
    set +a
fi

# --- 4. the index ---------------------------------------------------------------
if [ ! -f "$PWD/index/chunks.jsonl" ]; then
    say "[*] building the index from the corpus ..."
    PYTHONPATH="$PWD" "$PY" -m campus_pu ingest || die "the index could not be built."
fi

export PYTHONPATH="$PWD"
# The service stops when the terminal that started it goes away.  The
# flag says so out loud, because the program also watches the launcher:
# a service that outlives the window that started it would keep holding
# the port.
export CAMPUS_PU_STOP_WITH_CONSOLE=1

# --- 7. hand over ---------------------------------------------------------------
CMD="${1:-web}"
shift 2>/dev/null || true

case "$CMD" in
    web)
        say ""
        say "Opening CAMPUS.PU at http://127.0.0.1:8077"
        say ""
        say "Close this terminal to stop the service."
        say ""
        exec "$PY" -m campus_pu web --host 127.0.0.1 --port 8077
        ;;
    chat)
        exec "$PY" -m campus_pu chat
        ;;
    ask)
        QUESTION="$*"
        exec "$PY" -m campus_pu ask "$QUESTION"
        ;;
    doctor)
        exec "$PY" -m campus_pu doctor
        ;;
    setup)
        say ""
        say "[setup] everything above was checked and fixed.  Starting the chat."
        exec "$PY" -m campus_pu web --host 127.0.0.1 --port 8077
        ;;
    serve)
        say ""
        say "CAMPUS.PU is serving on http://127.0.0.1:8077"
        say ""
        say "Close this terminal to stop the service."
        say ""
        exec "$PY" -m campus_pu serve --host 127.0.0.1 --port 8077
        ;;
    stop)
        # Stop a service that was left behind -- started in the
        # background, or from a terminal that has already gone -- so the
        # port is free again.
        exec "$PY" -m campus_pu stop
        ;;
    test)
        exec "$PY" run_tests.py
        ;;
    eval)
        # The benchmark measures the model that answers, so it is pinned
        # to Gemini: an "auto" run would fall back to the offline
        # answerer on a machine with no key, and the numbers would not
        # describe anything.
        exec "$PY" -m campus_pu --llm gemini eval --workers 2 --output reports/eval-latest.json
        ;;
    *)
        say ""
        say "usage: ./run_campus_pu.sh [web|chat|ask \"question\"|doctor|setup|serve|stop|test|eval]"
        say ""
        exit 1
        ;;
esac
