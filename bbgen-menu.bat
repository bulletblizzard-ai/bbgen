@echo off
rem bbgen menu - Windows launcher. Double-click to start.
rem First run creates a Python environment and installs what it needs.
setlocal
cd /d "%~dp0"
set "ENV=%USERPROFILE%\bbgen-env"
set "PY=%ENV%\Scripts\python.exe"

if not exist "%PY%" (
  echo First time setup - needs internet, about 1 minute...
  where py >nul 2>nul && (py -3 -m venv "%ENV%") || (python -m venv "%ENV%")
  if not exist "%PY%" (
    echo.
    echo Python 3 was not found. Install it from https://www.python.org/downloads/
    echo and tick "Add python.exe to PATH" in the installer, then run this again.
    pause
    exit /b 1
  )
)

"%PY%" -c "import numpy, soundfile, soxr" >nul 2>nul
if errorlevel 1 (
  echo Installing packages...
  "%PY%" -m pip install --quiet --upgrade pip
  "%PY%" -m pip install --quiet -r requirements.txt
  if errorlevel 1 (
    echo Install failed - check your internet connection and try again.
    pause
    exit /b 1
  )
)

"%PY%" bbgen_menu.py
echo.
pause
