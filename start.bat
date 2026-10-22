@echo off
setlocal
cd /d "%~dp0"

if exist "backend\.venv" goto have_venv
py -3 -c "import sys; sys.exit(sys.version_info < (3, 12))"
if errorlevel 1 (
    echo Python 3.12 or newer is required.
    pause
    exit /b 1
)
py -3 -m venv "backend\.venv"
if errorlevel 1 (
    pause
    exit /b 1
)
:have_venv

"backend\.venv\Scripts\python" -m pip install -r "backend\requirements.txt"
if errorlevel 1 (
    pause
    exit /b 1
)

"backend\.venv\Scripts\python" "backend\frontend_stale.py" frontend
if errorlevel 1 (
    pushd frontend
    call npm ci
    if errorlevel 1 (
        popd
        pause
        exit /b 1
    )
    call npm run build
    if errorlevel 1 (
        popd
        pause
        exit /b 1
    )
    popd
)

"backend\.venv\Scripts\python" "backend\main.py"
if errorlevel 1 pause
