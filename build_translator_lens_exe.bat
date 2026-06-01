@echo off
setlocal
cd /d "%~dp0"

where uv >nul 2>nul
if errorlevel 1 (
  echo uv was not found on PATH. Install uv first.
  pause
  exit /b 1
)

uv run pyinstaller ^
  --noconfirm ^
  --clean ^
  TranslatorLens.spec

echo.
echo Portable build output: dist\TranslatorLensPortable.exe
pause
