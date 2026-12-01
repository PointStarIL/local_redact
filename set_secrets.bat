@echo off
rem ---------------------------------------------------------------------------
rem  MarcusRedact - enter or change the secrets (RunPod endpoint + API key,
rem  optional Mistral key). They are saved only to %APPDATA%\MarcusRedact\.env,
rem  outside the code folder, so they never reach git.
rem
rem  ASCII ONLY -- see the note at the top of install.bat for why.
rem ---------------------------------------------------------------------------
chcp 65001 >nul
setlocal
title MarcusRedact - secrets
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
if not exist "%~dp0.venv\Scripts\python.exe" (
  echo.
  echo   Not installed yet - run install.bat or setup-new-pc.bat first.
  echo.
  pause
  exit /b 1
)
"%~dp0.venv\Scripts\python.exe" "%~dp0install.py" --secrets
echo.
pause
