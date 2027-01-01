@echo off
cd /d "%~dp0"
python -c "from zoneinfo import ZoneInfo; ZoneInfo('America/New_York')" || goto fail
python -m unittest -q || goto fail
python bridge_v7.py
pause
exit /b
:fail
echo Python or timezone data or tests failed. See README.md.
pause
exit /b 1
