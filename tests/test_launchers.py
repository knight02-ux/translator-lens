from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_windows_explorer_launcher_exists() -> None:
    launcher = ROOT / "launch_translator_lens.bat"

    assert launcher.exists()
    assert "uv run translator-lens" in launcher.read_text(encoding="utf-8")


def test_pyinstaller_build_script_exists() -> None:
    builder = ROOT / "build_translator_lens_exe.bat"
    content = builder.read_text(encoding="utf-8")

    assert "pyinstaller" in content
    assert "TranslatorLens.spec" in content
    assert "TranslatorLensPortable.exe" in content


def test_pyinstaller_spec_builds_portable_windowed_exe() -> None:
    spec = (ROOT / "TranslatorLens.spec").read_text(encoding="utf-8")

    assert 'name="TranslatorLensPortable"' in spec
    assert "console=False" in spec
    assert "rapidocr_onnxruntime" in spec
