@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Python not found. Install Python from https://www.python.org/downloads/
  pause
  exit /b 1
)
echo Installing packages...
py -3 -m pip install -r requirements.txt pyinstaller
if errorlevel 1 (
  echo Could not install the packages.
  pause
  exit /b 1
)
echo Building Snip300.exe...
py -3 -m PyInstaller --noconfirm --onefile --noconsole --name Snip300 --icon assets\snip300.ico --collect-data sv_ttk snip300.py
if errorlevel 1 (
  echo Could not build the exe.
  pause
  exit /b 1
)
echo.
echo Done: %~dp0dist\Snip300.exe
pause
