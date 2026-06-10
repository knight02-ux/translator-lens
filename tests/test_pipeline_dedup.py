"""Tests for non-UI logic in app.py components."""

from translator_lens.geometry import Rect
from translator_lens.ocr import OcrTextBlock
from translator_lens.pipeline import BlockDuplicateSuppressor, BlockTranslationCache


def test_block_duplicate_suppressor_uses_center_bucket() -> None:
    from translator_lens.pipeline import _rect_key

    # Blocks at (10,10) and (22,22) with the same size should map
    # to different buckets (fix for the 12px bucket bug).
    rect_a = Rect(10, 10, 10, 10)
    rect_b = Rect(22, 22, 10, 10)

    key_a = _rect_key(rect_a)
    key_b = _rect_key(rect_b)

    # With 48px bucketing and center-based hashing, these should
    # differ because the centers are far enough apart.
    assert key_a != key_b


def test_block_duplicate_suppressor_groups_nearby_blocks() -> None:
    from translator_lens.pipeline import _rect_key

    # Blocks near each other should map to the same bucket.
    rect_a = Rect(100, 100, 140, 120)
    rect_b = Rect(105, 105, 145, 125)

    key_a = _rect_key(rect_a)
    key_b = _rect_key(rect_b)

    assert key_a == key_b


def test_block_translation_cache_key_includes_text() -> None:
    cache = BlockTranslationCache()
    block1 = OcrTextBlock(
        text="hello world",
        rect=Rect(0, 0, 50, 20),
        confidence=90,
        language="eng",
    )
    block2 = OcrTextBlock(
        text="hello earth",
        rect=Rect(0, 0, 50, 20),
        confidence=90,
        language="eng",
    )

    cache.put(block1, "en", "es", "hola mundo")
    # Same rect but different text should NOT hit the cache.
    assert cache.get(block2, "en", "es") is None
    # Same text should hit.
    assert cache.get(block1, "en", "es") == "hola mundo"


def test_block_translation_cache_different_languages() -> None:
    cache = BlockTranslationCache()
    block = OcrTextBlock(
        text="hello",
        rect=Rect(0, 0, 50, 20),
        confidence=90,
        language="eng",
    )

    cache.put(block, "en", "es", "hola")
    # Different target language should NOT hit.
    assert cache.get(block, "en", "fr") is None
    assert cache.get(block, "en", "es") == "hola"


def test_block_translation_cache_empty_text_not_cached() -> None:
    cache = BlockTranslationCache()
    block = OcrTextBlock(
        text="",
        rect=Rect(0, 0, 50, 20),
        confidence=90,
        language="eng",
    )

    cache.put(block, "en", "es", "hola")
    # Empty text should not be cached (per the "if normalized" guard).
    assert cache.get(block, "en", "es") is None
