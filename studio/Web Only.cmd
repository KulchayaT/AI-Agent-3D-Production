@echo off
setlocal
cd /d "%~dp0"
where node.exe >nul 2>nul
if errorlevel 1 (
 echo Node.js 20 or newer is required. Please install Node.js and run again.
 pause
 exit /b 1
)
node "Portal\start.js" --web
if errorlevel 1 pause


