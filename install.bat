@echo off
rem ---------------------------------------------------------------------------
rem  MarcusRedact installer launcher.
rem
rem  ASCII ONLY -- do not put Hebrew (or any non-ASCII) text in this file.
rem  cmd.exe re-reads a batch file by byte offset while it runs; once "chcp"
rem  changes the code page mid-file, non-ASCII bytes shift those offsets and
rem  the rest of the script is parsed as garbage. All Hebrew text lives in
rem  install.py and in install_help.txt, which are printed by UTF-8 aware tools.
rem ---------------------------------------------------------------------------
chcp 65001 >nul
setlocal
title MarcusRedact Installer
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8

rem Bootstrap interpreter only -- install.py checks the version itself and
rem switches to a supported one if needed. We actually run python rather than
rem probing PATH, so a py launcher with no installed versions is not picked.
set "BOOT="
py -3 -c "import sys" >nul 2>&1 && set "BOOT=py -3"
if not defined BOOT (
  python -c "import sys" >nul 2>&1 && set "BOOT=python"
)

if not defined BOOT (
  echo.
  powershell -NoProfile -Command "Get-Content -LiteralPath '%~dp0install_help.txt' -Encoding UTF8" 2>nul
  if errorlevel 1 (
    echo   Python is not installed on this computer.
    echo   Download Python 3.12 from https://www.python.org/downloads/windows/
    echo   and tick "Add python.exe to PATH" during setup, then run this file again.
  )
  echo.
  pause
  exit /b 1
)

%BOOT% "%~dp0install.py" %*
set RC=%ERRORLEVEL%

echo.
if not "%RC%"=="0" echo   Setup did not finish (exit code %RC%). See the messages above.
pause
exit /b %RC%
