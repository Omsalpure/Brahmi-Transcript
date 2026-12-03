@echo off
rem One-time setup: creates the Python environment ".venv" in the repository root and installs the packages listed in
rem deployment\requirements.txt. Needs 64-bit Python 3.13 with the "py" launcher, and an internet connection, unless
rem a folder of wheel files is given (see SETUP_AND_TROUBLESHOOTING.md, offline setup).
rem Offline: run it from a console as   "deployment\Setup Windows.bat" "D:\path\to\wheels"
setlocal
for %%I in ("%~dp0..") do set "ROOT=%%~fI"

py -3.13 -c "import struct, sys; sys.exit(0 if struct.calcsize('P') == 8 else 1)"
if errorlevel 1 (
    echo 64-bit Python 3.13 with the "py" launcher is required: https://www.python.org/downloads/windows/
    pause
    exit /b 1
)
if not exist "%ROOT%\.venv\Scripts\python.exe" (
    py -3.13 -m venv "%ROOT%\.venv"
    if errorlevel 1 (echo Creating the environment failed. & pause & exit /b 1)
)

if "%~1"=="" (
    "%ROOT%\.venv\Scripts\python.exe" -m pip install -r "%~dp0requirements.txt"
) else (
    "%ROOT%\.venv\Scripts\python.exe" -m pip install --no-index --find-links "%~1" -r "%~dp0requirements.txt"
)
if errorlevel 1 (echo Installing the packages failed. See SETUP_AND_TROUBLESHOOTING.md. & pause & exit /b 1)

echo.
echo Setup complete. Start the app with "deployment\Run Brahmi Transcript.bat".
pause
endlocal
