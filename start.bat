@echo off
rem Double-click to start Amma, then open http://localhost:8000
cd /d "%~dp0"
call venv\Scripts\activate.bat
python -m app
pause
