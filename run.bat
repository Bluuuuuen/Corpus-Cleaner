@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PY=.venv\Scripts\python.exe
if exist %PY% goto ready
for %%v in (3.13 3.12 3.11) do if not exist %PY% py -%%v -m venv .venv 2>nul
if not exist %PY% python -c "import sys; sys.exit(not (3,11)<=sys.version_info[:2]<=(3,13))" 2>nul && python -m venv .venv
if not exist %PY% goto nopython
:ready
%PY% -m pip install -q --disable-pip-version-check -r requirements.txt || goto nodeps
if /i "%~1"=="ocr" goto ocr
if "%~1"=="" goto clean
if /i "%~1"=="clean" goto clean
if /i "%~1"=="preflight" goto tools
if /i "%~1"=="export" goto tools
%PY% scripts\review.py %*
goto finish
:ocr
%PY% scripts\ocr_setup.py
goto finish
:tools
%PY% scripts\tools.py %*
goto finish
:clean
%PY% scripts\clean.py
:finish
set CODE=%ERRORLEVEL%
pause
exit /b %CODE%
:nopython
echo Python 3.11 - 3.13 not found. Install it from https://www.python.org/downloads/
pause
exit /b 1
:nodeps
echo Could not install the required packages. Check the internet connection and run again.
pause
exit /b 1
