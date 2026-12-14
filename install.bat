@echo off
cd /d "%~dp0"
py -3.12 -m venv .venv || goto fail
.venv\Scripts\python.exe -m pip install --upgrade pip || goto fail
.venv\Scripts\python.exe -m pip install -r requirements.txt || goto fail
echo Installation complete. Double-click start.bat.
pause
exit /b 0
:fail
echo Installation failed. Install 64-bit Python 3.12 and check Internet access.
pause
exit /b 1
