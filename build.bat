@echo off
rem Build 256bit7.scr: tests first, then one exe, renamed. Publishes nothing.
cd /d "%~dp0"
py -m pytest -q tests
if errorlevel 1 (
  echo.
  echo Tests failed. Nothing built.
  exit /b 1
)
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
del dist\256bit7.exe
echo.
echo Built dist\256bit7.scr
