@echo off
REM Double-click to start Art Lister on Windows.
title Art Lister
cd /d "%~dp0"

where uv >nul 2>nul
if errorlevel 1 (
  if exist "%USERPROFILE%\.local\bin\uv.exe" (
    set "PATH=%USERPROFILE%\.local\bin;%PATH%"
  ) else (
    echo First-time setup: installing the helper that runs Art Lister. This takes a minute...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
    set "PATH=%USERPROFILE%\.local\bin;%PATH%"
  )
)

uv run --python 3.12 -m art_lister
if errorlevel 1 (
  echo.
  echo Art Lister stopped with a problem. Please take a photo of this window and send it to whoever set it up.
  pause
)
