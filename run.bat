@echo off
rem Runs LLM Gateway from its source code. For developers: everyone else should use the installer.
cd /d "%~dp0"

if not exist .venv (
  echo Setting up Python. This happens only once.
  py -3 -m venv .venv || goto nopython
  .venv\Scripts\python -m pip install --quiet --disable-pip-version-check -r requirements-dev.txt || goto failed
)
if not exist web\dist\index.html (
  echo Building the screens. This happens only once.
  pushd web
  call npm ci --no-fund --no-audit --loglevel=error || goto nonode
  call npm run build || goto nonode
  popd
)
start "" .venv\Scripts\pythonw -m app
exit /b 0

:nopython
echo Python was not found. Install it from https://www.python.org/downloads/ and run this again.
goto stop
:nonode
echo The screens could not be built. Install Node.js from https://nodejs.org/ and run this again.
goto stop
:failed
echo The libraries could not be installed. Check your internet and run this again.
:stop
pause
exit /b 1
