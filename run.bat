@echo off
rem pythonw = הפעלה ללא חלון קונסולה.
rem שגיאות נרשמות ל-%APPDATA%\MarcusRedact\app.log
start "" pythonw "%~dp0app.py"
exit
