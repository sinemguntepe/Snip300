@echo off
rem Makes the setup program: dist\Snip300-Setup-v<version>.exe
rem Needs Python and Inno Setup 7 (https://jrsoftware.org/isinfo.php).
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Python not found. Install Python from https://www.python.org/downloads/
  pause
  exit /b 1
)
set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 7\ISCC.exe"
if not exist "%ISCC%" (
  echo Inno Setup 7 not found. Install it from https://jrsoftware.org/isinfo.php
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
echo Building the program folder...
py -3 -m PyInstaller --noconfirm --onedir --noconsole --name Snip300 --icon assets\snip300.ico --collect-data sv_ttk snip300.py
if errorlevel 1 (
  echo Could not build the program.
  pause
  exit /b 1
)
echo Building the setup program...
"%ISCC%" /Q installer\snip300.iss
if errorlevel 1 (
  echo Could not build the setup program.
  pause
  exit /b 1
)
echo.
echo Done: see %~dp0dist
pause
