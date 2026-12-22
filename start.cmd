@echo off
cd /d "%~dp0"
docker compose config --quiet || goto error
docker compose build orders gateway || goto error
docker compose up -d --no-build || goto error
docker compose ps
start "" http://127.0.0.1:8080
exit /b
:error
echo Check Docker Desktop and port 8080.
pause
exit /b 1
