@echo off
cd /d "%~dp0"
echo This session connects to your local OpenD for read-only quotes only.
echo The paper ledger never submits brokerage orders.
echo Confirm that OpenD is ready before continuing.
pause
python -m unittest -q || goto fail
python start_local.py --connect-opend
pause
exit /b
:fail
echo Tests failed. Startup cancelled.
pause
exit /b 1
