@echo off
rem ---------------------------------------------------------------------------
rem  MarcusRedact - one-click setup for a new, clean Windows PC.
rem
rem  Double-click this file. It runs setup-new-pc.ps1, which installs Python,
rem  Git and Tesseract (with Hebrew), downloads the app from GitHub as a git
rem  copy (so the in-app auto-update works), and asks for the secrets
rem  (RunPod key etc.), which are stored only in %APPDATA%\MarcusRedact\.env.
rem
rem  This file can be copied ALONE to a new PC: if setup-new-pc.ps1 is not next
rem  to it, the script is downloaded from GitHub.
rem
rem  Optional: set MR_BRANCH=<branch> before running to install a test branch.
rem
rem  ASCII ONLY -- see the note at the top of install.bat for why.
rem ---------------------------------------------------------------------------
setlocal
title MarcusRedact - new PC setup
if "%MR_BRANCH%"=="" set "MR_BRANCH=main"

set "PS1=%~dp0setup-new-pc.ps1"
if exist "%PS1%" goto run

set "PS1=%TEMP%\MarcusRedact-setup-new-pc.ps1"
echo.
echo   Downloading the setup script from GitHub (branch %MR_BRANCH%)...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol='Tls12'; Invoke-WebRequest -UseBasicParsing -Uri ('https://raw.githubusercontent.com/PointStarIL/local_redact/' + $env:MR_BRANCH + '/setup-new-pc.ps1') -OutFile $env:PS1"
if errorlevel 1 goto dlfail

:run
powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%" -Branch "%MR_BRANCH%" %*
set RC=%ERRORLEVEL%
echo.
if not "%RC%"=="0" echo   Setup did not finish (exit code %RC%). See the messages above.
pause
exit /b %RC%

:dlfail
echo.
echo   Could not download the setup script. Check the internet connection and try again.
pause
exit /b 1
