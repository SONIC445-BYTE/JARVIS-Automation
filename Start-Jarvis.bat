@echo off
title JARVIS Launcher
cd /d "%~dp0"
cls
echo ============================================================
echo JARVIS - AI Assistant
echo ============================================================
echo.
echo Select Mode:
echo 1. Conversation Mode (say "Jarvis", then talk; "goodbye" to stop)
echo 2. Command Mode (one command per "Jarvis", then back to sleep)
echo 3. Exit
echo.
echo Both modes use the same assistant and local, offline speech recognition.
echo.

set /p choice="Enter choice (1-3): "

if "%choice%"=="1" goto convo
if "%choice%"=="2" goto service
if "%choice%"=="3" goto end
goto end

:convo
echo Starting Conversation Mode...
call .venv\Scripts\activate
python jarvis.py --convo
pause
goto end

:service
echo Starting Command Mode...
call .venv\Scripts\activate
python jarvis.py --service
pause
goto end

:end
echo Goodbye.
