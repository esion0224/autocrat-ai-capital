@echo off
cd /d "%~dp0"
python -c "from importlib.metadata import version; assert version('moomoo-api') == '10.13.7308'" || goto fail
python bridge_v2.py
pause
exit /b
:fail
echo Install moomoo-api==10.13.7308 first.
pause
exit /b 1
