@echo off
cd /d "%~dp0"
echo [seatgrab] stopping stack...
docker compose down
echo [seatgrab] stopped
