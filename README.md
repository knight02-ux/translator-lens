# Translator Lens

Translator Lens is a Windows desktop translation overlay for text on screen. Move the window over a manga page, comic panel, game screenshot, or other image text, press **Translate**, and the app replaces detected text regions with white translated text patches while leaving the artwork visible around them.

Version: `1.0.0`

## Features

- One resizable always-on-top Windows window with controls above the capture area.
- Manual scan flow: resize over the target text, press **Translate**, then review the overlay.
- Adaptive OCR with RapidOCR plus Tesseract fallback/candidate scoring.
- Online no-key translation through Google web translation via `deep-translator`.
- Optional offline translation through Argos Translate models.
- Source-language dropdown with Auto Detect and common OCR/translation languages.
- Target-language dropdown for English, French, Spanish, German, Italian, Portuguese, Chinese, Japanese, Korean, Arabic, Hindi, Russian, and Ukrainian.
- Overlay text automatically shrinks and wraps to stay inside each white patch.
- Duplicate translation cache for repeated scans.
- No OpenAI API key required.

## Install And Run

From this folder:

```bash
uv sync --extra dev
uv run pytest
uv run translator-lens
```

You can also double-click:

```text
launch_translator_lens.bat
```

## How To Use

1. Launch the app.
2. Select the source language, or leave it as **Auto Detect** for RapidOCR plus web translation.
3. Select the target language.
4. Move and resize the app so the bordered capture area covers the text.
5. Press **Translate**.
6. Use **Clear** to remove translated patches and return to positioning mode.

The app briefly hides itself during capture so it does not OCR its own border, controls, or previous translated patches.

## Translation Modes

Adaptive OCR mode:

- RapidOCR detects text and rough text regions.
- Tesseract is also tried when useful language data is installed.
- The app scores OCR candidates from multiple preprocessing passes and keeps the best result.
- Auto Detect can tag Japanese or Spanish text blocks so translation uses the right source language.
- Google web translation translates detected text.
- This requires network access, but no application API key.

Spanish mode:

- Spanish uses RapidOCR when available.
- If `spa.traineddata` is installed, Tesseract can contribute Spanish-specific OCR candidates.
- If `spa.traineddata` is missing but `eng.traineddata` is installed, English Tesseract OCR remains a fallback for Latin text.
- Click **Install OCR Data** while Spanish is selected to download `spa.traineddata` into the app's local data folder.

Japanese mode:

- **Japanese Horizontal** and **Japanese Vertical Manga** use Tesseract, not RapidOCR.
- Install `jpn.traineddata` for horizontal Japanese.
- Install `jpn_vert.traineddata` for vertical manga text.
- Click **Install OCR Data** while a Japanese source mode is selected to download the required OCR file into the app's local data folder.
- If those files are missing, the app reports the missing OCR language instead of falling back to poor RapidOCR output.

Important limitation:

- This is a strong local OCR pipeline, not Google's cloud/camera OCR model. Google-level accuracy generally requires large proprietary trained models, camera-specific image enhancement, and large multilingual training data. Translator Lens improves local results with multiple OCR engines, preprocessing, language routing, and cleanup while staying runnable on this Windows project.

Offline fallback:

- Install Tesseract OCR separately if RapidOCR is unavailable or unsuitable.
- Install Argos language models with **Install Translation Model** for fully offline translation.

## Optional Tesseract Setup

Install Tesseract OCR on Windows:

```bash
winget install UB-Mannheim.TesseractOCR
```

Restart your terminal or app so `tesseract.exe` is on `PATH`. If needed, add:

```text
C:\Program Files\Tesseract-OCR
```

For Spanish and Japanese OCR, install these Tesseract traineddata files:

```text
spa.traineddata
jpn.traineddata
jpn_vert.traineddata
```

Place them in:

```text
C:\Program Files\Tesseract-OCR\tessdata
```

## Portable Single-File App

From this folder:

```bat
build_translator_lens_exe.bat
```

The portable executable is produced at:

```text
dist\TranslatorLensPortable.exe
```

This is a single-file Windows app bundle. It is large because it includes Python, RapidOCR, ONNX Runtime, OpenCV, and translation dependencies. Build outputs are intentionally ignored by git.

## Troubleshooting

- **No OCR text detected**: make the capture area tighter around the source text and try again.
- **Text is translated oddly**: OCR may have merged or missed letters in stylized fonts. Try a larger capture region or explicit source language.
- **Tesseract language missing**: click **Install OCR Data** or install the required `.traineddata` file into the Tesseract `tessdata` folder.
- **Offline model missing**: click **Install Translation Model** for the selected source and target pair.
- **Google translation fails**: check network access, or install/use Argos models for offline translation.

## Project Layout

```text
src/translator_lens/
  app.py          Tkinter app and integrated capture area
  capture.py      screen capture
  config.py       local config persistence
  geometry.py     rectangle helpers
  history.py      JSONL translation history
  languages.py    language labels and code mappings
  ocr.py          RapidOCR and Tesseract adapters
  pipeline.py     capture -> OCR -> translation -> overlay orchestration
  render.py       overlay patch layout and text fitting
  text.py         OCR text cleanup
  translation.py  Google web translation and Argos fallback
tests/
```
