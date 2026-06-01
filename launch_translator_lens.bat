@echo off
setlocal
cd /d "%~dp0"

where uv >nul 2>nul
if errorlevel 1 (
  echo uv was not found on PATH. Install uv or run: python -m translator_lens
  pause
  exit /b 1
)

uv run translator-lens
