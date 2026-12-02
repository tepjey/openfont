@echo off
setlocal
cd /d "%~dp0"

rem The Microsoft Store "python" stub fails this check too, so it counts as missing.
python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul
if errorlevel 1 (
  echo OpenFont needs Python 3.10 or newer.
  echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH", then run this again.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo First run: setting up OpenFont. This takes a minute...
  python -m venv .venv || goto :fail
)

rem Install dependencies on first run, and again whenever requirements.txt changes.
fc /b requirements.txt .venv\requirements.installed >nul 2>nul
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt || goto :fail
  copy /y requirements.txt .venv\requirements.installed >nul
)

".venv\Scripts\python.exe" app.py %*
if errorlevel 1 pause
exit /b

:fail
echo Setup failed. Check your internet connection and try again.
pause
exit /b 1
