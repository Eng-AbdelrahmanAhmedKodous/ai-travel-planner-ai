@echo off
title AI Travel Planner - AI service
cd /d "%~dp0"

set "PY=%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
if not exist "%PY%" set "PY=py"

if not exist .venv (
  echo Creating Python virtual environment...
  "%PY%" -m venv .venv || (echo Could not create venv. Is Python installed? & pause & exit /b)
)
if not exist .venv\installed.flag (
  echo Installing packages ^(first time only^)...
  .venv\Scripts\python.exe -m pip install --upgrade pip >nul
  .venv\Scripts\python.exe -m pip install -r requirements.txt || (pause & exit /b)
  echo ok> .venv\installed.flag
)
if not exist .env copy .env.example .env >nul

echo.
echo AI service running on http://localhost:8000  (API docs: http://localhost:8000/docs)
echo.
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
pause
