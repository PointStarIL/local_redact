@echo off
rem ---------------------------------------------------------------------------
rem  MarcusRedact - MCP launcher for the Claude plugin (client cards).
rem
rem  Claude Code starts this file (see ..\.mcp.json). It reads the pointer the
rem  app writes on every start, %APPDATA%\MarcusRedact\mcp_launch.json, and runs
rem  the app's own MCP server ("app.py --mcp") on the same stdin/stdout.
rem  No network, no API key, no token: the encrypted clients.db is opened with
rem  the Windows DPAPI of the same user, exactly like the app itself.
rem
rem  ASCII only (cmd.exe code page). Keep CRLF line endings (.gitattributes).
rem ---------------------------------------------------------------------------
setlocal
set "MR_LAUNCH=%APPDATA%\MarcusRedact\mcp_launch.json"
if not exist "%MR_LAUNCH%" (
  echo MarcusRedact: "%MR_LAUNCH%" was not found. Open MarcusRedact once ^(or run install.bat^), then restart Claude. 1>&2
  exit /b 1
)
set "MR_CWD="
set "MR_CMD="
rem PowerShell only parses the JSON. Its stdin is NUL so it never eats MCP messages.
for /f "usebackq tokens=1,* delims=|" %%A in (`powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "$j = Get-Content -LiteralPath $env:MR_LAUNCH -Raw -Encoding UTF8 | ConvertFrom-Json; $a = @($j.args | ForEach-Object { '\"' + $_ + '\"' }) -join ' '; [Console]::Out.Write($j.cwd + '|\"' + $j.command + '\" ' + $a)" ^<NUL`) do (
  set "MR_CWD=%%A"
  set "MR_CMD=%%B"
)
if not defined MR_CMD (
  echo MarcusRedact: could not read "%MR_LAUNCH%". Open MarcusRedact once to rewrite it. 1>&2
  exit /b 1
)
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PYTHONUNBUFFERED=1"
if exist "%MR_CWD%\" cd /d "%MR_CWD%"
%MR_CMD%
exit /b %ERRORLEVEL%
