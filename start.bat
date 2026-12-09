@echo off
cd /d "%~dp0"

if not exist ".env" (
    echo [seatgrab] .env not found. Run: copy .env.example .env
    exit /b 1
)

echo [seatgrab] starting...
docker compose up -d
if errorlevel 1 (
    echo [seatgrab] FAILED - make sure Docker Desktop is running
    exit /b 1
)

echo [seatgrab] waiting for services...
timeout /t 20 /nobreak >nul

set WEBPORT=8081
for /f "tokens=2 delims==" %%i in ('findstr /b "WEB_PORT=" .env') do set WEBPORT=%%i

echo [seatgrab] ready
echo   Web panel : http://127.0.0.1:%WEBPORT%
echo   API docs  : http://127.0.0.1:%WEBPORT%/api/docs
docker compose ps
