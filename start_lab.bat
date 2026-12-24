@echo off
setlocal EnableExtensions

rem Resolve project root safely even when path contains spaces.
set "ROOT=%~dp0"
set "ROOT_DIR=%ROOT:~0,-1%"
set "VENV_PYTHON=%ROOT%.venv\Scripts\python.exe"
set "FRONTEND_DIR=%ROOT%frontend"
set "NODE_MODULES=%FRONTEND_DIR%\node_modules"
set "API_URL=http://127.0.0.1:8000"
set "UI_URL=http://127.0.0.1:5173"

echo.
echo ============================================================================
echo   Quant Equity Lab v1.0 - Local Launcher
echo ============================================================================
echo.

rem Pre-flight 1: Verify Python virtual environment
if not exist "%VENV_PYTHON%" (
    echo [ERROR] Virtual environment Python not found:
    echo         "%VENV_PYTHON%"
    echo.
    echo Run these commands from the project root to set up the backend:
    echo   python -m venv .venv
    echo   .venv\Scripts\python.exe -m pip install -r requirements.txt
    echo   .venv\Scripts\python.exe -m pip install --no-deps -e .
    echo.
    pause
    exit /b 1
)

rem Pre-flight 2: Verify frontend dependencies
if not exist "%NODE_MODULES%" (
    echo [ERROR] Frontend dependencies not found:
    echo         "%NODE_MODULES%"
    echo.
    echo Run these commands to install frontend packages:
    echo   cd "%FRONTEND_DIR%"
    echo   npm install
    echo.
    pause
    exit /b 1
)

rem Pre-flight 3: Warn clearly if ports 8000 or 5173 are already listening
set "PORT_WARN=0"
netstat -ano | findstr /R /C:":8000 .*LISTENING" >nul 2>&1
if not errorlevel 1 (
    echo [WARN] Port 8000 is already in use. The FastAPI backend may fail to bind
    echo        or reuse an existing service.
    set "PORT_WARN=1"
)

netstat -ano | findstr /R /C:":5173 .*LISTENING" >nul 2>&1
if not errorlevel 1 (
    echo [WARN] Port 5173 is already in use. Vite may pick another port or fail.
    set "PORT_WARN=1"
)

if "%PORT_WARN%"=="1" (
    echo.
    echo Close any conflicting server windows if startup fails.
    echo.
)

echo [1/3] Starting FastAPI backend on %API_URL% ...
start "Quant Equity Lab - API" /D "%ROOT_DIR%" cmd /k ""%VENV_PYTHON%" -m uvicorn stock_lab.api.app:app --host 127.0.0.1 --port 8000"

echo [2/3] Starting Vite frontend on %UI_URL% ...
start "Quant Equity Lab - Frontend" /D "%FRONTEND_DIR%" cmd /k "npm run dev -- --host 127.0.0.1 --port 5173"

echo [3/3] Waiting for backend health endpoint (up to 10s)...
set "API_READY=0"
set /a "ATTEMPTS=0"

:poll_loop
set /a "ATTEMPTS+=1"
powershell -NoProfile -Command "try { $r = Invoke-WebRequest -UseBasicParsing -Uri '%API_URL%/api/v1/health' -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>&1
if not errorlevel 1 (
    set "API_READY=1"
    goto :poll_done
)
if %ATTEMPTS% GEQ 10 goto :poll_done
timeout /t 1 /nobreak >nul
goto :poll_loop

:poll_done

if "%API_READY%"=="1" (
    echo [OK] Backend is healthy!
) else (
    echo [WARN] Backend did not respond within 10 seconds. Check the
    echo        "Quant Equity Lab - API" window for startup details.
)

echo.
echo Opening %UI_URL% in your default browser...
start "" "%UI_URL%"

echo.
echo ============================================================================
echo   Frontend UI : %UI_URL%
echo   API Docs    : %API_URL%/docs
echo   Health      : %API_URL%/api/v1/health
echo.
echo   To stop the app, close both server windows:
echo     - "Quant Equity Lab - API"
echo     - "Quant Equity Lab - Frontend"
echo ============================================================================
echo.
pause
endlocal
