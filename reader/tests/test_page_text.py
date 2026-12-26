"""Unit tests for page text extraction (PDF text layer with RapidOCR fallback)."""

from pathlib import Path
import cv2
import numpy as np
import pytest

from app.services.page_text import (
    PageWord,
    clean_word_text,
    extract_page_words,
    extract_pdf_raw_words,
    is_valid_xml_char,
    sanitize_xml_string,
)


def test_clean_word_text_removes_private_use_glyphs() -> None:
    assert clean_word_text("Angel\ue0a4") == "Angel"
    assert clean_word_text("\ue0a3Gloria\ue0a2") == "Gloria"
    assert clean_word_text("  Soprano:  ") == "Soprano:"
    assert clean_word_text("\ue050\ue050") == ""


def test_is_valid_xml_char() -> None:
    # Valid characters
    assert is_valid_xml_char("\t") is True
    assert is_valid_xml_char("\n") is True
    assert is_valid_xml_char("\r") is True
    assert is_valid_xml_char("A") is True
    assert is_valid_xml_char("é") is True
    assert is_valid_xml_char("œ") is True
    assert is_valid_xml_char("𝄞") is True

    # Invalid XML 1.0 characters
    assert is_valid_xml_char("\x00") is False
    assert is_valid_xml_char("\x08") is False
    assert is_valid_xml_char("\x0b") is False
    assert is_valid_xml_char("\x0c") is False
    assert is_valid_xml_char("\x1f") is False
    assert is_valid_xml_char("\ufffe") is False
    assert is_valid_xml_char("\uffff") is False
    assert is_valid_xml_char("\ufdd0") is False


def test_clean_word_text_removes_noncharacters_and_xml_control_chars() -> None:
    assert clean_word_text("Tem\ufffeDe") == "TemDe"
    assert clean_word_text("\ufffeGloria\uffff") == "Gloria"
    assert clean_word_text("Chœur\x00\x08") == "Chœur"
    assert clean_word_text("Note\x0b\x0c\x1fSight") == "NoteSight"


def test_sanitize_xml_string() -> None:
    assert sanitize_xml_string("Hello\x00\ufffeWorld\uffff!") == "HelloWorld!"
    assert sanitize_xml_string("Valid Text 123") == "Valid Text 123"


def test_extract_pdf_raw_words_spatial_segmentation() -> None:
    class DummyTextPage:
        def __init__(self, text: str, boxes: list[tuple[float, float, float, float]]):
            self._text = text
            self._boxes = boxes

        def get_text_range(self) -> str:
            return self._text

        def get_charbox(self, index: int) -> tuple[float, float, float, float]:
            return self._boxes[index]

        def close(self) -> None:
            pass

    class DummyPage:
        def __init__(self, tp: DummyTextPage):
            self._tp = tp

        def get_size(self) -> tuple[float, float]:
            return (600.0, 800.0)

        def get_textpage(self) -> DummyTextPage:
            return self._tp

    # Stream: "Tem\ufffeDe" where Tem is at Y=260, \ufffe is a hyphen at Y=264, and De is at Y=246 (line below)
    # Gaudete.pdf coordinate layout simulation:
    text = "Tem\ufffeDe"
    boxes = [
        (120.0, 260.0, 128.0, 270.0),  # T
        (128.0, 260.0, 134.0, 268.0),  # e
        (134.0, 260.0, 144.0, 268.0),  # m
        (147.0, 264.0, 151.0, 265.0),  # \ufffe (hyphen aspect ratio: w=4, h=1)
        (125.0, 246.0, 134.0, 255.0),  # D (Y dropped by 18 pt, X moved back)
        (134.0, 246.0, 140.0, 252.0),  # e
    ]
    page = DummyPage(DummyTextPage(text, boxes))
    raw_words = extract_pdf_raw_words(page)

    assert len(raw_words) == 2
    assert raw_words[0][4] == "Tem-"
    assert raw_words[1][4] == "De"


def test_extract_page_words_with_blank_image(tmp_path: Path) -> None:
    blank_img = np.full((300, 300, 3), 255, dtype=np.uint8)
    img_path = tmp_path / "blank.png"
    cv2.imwrite(str(img_path), blank_img)

    words = extract_page_words(img_path)
    assert words == []


def test_extract_page_words_from_rendered_text_image(tmp_path: Path) -> None:
    # Render an image with clear text: "Soprano"
    img = np.full((400, 800, 3), 255, dtype=np.uint8)
    cv2.putText(img, "Soprano", (50, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.8, (0, 0, 0), 3)
    cv2.putText(img, "Gloria in excelsis", (50, 280), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 0, 0), 3)
    img_path = tmp_path / "test_ocr.png"
    cv2.imwrite(str(img_path), img)

    words = extract_page_words(img_path)
    assert len(words) >= 2
    texts = [w.text for w in words]
    joined = " ".join(texts)
    assert "Soprano" in joined or any("soprano" in t.lower() for t in texts)
    # Check bounding box properties
    for w in words:
        assert w.x1 > w.x0
        assert w.y1 > w.y0
        assert w.confidence > 0.0


def test_same_page_is_only_ocred_once(tmp_path: Path) -> None:
    """Header, lyric and volta detection share one OCR pass, and a changed page is read again."""
    from types import SimpleNamespace
    from unittest.mock import MagicMock, patch

    page = tmp_path / "page.png"
    page.write_bytes(b"first")
    box = [[0, 0], [10, 0], [10, 5], [0, 5]]
    ocr = MagicMock(return_value=SimpleNamespace(txts=("Allegro",), boxes=[box], scores=(0.9,)))

    with patch("app.services.page_text.get_ocr_engine", return_value=ocr):
        first = extract_page_words(page)
        first.clear()  # callers own their list
        assert [w.text for w in extract_page_words(page)] == ["Allegro"]
        assert ocr.call_count == 1

        page.write_bytes(b"changed page")
        extract_page_words(page)
        assert ocr.call_count == 2
