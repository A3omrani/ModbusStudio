@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Run install.bat first.
  pause
  exit /b 1
)
.venv\Scripts\python.exe -m pip install "pyinstaller>=6.11,<7" || goto fail
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name ModbusStudio --collect-submodules pymodbus main.py || goto fail
echo EXE is in dist\ModbusStudio.exe
pause
exit /b 0
:fail
echo Build failed.
pause
exit /b 1
