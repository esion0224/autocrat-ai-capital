@echo off
cd /d "%~dp0"
python -c "from zoneinfo import ZoneInfo; ZoneInfo('America/New_York')" || goto fail
python -m unittest test_local || goto failed
python bridge_v7.py
pause
exit /b
:failed
pause
exit /b 1
:fail
echo Timezone data missing. Run python -m pip install tzdata
pause
