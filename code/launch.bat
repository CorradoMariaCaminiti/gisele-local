@echo off
setlocal
call "%~dp0..\gisele_env\Scripts\activate.bat"
if errorlevel 1 (
    echo Failed to activate Python env 'gisele_env'. Make sure the env exists.
    pause
    exit /b 1
)
cd /d "%~dp0"
echo Starting GISEle Local on http://localhost:8000
python app.py
endlocal
