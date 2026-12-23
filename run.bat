@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Python not found. Install Python from https://www.python.org/downloads/
  pause
  exit /b 1
)
py -3 -c "import tkinter, PIL.ImageTk, mss, cairo, sv_ttk, pypdfium2" >nul 2>nul
if errorlevel 1 (
  echo Installing required packages...
  py -3 -m pip install -r requirements.txt
  if errorlevel 1 (
    echo Could not install the packages.
    pause
    exit /b 1
  )
)
start "" pyw -3 snip300.py
