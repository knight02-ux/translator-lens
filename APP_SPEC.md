# Translator Lens App Spec

Version: `1.0.0`

## Product idea
Translator Lens is a Windows desktop app for screen-text translation. It behaves like a Google-Lens-style overlay inside one resizable window: controls stay at the top, the context area below is placed over text, and the app captures/OCRs/translates that lower area before drawing only translated text patches there.

## Target platform
- Windows 10/11 desktop.
- Python prototype is acceptable.
- No OpenAI API key is required.
- Local runtime can use offline OCR/translation, but online no-key translation is allowed for better accuracy.
- App can be launched from Windows Explorer with `launch_translator_lens.bat`.
- A PyInstaller build script should produce a portable single-file executable at `dist\TranslatorLensPortable.exe`.

## Core user workflow
1. Launch the app with `uv run translator-lens` or by double-clicking `launch_translator_lens.bat`.
2. One resizable always-on-top window appears with controls at the top and a bordered capture/context area below.
3. User selects a source mode, such as Japanese Vertical Manga, and a target language, such as English.
4. If using offline Argos and the model is missing, user clicks Install Translation Model once for that language pair.
5. User moves/resizes the app so the lower capture area covers manga or other text.
6. User presses Translate. The app hides the window, screenshots the exact lower capture area, OCRs/translates, and redraws only white translated text patches.

## Required controls
- Source dropdown: Auto Detect, English, French, Spanish, German, Italian, Portuguese, Chinese Simplified, Chinese Traditional, Japanese Horizontal, Japanese Vertical Manga, Korean, Arabic, Hindi, Russian, Ukrainian.
- Target dropdown: English, French, Spanish, German, Italian, Portuguese, Chinese Simplified, Chinese Traditional, Japanese, Korean, Arabic, Hindi, Russian, Ukrainian.
- Translate button for an explicit scan.
- Clear button to remove translated patches and return to positioning mode.
- Install Translation Model button for one-time Argos model setup.
- Install OCR Data button for one-time Tesseract Spanish/Japanese traineddata setup.
- Show Border toggle for showing the capture-area border.
- Status label for OCR/model/runtime messages.

## Lens behavior
- The lower context area inside the single app window defines the capture area.
- The app window must be movable and resizable with normal Windows controls.
- In translate mode, the context area should be visually transparent except for translated text patches.
- Non-text artwork must not be drawn, filtered, blurred, darkened, or replaced by the app.
- Before capture, the whole app hides so OCR does not capture previous translations, the border, or the controls.
- Capture should use the current lower context-area bounds exactly.
- Captures should run only when the user presses Translate, so OCR/translation cannot lock the app in a loop.

## OCR behavior
- Use RapidOCR for stylized Latin/comic text.
- Use adaptive OCR candidate selection: run conservative preprocessing variants, try available language-specific OCR routes, score candidates, and keep the best positioned text blocks.
- RapidOCR cleanup should group caption lines, repair common missing spaces, and ignore decorative text, app UI, watermarks, clock numerals, and prior overlay patches where practical.
- Spanish should be supported through RapidOCR plus `spa.traineddata` when installed, with English OCR fallback for Latin-script text when Spanish traineddata is unavailable.
- Auto Detect should tag obvious Japanese and Spanish OCR blocks so translation can use `ja` or `es` instead of generic auto where possible.
- Japanese Horizontal and Japanese Vertical Manga must use Tesseract `jpn` / `jpn_vert`; do not fall back to RapidOCR for Japanese.
- Fall back to pytesseract with the locally installed Tesseract binary when RapidOCR is unavailable.
- Detect Tesseract at PATH or default Windows install folders.
- Detect installed `.traineddata` files and show clear messages when required language data is missing.
- Japanese Horizontal uses `jpn.traineddata`.
- Japanese Vertical Manga uses `jpn_vert.traineddata`.
- Spanish uses `spa.traineddata` when installed.
- OCR data installation downloads supported `.traineddata` files into the app's local data folder and refreshes OCR language detection.
- Latin-script languages can use English OCR fallback when their traineddata is unavailable.
- OCR should return positioned text blocks for overlay placement.

## Translation behavior
- Use Google web translation through `deep-translator` as the online default.
- Use Argos Translate as the offline translator.
- Translation model installation can download once when the user clicks Install Translation Model.
- If an offline model is missing, show a clear status and do not draw misleading translation patches.
- Repeated OCR text should reuse cached translations so repeated refreshes do not cause model churn or disappearing patches.

## Prototype limitations
- Tesseract OCR and `.traineddata` files are external dependencies.
- Google Camera / Google Lens OCR quality is a target behavior, not a strict guarantee; matching it exactly would require proprietary camera preprocessing and large trained models not bundled in this local app.
- Tesseract manga OCR quality depends on source image resolution, bubble contrast, font, and whether the right Tesseract model is installed.
- Google web translation requires network access and may be less literary than model-based translation.
- White patch placement is approximate and depends on OCR block geometry.
- The `.exe` build is provided through PyInstaller, not a full installer.
- Click-through overlay behavior is best-effort via Windows layered-window flags.
- The portable executable is expected to be large because it bundles OCR and native runtime dependencies.

## Verification expectations
- Unit tests for language mapping, traineddata detection, OCR block grouping, RapidOCR cleanup, duplicate translation caching, translator behavior, overlay patch layout, launcher/build scripts, capture geometry, and capture hide/restore behavior.
- Import/static check should pass.
- App should have runnable entrypoints: `uv run translator-lens` and `launch_translator_lens.bat`.
- If RapidOCR, Tesseract, traineddata, or Argos models are absent, the app should report the issue clearly and keep running.
