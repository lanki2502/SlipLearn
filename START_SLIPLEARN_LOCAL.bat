@echo off
title SlipLearn - Local Robotics Dashboard
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Python was not found. Install Python 3.10 or newer and enable Add Python to PATH.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo Creating SlipLearn Python environment...
  py -3 -m venv .venv
  if errorlevel 1 goto failed
)
echo Installing or updating SlipLearn packages...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
echo Starting SlipLearn on this laptop...
".venv\Scripts\python.exe" -m streamlit run app.py
goto end
:failed
echo.
echo Setup failed. Check the error above and confirm internet access.
pause
:end
