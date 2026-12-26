@echo off
cd /d "%~dp0"
set "PY=py -3"
%PY% --version >nul 2>&1 && goto found
set "PY=python"
%PY% --version >nul 2>&1 && goto found
echo Python not found. Install it from https://www.python.org/downloads/
echo and tick "Add python.exe to PATH" in the installer.
pause
exit /b 1

:found
%PY% -c "import psutil" >nul 2>&1 && goto run
echo Installing psutil, first run only...
%PY% -m pip install -r requirements.txt && goto run
echo Install failed. Check that you are online, then try again.
pause
exit /b 1

:run
%PY% app.py
pause
