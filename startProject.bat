@echo off
set "ROOT=%~dp0"

if not exist "%ROOT%backend\.venv\Scripts\activate.bat" (
  echo Backend virtual environment not found in backend\.venv
  echo Create it first: cd backend ^& python -m venv .venv ^& pip install -r requirements.txt
  pause
  exit /b 1
)

if not exist "%ROOT%frontend\node_modules" (
  echo Frontend packages not found. Run: cd frontend ^& npm install
  pause
  exit /b 1
)

start "ClassPulse Backend" cmd /k "cd /d "%ROOT%backend" && call .venv\Scripts\activate.bat && uvicorn app.main:app --reload --port 8000"
start "ClassPulse Frontend" cmd /k "cd /d "%ROOT%frontend" && npm run dev"

timeout /t 6 /nobreak >nul
start http://localhost:3000