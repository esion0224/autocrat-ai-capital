@echo off
cd /d "%~dp0"
python pause_entries.py
if errorlevel 1 echo Could not confirm pause. Stop AUTOVEST manually.
pause
