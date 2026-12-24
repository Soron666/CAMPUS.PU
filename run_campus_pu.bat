@echo off
setlocal enabledelayedexpansion
title CAMPUS.PU -- Presidency University, Department of CSE
cd /d "%~dp0"

rem Keep pip downloads and temporary extraction beside this project.
rem This launcher may run from D: while C: is nearly full; using the
rem system TEMP or pip cache would fail the repair before the app starts.
set "PIP_CACHE_DIR=%~dp0.cache\pip"
set "TEMP=%~dp0.cache\tmp"
set "TMP=%~dp0.cache\tmp"
if not exist "%TEMP%" mkdir "%TEMP%" >nul 2>&1

rem ---------------------------------------------------------------------------
rem  CAMPUS.PU launcher.
rem
rem  Checks the environment, starts what is missing, then hands over to the
rem  program.  The corpus, the index and the accounts are all on this
rem  machine; the answers come from Google Gemini when a key is configured,
rem  and from the offline grounded fallback when there is not.
rem
rem  It is written to be run on a machine that has never seen this project:
rem  it finds a Python, makes a virtual environment next to itself, installs
rem  what is missing, builds the index, and then runs the program.  Nothing
rem  here refers to a particular computer.
rem
rem    run_campus_pu.bat            the chat, in your browser
rem    run_campus_pu.bat chat       the same, in the terminal
rem    run_campus_pu.bat ask "..."   one question, then exit
rem    run_campus_pu.bat doctor      check the installation
rem    run_campus_pu.bat setup      install what is missing
rem    run_campus_pu.bat serve      start the local HTTP API on :8077
rem    run_campus_pu.bat test       run the test suite
rem    run_campus_pu.bat eval       run the 160-question benchmark
rem
rem  Sign in startup (current user, no admin):
rem    powershell -NoProfile -ExecutionPolicy Bypass -File setup_campus_pu_startup.ps1
rem    add -Remove to that command to disable it.
rem
rem  On macOS or Linux, use run_campus_pu.sh instead.
rem ---------------------------------------------------------------------------

set "PY="
set "BASE_PY="

rem --- 1. find a python that can run this ---------------------------------------
rem The order matters: the Windows launcher for Python first (it is the one
rem installed by the official installer and it picks the newest 3.x), then
rem the two names it is usually on the PATH under.
call :find_python
if not defined BASE_PY (
    echo.
    echo [X] No Python 3.9 or newer was found.
    echo.
    echo     Install it and try again:
    echo       winget install --id Python.Python.3.12 -e
    echo.
    echo     On macOS or Linux, install it with your package manager and use
    echo     run_campus_pu.sh instead of this file.
    echo.
    pause
    exit /b 1
)

rem --- 1b. the virtual environment ----------------------------------------------
rem The project's own environment, next to this file.  It is used when it is
rem there and it works; on a machine that has never run this project it does
rem not exist yet, and it is made below.
set "VENV_PY=%~dp0.venv\Scripts\python.exe"
if exist "%VENV_PY%" (
    call :python_ok "%VENV_PY%"
    if not errorlevel 1 set "PY=%VENV_PY%"
)

if not defined PY (
    echo [*] preparing the environment in .venv ...
    rem --clear empties a broken environment left by another machine
    rem instead of failing on it.
    "%BASE_PY%" -m venv --clear "%~dp0.venv"
    if errorlevel 1 (
        echo [X] could not create the virtual environment.
        pause
        exit /b 1
    )
    set "PY=%VENV_PY%"
)

rem --- 1c. the dependencies -----------------------------------------------------
rem Let pip check the pinned environment every time the launcher runs.  Its
rem interpreter is always .venv, so missing declared packages (including the
rem optional upload readers, browser driver and test runner) are repaired there.
"%PY%" -m pip install --disable-pip-version-check -r "%~dp0requirements.lock"
if errorlevel 1 (
    echo [X] the dependencies could not be installed.  Check the network and retry.
    pause
    exit /b 1
)

rem --- 1d. the optional WhatsApp bridge ---------------------------------------
rem Repair its project-local npm packages whenever the existing Node/npm
rem toolchain is available. This also prepares a first phone pairing.
rem Never install Node.js system-wide from this launcher.
where node >nul 2>&1
if errorlevel 1 goto :bridge_deps_skip
where npm >nul 2>&1
if errorlevel 1 goto :bridge_deps_skip
pushd "%~dp0campus_pu\whatsapp_bridge"
if errorlevel 1 goto :bridge_deps_skip
call npm ls --depth=0 >nul 2>&1
if errorlevel 1 (
    echo [*] installing WhatsApp bridge dependencies in the project ...
    call npm ci --no-audit --no-fund
    if errorlevel 1 echo [!] bridge dependency repair failed; WhatsApp may be unavailable.
)
popd
goto :bridge_deps_done
:bridge_deps_skip
echo [!] Node.js/npm is unavailable; WhatsApp bridge packages were not installed.
:bridge_deps_done

rem --- 1e. an optional .env file (a Gemini API key goes here) ---------------
if exist "%~dp0.env" (
    for /f "usebackq eol=# tokens=1,* delims==" %%a in ("%~dp0.env") do (
        if not "%%b"=="" set "%%a=%%b"
    )
)

rem --- 2. the index is built -------------------------------------------------
rem The answers come from Google Gemini when a key is configured, and from
rem the offline grounded fallback when there is not.  Either way the corpus
rem has to be indexed, so there is nothing else to start.
:index_step
if not exist "%~dp0index\chunks.jsonl" (
    echo [*] building the index from the corpus ...
    set "PYTHONPATH=%~dp0"
    "%PY%" -m campus_pu ingest
)

set "PYTHONPATH=%~dp0"
set "CAMPUS_PU_LLM_MODEL=%MODEL%"
rem The service stops when this window is closed.  The flag says so out
rem loud, because the program also watches the launcher: a service that
rem outlives the window that started it would keep holding the port.
set "CAMPUS_PU_STOP_WITH_CONSOLE=1"

rem --- 5. hand over ----------------------------------------------------------
set "HAD_ARG=%~1"
set "CMD=%~1"
if "%CMD%"=="" set "CMD=web"
if /i "%CMD%"=="setup" goto :setup
if /i "%CMD%"=="doctor" goto :run
if /i "%CMD%"=="ask"    goto :ask
if /i "%CMD%"=="serve"  goto :serve
if /i "%CMD%"=="server" goto :serve
if /i "%CMD%"=="stop"   goto :stop
if /i "%CMD%"=="test"   goto :test
if /i "%CMD%"=="eval"   goto :eval
if /i "%CMD%"=="chat"   goto :chat
if /i "%CMD%"=="web"    goto :web
goto :usage

:setup
echo.
echo [setup] everything above was checked and fixed.  Starting the chat.
goto :web

rem Collect the question, whatever the caller quoted or did not quote.
:ask
shift
set "QUESTION="
:collect_question
if "%~1"=="" goto :ask_run
set "QUESTION=%QUESTION% %~1"
shift
goto :collect_question
:ask_run
"%PY%" -m campus_pu ask "%QUESTION:~1%"
goto :done

:doctor
:run
"%PY%" -m campus_pu %CMD%
goto :done

:serve
rem The lifecycle pid belongs to this project.  Reuse it before starting
rem another service, even while the existing health endpoint is warming up.
"%PY%" -c "from campus_pu.config import Settings; from campus_pu.lifecycle import running_pid; import sys; sys.exit(0 if running_pid(Settings.from_env()) else 1)" >nul 2>&1
if not errorlevel 1 (
    echo CAMPUS.PU is already running for this installation.
    goto :done
)
echo.
echo CAMPUS.PU is serving on http://127.0.0.1:8077
echo   POST /ask  {"question": "..."}
echo   GET  /health, /corpus, /search
echo.
echo Close this window to stop the service.
echo.
"%PY%" -m campus_pu serve --host 127.0.0.1 --port 8077
goto :done

rem Stop a service that was left behind -- started in the background, or
rem from a window that has already gone -- so the port is free again.
:stop
"%PY%" -m campus_pu stop
goto :done

:test
"%PY%" run_tests.py
goto :done

:eval
rem The benchmark measures the model that answers, so it is pinned to
rem Gemini: an "auto" run would fall back to the offline answerer on a
rem machine with no key, and the numbers would not describe anything.
"%PY%" -m campus_pu --llm gemini eval --workers 2 --output reports\eval-latest.json
goto :done

:chat
"%PY%" -m campus_pu chat
goto :done

:web
echo.
echo Opening CAMPUS.PU at http://127.0.0.1:8077
echo.
"%PY%" -m campus_pu web --host 127.0.0.1 --port 8077
goto :done

:usage
echo.
echo usage: run_campus_pu.bat [web^|chat^|ask "question"^|doctor^|setup^|serve^|server^|stop^|test^|eval]
echo.
goto :done

:done
echo.
if "%HAD_ARG%"=="" pause
exit /b 0

rem ---------------------------------------------------------------------------
rem  Find a Python that can actually run this program.
rem
rem  "py -3" is tried first: it is what the official Windows installer
rem  leaves behind, and unlike "python" it does not depend on the PATH.
rem  A Python that runs but is too old is not accepted, and a Python that
rem  cannot run at all -- the Microsoft Store stub does that -- is
rem  rejected by the version check rather than by a crash later.
rem ---------------------------------------------------------------------------
:find_python
set "BASE_PY="
for %%V in ("py -3" "python" "python3") do (
    if not defined BASE_PY (
        call :python_ok %%~V
        if not errorlevel 1 (
            for /f "usebackq delims=" %%E in (`%%~V -c "import sys; print(sys.executable)" 2^>nul`) do (
                if not defined BASE_PY set "BASE_PY=%%E"
            )
        )
    )
)
exit /b 0

rem Does this python run, and is it new enough?  Exit code 0 means yes.
:python_ok
%~1 -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>&1
exit /b %errorlevel%
