@echo off
rem Troubleshooting launcher: same as "Run Brahmi Transcript.bat" but keeps a console window open so that any error
rem message stays visible.
setlocal
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
if not exist "%ROOT%\.venv\Scripts\python.exe" (
    echo The Python environment was not found at "%ROOT%\.venv". Run "deployment\Setup Windows.bat" first.
    pause
    exit /b 1
)
"%ROOT%\.venv\Scripts\python.exe" -I "%ROOT%\src\BrahmiApp.pyw"
echo.
echo The app has closed (exit code %errorlevel%).
pause
endlocal
