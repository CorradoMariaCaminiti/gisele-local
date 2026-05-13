@echo off
setlocal
set PYTHON=%~dp0..\gisele_env\Scripts\python.exe
if not exist "%PYTHON%" (
    echo ERROR: gisele_env not found at %PYTHON%
    echo Run: python -m venv gisele_env  then  pip install -r requirements.txt
    pause
    exit /b 1
)
cd /d "%~dp0"
echo Starting GISEle Local on http://localhost:8000
echo Press Ctrl+C to stop.
"%PYTHON%" app.py
pause
