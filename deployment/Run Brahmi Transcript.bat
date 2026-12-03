@echo off
rem Brahmi Transcript - Windows desktop launcher.
rem Double-click to start the app. All paths are worked out from this file's own location, so the repository can be
rem in any folder, including one whose path contains spaces. Run "Setup Windows.bat" once before the first start.
setlocal
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
set "PYW=%ROOT%\.venv\Scripts\pythonw.exe"

if not exist "%PYW%" (
    echo The Python environment was not found at "%ROOT%\.venv".
    echo Run "deployment\Setup Windows.bat" once first. See deployment\SETUP_AND_TROUBLESHOOTING.md.
    pause
    exit /b 1
)
if not exist "%ROOT%\src\BrahmiApp.pyw" (
    echo "src\BrahmiApp.pyw" was not found. The repository folder is incomplete.
    pause
    exit /b 1
)
if not exist "%ROOT%\models\word_ocr\selected\selected.json" (
    echo The recognition models are missing: "models\word_ocr\selected\selected.json" was not found.
    echo See models\README.md.
    pause
    exit /b 1
)
if not exist "%ROOT%\data\dhamma_lipi_words.csv" (
    echo The vocabulary file "data\dhamma_lipi_words.csv" is missing. The repository folder is incomplete.
    pause
    exit /b 1
)

rem pythonw has no console; "start" detaches it so this window closes at once.
start "" "%PYW%" -I "%ROOT%\src\BrahmiApp.pyw"
endlocal
rem Troubleshooting (keeps a console open and shows errors): run "Run Brahmi Transcript (console).bat".
