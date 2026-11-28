@echo off
rem Build 256bit7.scr and 256bit7.exe (the listener for Alexa runs as the .exe, since Windows runs
rem anything ending .scr as the screensaver): tests first, then one exe, copied. Publishes nothing.
cd /d "%~dp0"
py -m pytest -q tests
if errorlevel 1 (
  echo.
  echo Tests failed. Nothing built.
  exit /b 1
)
rem the listener holds dist\256bit7.exe open; it comes back at the end if Windows starts it at login
taskkill /IM 256bit7.exe /F >nul 2>&1
py -m PyInstaller --noconfirm --clean --onefile --windowed --name 256bit7 --add-data "ui;ui" main.py
if errorlevel 1 (
  echo.
  echo Build failed.
  exit /b 1
)
copy /Y dist\256bit7.exe dist\256bit7.scr >nul
if errorlevel 1 (
  echo.
  echo Built dist\256bit7.exe, but could not replace dist\256bit7.scr: it is probably running.
  echo Close 256bit7's windows, then: copy /Y dist\256bit7.exe dist\256bit7.scr
  exit /b 1
)
reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v "256bit7 listener" >nul 2>&1
if not errorlevel 1 start "" "dist\256bit7.exe" /listen
echo.
echo Built dist\256bit7.scr and dist\256bit7.exe
