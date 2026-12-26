"""Unit tests for volta bracket detection (`1.` / `2.`) and first-page header metadata extraction."""

from pathlib import Path
import xml.etree.ElementTree as ET
import cv2
import numpy as np
import pytest

from app.services.page_text import PageWord
from app.services.preprocessor import extract_first_page_header_metadata
from app.services.score_layout import PageLayout, StaffBox, SystemLayout
from app.services.volta_detector import detect_and_apply_voltas


def _make_two_part_score(num_measures: int, new_system_measures: set[int], repeat_end_measures: set[int]) -> ET.Element:
    root = ET.Element("score-partwise", version="4.0")
    part_list = ET.SubElement(root, "part-list")
    for pid in ("P1", "P2"):
        sp = ET.SubElement(part_list, "score-part", id=pid)
        pn = ET.SubElement(sp, "part-name")
        pn.text = pid

        part = ET.SubElement(root, "part", id=pid)
        for m_num in range(1, num_measures + 1):
            m = ET.SubElement(part, "measure", number=str(m_num))
            if m_num in new_system_measures:
                ET.SubElement(m, "print", **{"new-system": "yes"})
            if m_num == 1:
                attr = ET.SubElement(m, "attributes")
                div = ET.SubElement(attr, "divisions")
                div.text = "4"
                time = ET.SubElement(attr, "time")
                b = ET.SubElement(time, "beats")
                b.text = "6"
                bt = ET.SubElement(time, "beat-type")
                bt.text = "8"
            note = ET.SubElement(m, "note")
            pitch = ET.SubElement(note, "pitch")
            step = ET.SubElement(pitch, "step")
            step.text = "B"
            octv = ET.SubElement(pitch, "octave")
            octv.text = "4"
            dur = ET.SubElement(note, "duration")
            dur.text = "12"
            if m_num in repeat_end_measures:
                bl = ET.SubElement(m, "barline", location="right")
                ET.SubElement(bl, "repeat", direction="backward")
    return root


def test_detect_and_apply_voltas_single_measure_within_system(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify prima (1.) on Measure 8 and seconda (2.) on Measure 9 in System 2 are detected and applied."""
    # 10 measures: System 1 has M1..M5, System 2 has M6..M10; M8 has repeatEnd
    root = _make_two_part_score(num_measures=10, new_system_measures={6}, repeat_end_measures={8})

    layout = PageLayout(
        systems=(
            SystemLayout(
                staves=(
                    StaffBox(part=0, min_x=240.0, max_x=2295.0, min_y=320.0, max_y=380.0),
                    StaffBox(part=1, min_x=240.0, max_x=2295.0, min_y=520.0, max_y=580.0),
                )
            ),
            SystemLayout(
                staves=(
                    StaffBox(part=0, min_x=240.0, max_x=2295.0, min_y=1395.0, max_y=1455.0),
                    StaffBox(part=1, min_x=240.0, max_x=2295.0, min_y=1595.0, max_y=1655.0),
                )
            ),
        )
    )

    # Create synthetic page image with horizontal volta brackets above System 2 top staff (y=1335)
    img = np.full((2000, 2400), 255, dtype=np.uint8)
    # Bracket 1: [1186..1500] at y=1335 with left & right vertical hooks
    img[1335:1338, 1186:1500] = 0
    img[1335:1370, 1186:1189] = 0
    img[1335:1370, 1497:1500] = 0
    # Bracket 2: [1535..1849] at y=1335 with left vertical hook only
    img[1335:1338, 1535:1849] = 0
    img[1335:1370, 1535:1538] = 0

    img_path = tmp_path / "page_1.png"
    cv2.imwrite(str(img_path), img)

    monkeypatch.setattr(
        "app.services.volta_detector.extract_page_words",
        lambda *a, **kw: [
            PageWord(text="1.", x0=1202.0, y0=1352.0, x1=1228.0, y1=1383.0),
            PageWord(text="2.", x0=1548.0, y0=1352.0, x1=1578.0, y1=1383.0),
        ],
    )

    changes = detect_and_apply_voltas(root, image_path=img_path, layout=layout)
    assert changes > 0

    for pid in ("P1", "P2"):
        m8 = root.find(f".//part[@id='{pid}']/measure[@number='8']")
        assert m8 is not None
        e1_start = m8.find("barline[@location='left']/ending[@number='1'][@type='start']")
        e1_stop = m8.find("barline[@location='right']/ending[@number='1'][@type='stop']")
        assert e1_start is not None and e1_start.text == "1."
        assert e1_stop is not None
        assert m8.find("barline[@location='right']/repeat[@direction='backward']") is not None

        m9 = root.find(f".//part[@id='{pid}']/measure[@number='9']")
        assert m9 is not None
        e2_start = m9.find("barline[@location='left']/ending[@number='2'][@type='start']")
        e2_disc = m9.find("barline[@location='right']/ending[@number='2'][@type='discontinue']")
        assert e2_start is not None and e2_start.text == "2."
        assert e2_disc is not None


def test_detect_and_apply_voltas_multi_measure_across_system_break(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify multi-measure prima (1.) spanning Measures 5-6 in System 1 and seconda (2.) on Measure 7 in System 2."""
    # 11 measures: System 1 has M1..M6 (M6 has repeatEnd), System 2 has M7..M11
    root = _make_two_part_score(num_measures=11, new_system_measures={7}, repeat_end_measures={6})

    layout = PageLayout(
        systems=(
            SystemLayout(
                staves=(
                    StaffBox(part=0, min_x=247.0, max_x=2295.0, min_y=331.0, max_y=390.0),
                    StaffBox(part=1, min_x=247.0, max_x=2295.0, min_y=531.0, max_y=590.0),
                )
            ),
            SystemLayout(
                staves=(
                    StaffBox(part=0, min_x=247.0, max_x=2295.0, min_y=1390.0, max_y=1448.0),
                    StaffBox(part=1, min_x=247.0, max_x=2295.0, min_y=1590.0, max_y=1648.0),
                )
            ),
        )
    )

    img = np.full((2000, 2400), 255, dtype=np.uint8)
    # System 1 Bracket 1 spanning M5..M6: [1808..2294] at y=271
    img[271:274, 1808:2294] = 0
    img[271:306, 1808:1811] = 0
    # System 2 Bracket 2 over M7: [796..1062] at y=1330
    img[1330:1333, 796:1062] = 0
    img[1330:1365, 796:799] = 0

    img_path = tmp_path / "page_3.png"
    cv2.imwrite(str(img_path), img)

    monkeypatch.setattr(
        "app.services.volta_detector.extract_page_words",
        lambda *a, **kw: [
            PageWord(text="1.", x0=1825.0, y0=288.0, x1=1851.0, y1=320.0),
            PageWord(text="2.", x0=809.0, y0=1347.0, x1=839.0, y1=1378.0),
        ],
    )

    changes = detect_and_apply_voltas(root, image_path=img_path, layout=layout)
    assert changes > 0

    for pid in ("P1", "P2"):
        m5 = root.find(f".//part[@id='{pid}']/measure[@number='5']")
        m6 = root.find(f".//part[@id='{pid}']/measure[@number='6']")
        m7 = root.find(f".//part[@id='{pid}']/measure[@number='7']")
        assert m5 is not None and m6 is not None and m7 is not None

        # Prima volta starts on M5 and stops on M6 (at the repeatEnd)
        assert m5.find("barline[@location='left']/ending[@number='1'][@type='start']") is not None
        assert m6.find("barline[@location='right']/ending[@number='1'][@type='stop']") is not None
        # Seconda volta starts on M7 (System 2)
        assert m7.find("barline[@location='left']/ending[@number='2'][@type='start']") is not None
        assert m7.find("barline[@location='right']/ending[@number='2'][@type='discontinue']") is not None


def test_extract_first_page_header_metadata_recovers_title_composer_arranger(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify first-page header above System 1 extracts centered title and right-aligned composer/arranger."""
    layout = PageLayout(
        systems=(
            SystemLayout(
                staves=(StaffBox(part=0, min_x=247.0, max_x=2295.0, min_y=320.0, max_y=380.0),)
            ),
        )
    )
    monkeypatch.setattr(
        "app.services.page_text.extract_page_words",
        lambda *a, **kw: [
            PageWord(text="THE", x0=867.0, y0=54.0, x1=1040.0, y1=119.0),
            PageWord(text="BELLS", x0=1071.0, y0=54.0, x1=1588.0, y1=119.0),
            PageWord(text="OF", x0=836.0, y0=159.0, x1=960.0, y1=221.0),
            PageWord(text="THE", x0=987.0, y0=158.0, x1=1110.0, y1=221.0),
            PageWord(text="MORNING", x0=1137.0, y0=158.0, x1=1643.0, y1=237.0),
            PageWord(text="Zoë", x0=1974.0, y0=161.0, x1=2127.0, y1=197.0),
            PageWord(text="Example", x0=2141.0, y0=162.0, x1=2302.0, y1=197.0),
            PageWord(text="Arm:", x0=1897.0, y0=218.0, x1=2009.0, y1=253.0),
            PageWord(text="Noël", x0=2026.0, y0=218.0, x1=2118.0, y1=253.0),
            PageWord(text="Sample", x0=2133.0, y0=219.0, x1=2303.0, y1=253.0),
        ],
    )
    meta = extract_first_page_header_metadata(tmp_path / "page_1.png", layout=layout)
    assert meta["title"] == "THE BELLS OF THE MORNING"
    assert meta["composer"] == "Zoë Example"
    assert meta["arranger"] == "Noël Sample"


def test_detect_and_apply_voltas_ignores_unlabeled_noise_without_numbers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify that horizontal lines with hooks but no '1.'/'2.' labels do NOT infer repeats or create false voltas."""
    # Score with 8 measures, no repeats
    root = _make_two_part_score(num_measures=8, new_system_measures={5}, repeat_end_measures=set())

    layout = PageLayout(
        systems=(
            SystemLayout(
                staves=(
                    StaffBox(part=0, min_x=240.0, max_x=2295.0, min_y=320.0, max_y=380.0),
                    StaffBox(part=1, min_x=240.0, max_x=2295.0, min_y=520.0, max_y=580.0),
                )
            ),
            SystemLayout(
                staves=(
                    StaffBox(part=0, min_x=240.0, max_x=2295.0, min_y=1395.0, max_y=1455.0),
                    StaffBox(part=1, min_x=240.0, max_x=2295.0, min_y=1595.0, max_y=1655.0),
                )
            ),
        )
    )

    img = np.full((2000, 2400), 255, dtype=np.uint8)
    # Spurious horizontal segments above System 2 (resembling slurs/beams or graphical artifacts)
    img[1335:1338, 394:611] = 0
    img[1335:1370, 394:397] = 0
    img[1335:1370, 608:611] = 0

    img[1350:1353, 889:1078] = 0
    img[1350:1385, 889:892] = 0

    img_path = tmp_path / "page_noise.png"
    cv2.imwrite(str(img_path), img)

    # OCR returns no volta numbers
    monkeypatch.setattr(
        "app.services.volta_detector.extract_page_words",
        lambda *a, **kw: [
            PageWord(text="cuan", x0=400.0, y0=1400.0, x1=450.0, y1=1430.0),
            PageWord(text="do", x0=460.0, y0=1400.0, x1=490.0, y1=1430.0),
        ],
    )

    changes = detect_and_apply_voltas(root, image_path=img_path, layout=layout)
    # Must NOT create any endings or repeats
    assert changes == 0
    assert len(root.findall(".//ending")) == 0
    assert len(root.findall(".//repeat")) == 0

