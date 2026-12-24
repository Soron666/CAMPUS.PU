@echo off
setlocal title CAMPUS.PU Server
cd /d "%~dp0"

call "%~dp0run_campus_pu.bat" serve
exit /b %errorlevel%
