@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-devhub.ps1" %*
set "CODIGO=%ERRORLEVEL%"
if not "%CODIGO%"=="0" pause
exit /b %CODIGO%
