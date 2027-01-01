@echo off
setlocal
cd /d "%~dp0"
echo AUTOVEST AI CAPITAL V7.17.1 - Company Launcher
echo.
echo 1. Offline company: rule employees + optional configured local advisory
echo 2. Company + Moomoo OpenD read-only quotes
echo 3. Company + Moomoo OpenD read-only quotes, real and simulated account snapshots and order activity
echo.
echo All modes: PAPER ONLY. No brokerage orders, no cloud upload.
echo Local AI only runs with a valid enabled offline configuration.
choice /C 123 /N /M "Select 1, 2 or 3: "
if errorlevel 3 goto accounts
if errorlevel 2 goto quotes
set "FLAGS=--local-advisory"
goto check
:quotes
set "FLAGS=--local-advisory --connect-opend"
goto check
:accounts
echo Confirm that you authorize reading BOTH real and simulated account snapshots and order activity through your locally signed-in OpenD.
echo Balances, positions and order/deal activity are kept locally and are not sent to AI or the web.
choice /C YN /N /M "Continue with local read-only account access? Y/N: "
if errorlevel 2 goto end
set "FLAGS=--local-advisory --connect-opend --read-accounts"
:check
python -c "from zoneinfo import ZoneInfo; ZoneInfo('America/New_York'); ZoneInfo('Asia/Singapore')" || goto fail
python check_sqlite_lifecycle.py || goto fail
python start_local.py %FLAGS%
if errorlevel 1 goto fail
goto end
:fail
echo Startup checks or service failed. See README.md.
pause
exit /b 1
:end
pause
exit /b 0
