@echo off
setlocal enabledelayedexpansion
title CAMPUS.PU -- Presidency University, Department of CSE
cd /d "%~dp0"

rem ---------------------------------------------------------------------------
rem  CAMPUS.PU launcher.
rem
rem  Checks the environment, starts what is missing, then hands over to the
rem  program.  Everything runs on this machine: no cloud, no API key.
rem
rem  It is written to be run on a machine that has never seen this project:
rem  it finds a Python, makes a virtual environment next to itself, installs
rem  what is missing, starts Ollama, pulls the model, builds the index, and
rem  then runs the program.  Nothing here refers to a particular computer.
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
rem  On macOS or Linux, use run_campus_pu.sh instead.
rem ---------------------------------------------------------------------------

set "PY="
set "BASE_PY="
set "MODEL=gemma3:1b"
set "OLLAMA_URL=http://127.0.0.1:11434"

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
"%PY%" -c "import fastapi, numpy, fastembed, pdfplumber, pypdfium2, uvicorn" >nul 2>&1
if not errorlevel 1 goto :deps_ok

echo [*] installing what is missing ...
"%PY%" -m pip install --upgrade pip >nul
"%PY%" -m pip install -r "%~dp0requirements.txt"
if errorlevel 1 (
    echo [X] the dependencies could not be installed.  Check the network and retry.
    pause
    exit /b 1
)
:deps_ok

rem --- 2. make sure Ollama is serving ---------------------------------------
call :ollama_up
if not defined OLLAMA_OK (
    echo [X] Ollama is not running and could not be started.
    echo     Install it with:  winget install --id Ollama.Ollama -e
    pause
    exit /b 1
)

rem --- 3. make sure the model is pulled -------------------------------------
call :model_check
if not defined MODEL_OK (
    echo [*] pulling %MODEL% ... this happens once, and needs about 800 MB
    "%OLLAMA_EXE%" pull %MODEL%
    call :model_check
)

rem --- 4. make sure the index is built --------------------------------------
if not exist "%~dp0index\chunks.jsonl" (
    echo [*] building the index from the corpus ...
    set "PYTHONPATH=%~dp0"
    "%PY%" -m campus_pu ingest
)

set "PYTHONPATH=%~dp0"
set "CAMPUS_PU_LLM_MODEL=%MODEL%"

rem --- 5. hand over ----------------------------------------------------------
set "HAD_ARG=%~1"
set "CMD=%~1"
if "%CMD%"=="" set "CMD=web"
if /i "%CMD%"=="setup" goto :setup
if /i "%CMD%"=="doctor" goto :run
if /i "%CMD%"=="ask"    goto :ask
if /i "%CMD%"=="serve"  goto :serve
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
echo.
echo CAMPUS.PU is serving on http://127.0.0.1:8077
echo   POST /ask  {"question": "..."}
echo   GET  /health, /corpus, /search
echo.
"%PY%" -m campus_pu serve --host 127.0.0.1 --port 8077
goto :done

:test
"%PY%" run_tests.py
goto :done

:eval
"%PY%" -m campus_pu --llm ollama eval --workers 2 --output reports\eval-latest.json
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
echo usage: run_campus_pu.bat [web^|chat^|ask "question"^|doctor^|setup^|serve^|test^|eval]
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

rem ---------------------------------------------------------------------------
:ollama_up
set "OLLAMA_OK="
for /f "delims=" %%p in ('where ollama 2^>nul') do (
    if not defined OLLAMA_EXE set "OLLAMA_EXE=%%p"
)
if not defined OLLAMA_EXE (
    if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" (
        set "OLLAMA_EXE=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
    ) else (
        exit /b 0
    )
)
rem is it already answering?
"%PY%" -c "import urllib.request,sys; urllib.request.urlopen('%OLLAMA_URL%/api/tags',timeout=3)" >nul 2>&1
if not errorlevel 1 (
    set "OLLAMA_OK=1"
    exit /b 0
)
echo [*] starting the Ollama server ...
start "" /b "%OLLAMA_EXE%" serve >nul 2>&1
rem give it a few seconds
for /l %%i in (1,1,20) do (
    "%PY%" -c "import urllib.request,sys; urllib.request.urlopen('%OLLAMA_URL%/api/tags',timeout=2)" >nul 2>&1
    if not errorlevel 1 (
        set "OLLAMA_OK=1"
        exit /b 0
    )
    timeout /t 1 /nobreak >nul
)
exit /b 0

:model_check
rem "ollama list" reads the local manifest, so it cannot lose a race with
rem a busy server -- and it cannot make the launcher download 800 MB that
rem are already on disk.
set "MODEL_OK="
if not defined OLLAMA_EXE exit /b 0
"%OLLAMA_EXE%" list 2>nul | findstr /i /c:"%MODEL%" >nul 2>&1
if not errorlevel 1 (
    set "MODEL_OK=1"
    exit /b 0
)
rem fall back to the HTTP API, with a few retries
for /l %%i in (1,1,5) do (
    "%PY%" -c "import json,urllib.request,sys; m=[x['name'] for x in json.load(urllib.request.urlopen('%OLLAMA_URL%/api/tags',timeout=10))['models']]; sys.exit(0 if any('%MODEL%' in n for n in m) else 1)" >nul 2>&1
    if not errorlevel 1 (
        set "MODEL_OK=1"
        exit /b 0
    )
    timeout /t 1 /nobreak >nul
)
exit /b 0
