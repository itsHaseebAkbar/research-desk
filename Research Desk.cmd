@echo off
setlocal
set "PYTHONW=%~dp0runtime\python\pythonw.exe"
if not exist "%PYTHONW%" goto :missing_runtime
start "" "%PYTHONW%" -E -s -B "%~dp0app.pyw" %*
exit /b %errorlevel%
:missing_runtime
echo Portable Python not found. Run "py -3 app.pyw" with Python and Tk installed.
pause
exit /b 1

