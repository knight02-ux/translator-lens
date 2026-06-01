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
  --windowed ^
  --name TranslatorLens ^
  --paths src ^
  --collect-all argostranslate ^
  src\translator_lens\__main__.py

echo.
echo Build output: dist\TranslatorLens\TranslatorLens.exe
pause
