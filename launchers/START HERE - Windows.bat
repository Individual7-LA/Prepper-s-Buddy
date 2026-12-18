@echo off
title Prepper's Buddy
cd /d "%~dp0app"
set "PY="
py -3.12 -c "1" >nul 2>&1 && set "PY=py -3.12" && set "PYW=pyw -3.12"
if not defined PY py -3 -c "import sys;assert sys.version_info>=(3,9)" >nul 2>&1 && set "PY=py -3" && set "PYW=pyw -3"
if not defined PY python -c "import sys;assert sys.version_info>=(3,9)" >nul 2>&1 && set "PY=python" && set "PYW=pythonw"
if not defined PY goto nopython

if not exist "%~dp0app\.shortcut-made" (
  powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Prepper''s Buddy.lnk'); $s.TargetPath='%~f0'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%SystemRoot%\System32\shell32.dll,47'; $s.WindowStyle=7; $s.Save()" && echo.>"%~dp0app\.shortcut-made"
)
start "" %PYW% buddy.py
exit /b

:nopython
echo.
echo  Prepper's Buddy needs Python (free) to run.
echo.
choice /M " Install Python 3.12 now"
if errorlevel 2 (
  echo  Get it from https://www.python.org/downloads/ then double-click START HERE again.
  pause
  exit /b
)
winget install -e --id Python.Python.3.12
echo.
echo  When Python finishes installing, double-click START HERE again.
pause
