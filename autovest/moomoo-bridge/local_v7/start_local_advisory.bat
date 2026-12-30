@echo off
cd /d "%~dp0"
echo Optional local-only advisory process. Ensure your server is offline and configured first.
echo No model opinions can change orders or committee votes.
pause
python model_router.py --watch
pause
