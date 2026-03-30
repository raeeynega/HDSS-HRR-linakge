@echo off
REM run.bat
echo Activating virtual environment...
call venv\Scripts\activate

echo Starting Ethiopia Record Linkage System...
python app.py

pause