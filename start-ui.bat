@echo off
:: ============================================================
:: start_ui.bat
::
:: Double-click this file to launch RPG Novella AI.
:: It starts the web server and opens your browser automatically.
::
:: To stop the app: close this window or press Ctrl+C
:: ============================================================

title RPG Novella AI

echo.
echo ============================================================
echo   RPG Novella AI - Starting...
echo ============================================================
echo.

:: Check Python is available
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python was not found.
    echo.
    echo Please install Python 3.11 or newer from:
    echo   https://www.python.org/downloads/
    echo.
    echo IMPORTANT: During install, check "Add Python to PATH"
    echo.
    pause
    exit /b 1
)

:: Check Flask is installed
python -c "import flask" >nul 2>&1
if errorlevel 1 (
    echo Flask is not installed. Installing now...
    echo.
    pip install flask
    echo.
)

:: Check python-docx is installed
python -c "import docx" >nul 2>&1
if errorlevel 1 (
    echo python-docx is not installed. Installing now...
    echo.
    pip install python-docx
    echo.
)

echo Starting RPG Novella AI...
echo Your browser will open automatically.
echo.
echo To stop: close this window or press Ctrl+C
echo.
echo ============================================================
echo.

:: Run from the project root directory so imports work correctly
cd /d "%~dp0"
python ui/app.py

:: If the server exits, pause so user can read any error messages
echo.
echo The server has stopped.
pause