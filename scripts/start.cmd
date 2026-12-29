@echo off
setlocal
cd /d "%~dp0.."
set "PATH=%ProgramFiles%\Docker\Docker\resources\bin;%PATH%"
docker info >nul 2>&1
if not errorlevel 1 goto docker_ready
echo Starting Docker Desktop...
start "" "%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
set /a attempts=0
:wait_docker
docker info >nul 2>&1
if not errorlevel 1 goto docker_ready
if %attempts% geq 60 goto docker_failed
set /a attempts+=1 >nul
timeout /t 2 /nobreak >nul
goto wait_docker
:docker_failed
echo Docker did not become ready. Check Docker Desktop and try again.
exit /b 1
:docker_ready
"%ProgramFiles%\Git\bin\bash.exe" scripts/setup
if errorlevel 1 exit /b %errorlevel%
uv run uvicorn roamigo.main:create_app --factory --no-access-log --reload