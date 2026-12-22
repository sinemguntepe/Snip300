@echo off
rem Snip300 shortcut: Desktop and Start menu (type "Snip" in search to find it).
rem If you move the folder, run this file again.
setlocal
cd /d "%~dp0"
where pyw >nul 2>nul
if errorlevel 1 (
  echo Python not found. Run run.bat first to set it up.
  exit /b 1
)
powershell -NoProfile -Command "$py=(Get-Command pyw).Source; $dir=(Get-Location).Path; $ws=New-Object -ComObject WScript.Shell; foreach($d in @([Environment]::GetFolderPath('Desktop'),[Environment]::GetFolderPath('Programs'))){ $l=$ws.CreateShortcut((Join-Path $d 'Snip300.lnk')); $l.TargetPath=$py; $l.Arguments='-3 \"' + (Join-Path $dir 'snip300.py') + '\"'; $l.WorkingDirectory=$dir; $l.IconLocation=(Join-Path $dir 'assets\snip300.ico') + ',0'; $l.Description='Snip300 - 300 dpi snip + 1000 dpi basic drawing'; $l.Save(); Write-Host ('Shortcut written: ' + $l.FullName) }"
