@echo off
setlocal
cd /d "%~dp0"
echo Starting TS-Researcher (frontend + backend + MySQL + Milvus)...
docker compose -f deploy/docker-compose.yml up -d --build
if errorlevel 1 (
  echo.
  echo Startup failed. Make sure Docker Desktop is running.
  pause
  exit /b 1
)
echo.
echo All services are starting. First run may take a few minutes to pull images.
echo Open http://localhost once the containers are healthy.
echo To stop:  docker compose -f deploy/docker-compose.yml down
pause
