import xml.etree.ElementTree as ET
from pathlib import Path
import pytest

from app.services.lyrics_extractor import (
    _clean_word,
    _word_to_syllables,
    disambiguate_names,
    enrich_musicxml_with_lyrics,
    extract_lyrics_and_voices_from_pdf,
)

SAMPLE_SCORE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="3.1">
  <part-list>
    <score-part id="P1">
      <part-name>Voice</part-name>
    </score-part>
    <score-part id="P2">
      <part-name>Voice</part-name>
    </score-part>
  </part-list>
  <part id="P1">
    <measure number="1">
      <note><pitch><step>C</step><octave>4</octave></pitch><duration>2</duration></note>
      <note><pitch><step>D</step><octave>4</octave></pitch><duration>2</duration></note>
      <note><rest/><duration>4</duration></note>
    </measure>
  </part>
  <part id="P2">
    <measure number="1">
      <note><pitch><step>E</step><octave>3</octave></pitch><duration>4</duration></note>
    </measure>
  </part>
</score-partwise>
"""


def test_clean_word_strips_music_glyphs():
    assert _clean_word("Angel\ue0a4") == "Angel"
    assert _clean_word("\ue0a3Gloria\ue0a2") == "Gloria"
    assert _clean_word("SimpleWord") == "SimpleWord"


def test_enrich_musicxml_with_lyrics_and_voices(tmp_path: Path):
    score_file = tmp_path / "score.musicxml"
    score_file.write_text(SAMPLE_SCORE_XML, encoding="utf-8")

    lyrics_by_voice = {
        0: ["An", "gel"],
        1: ["Glo", "ria"],
    }
    voice_names = ["Soprano", "Bass"]

    enrich_musicxml_with_lyrics(score_file, lyrics_by_voice, voice_names)

    tree = ET.parse(score_file)
    root = tree.getroot()

    # Verify part names were updated
    score_parts = root.findall(".//score-part")
    assert score_parts[0].findtext("part-name") == "Soprano"
    assert score_parts[1].findtext("part-name") == "Bass"

    # Verify lyrics on Part 1
    p1_notes = root.findall(".//part[@id='P1']//note")
    assert len(p1_notes) == 3
    # Note 1 has lyric "An"
    lyric1 = p1_notes[0].find("lyric")
    assert lyric1 is not None
    assert lyric1.findtext("text") == "An"
    # Note 2 has lyric "gel"
    lyric2 = p1_notes[1].find("lyric")
    assert lyric2 is not None
    assert lyric2.findtext("text") == "gel"
    # Rest has no lyric
    assert p1_notes[2].find("lyric") is None

    # Verify lyric on Part 2
    p2_notes = root.findall(".//part[@id='P2']//note")
    assert len(p2_notes) == 1
    assert p2_notes[0].find("lyric").findtext("text") == "Glo"


def test_disambiguate_names():
    assert disambiguate_names(["Soprano", "Alto", "Tenor", "Bass"]) == ["Soprano", "Alto", "Tenor", "Bass"]
    assert disambiguate_names(["Soprano", "Alto", "Tenor", "Tenor", "Bass"]) == [
        "Soprano", "Alto", "Tenor 1", "Tenor 2", "Bass"
    ]
    assert disambiguate_names(["Voice", "Voice", "Voice"]) == ["Voice 1", "Voice 2", "Voice 3"]


def test_enrich_musicxml_with_syllabic_tags(tmp_path: Path):
    score_file = tmp_path / "score_syllabic.musicxml"
    score_file.write_text(SAMPLE_SCORE_XML, encoding="utf-8")

    lyrics_by_voice = {
        0: [("won", "begin"), ("der", "middle"), ("ful", "middle"), ("ly", "end")],
    }
    voice_names = ["Soprano", "Alto"]

    enrich_musicxml_with_lyrics(score_file, lyrics_by_voice, voice_names)

    tree = ET.parse(score_file)
    root = tree.getroot()
    p1_notes = root.findall(".//part[@id='P1']//note")

    # Note 0: won (begin)
    lyr0 = p1_notes[0].find("lyric")
    assert lyr0 is not None
    assert lyr0.findtext("syllabic") == "begin"
    assert lyr0.findtext("text") == "won"

    # Note 1: der (middle)
    lyr1 = p1_notes[1].find("lyric")
    assert lyr1 is not None
    assert lyr1.findtext("syllabic") == "middle"
    assert lyr1.findtext("text") == "der"


def test_extract_lyrics_and_voices_with_layout(tmp_path: Path):
    from app.services.score_layout import PageLayout, StaffBox, SystemLayout
    from app.services.lyrics_extractor import extract_lyrics_and_voices
    import numpy as np
    import cv2

    img = np.full((600, 800, 3), 255, dtype=np.uint8)
    # Left margin labels
    cv2.putText(img, "Soprano", (20, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)
    cv2.putText(img, "Alto", (20, 350), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)

    # Lyrics under staff 0 (y ~ 220)
    cv2.putText(img, "Gloria", (250, 220), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)
    # Lyrics under staff 1 (y ~ 420)
    cv2.putText(img, "Amen", (250, 420), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)

    img_path = tmp_path / "page_layout_test.png"
    cv2.imwrite(str(img_path), img)

    # Define system layout
    staff0 = StaffBox(part=0, min_x=200.0, max_x=700.0, min_y=120.0, max_y=180.0)
    staff1 = StaffBox(part=1, min_x=200.0, max_x=700.0, min_y=320.0, max_y=380.0)
    layout = PageLayout(systems=(SystemLayout(staves=(staff0, staff1)),))

    lyrics, voices = extract_lyrics_and_voices(img_path, layout=layout)

    assert voices == ["Soprano", "Alto"]
    assert 0 in lyrics and 1 in lyrics
    assert any("Gloria" in str(s) for s in lyrics[0])
    assert any("Amen" in str(s) for s in lyrics[1])


def test_word_to_syllables_multi_word_and_hyphenation():
    # Multi-word phrase without hyphens must be split into separate single words
    res = _word_to_syllables("To hear the birds")
    assert res == [("To", "single"), ("hear", "single"), ("the", "single"), ("birds", "single")]

    # Multi-word with hyphenation
    res = _word_to_syllables("from heav-")
    assert res == [("from", "single"), ("heav", "begin")]

    res = _word_to_syllables("-en")
    assert res == [("en", "end")]

    res = _word_to_syllables("won-der-ful-ly")
    assert res == [("won", "begin"), ("der", "middle"), ("ful", "middle"), ("ly", "end")]

    # Dynamic markings must be filtered out
    res = _word_to_syllables("p To hear")
    assert res == [("To", "single"), ("hear", "single")]


def test_enrich_sanitizes_multi_word_existing_lyrics(tmp_path: Path):
    score_xml = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="3.1">
  <part-list>
    <score-part id="P1"><part-name>Voice</part-name></score-part>
  </part-list>
  <part id="P1">
    <measure number="1">
      <note>
        <pitch><step>C</step><octave>4</octave></pitch>
        <duration>2</duration>
        <lyric number="1"><syllabic>single</syllabic><text>To hear the birds</text></lyric>
      </note>
      <note>
        <pitch><step>D</step><octave>4</octave></pitch>
        <duration>2</duration>
        <lyric number="1"><syllabic>single</syllabic><text>from heav</text></lyric>
      </note>
    </measure>
  </part>
</score-partwise>
"""
    score_file = tmp_path / "multi_word_existing.musicxml"
    score_file.write_text(score_xml, encoding="utf-8")

    enrich_musicxml_with_lyrics(score_file, {})

    tree = ET.parse(score_file)
    notes = tree.findall(".//note")
    assert notes[0].find("lyric").findtext("text") == "To"
    assert notes[1].find("lyric").findtext("text") == "from"


def test_word_to_syllables_decompounds_concatenated_ocr_tokens():
    """RapidOCR space-free compound lyric tokens are cleanly split into words and syllables."""
    assert _word_to_syllables("doodoodoodoodoo") == [
        ("doo", "single"),
        ("doo", "single"),
        ("doo", "single"),
        ("doo", "single"),
        ("doo", "single"),
    ]
    assert _word_to_syllables("doodooddoodoodoo") == [
        ("doo", "single"),
        ("doo", "single"),
        ("doo", "single"),
        ("doo", "single"),
        ("doo", "single"),
    ]
    assert _word_to_syllables("Shallwesing") == [
        ("Shall", "single"),
        ("we", "single"),
        ("sing", "single"),
    ]
    assert _word_to_syllables("shallwewalkwithme") == [
        ("shall", "single"),
        ("we", "single"),
        ("walk", "single"),
        ("with", "single"),
        ("me", "single"),
    ]
    assert _word_to_syllables("Nomorerain") == [
        ("No", "single"),
        ("more", "single"),
        ("rain", "single"),
    ]
    assert _word_to_syllables("peaceinheav-en") == [
        ("peace", "single"),
        ("in", "single"),
        ("heav", "begin"),
        ("en", "end"),
    ]
    assert _word_to_syllables("'causeI") == [
        ("'cause", "single"),
        ("I", "single"),
    ]
    assert _word_to_syllables("Now,shallwesingmy") == [
        ("Now,", "single"),
        ("shall", "single"),
        ("we", "single"),
        ("sing", "single"),
        ("my", "single"),
    ]


def test_disambiguate_5_part_s_s_a_t_b_to_solo_and_satb():
    """Five parts labeled S, S, A, T, B disambiguate to Solo, Soprano, Alto, Tenor, Bass."""
    assert disambiguate_names(["Soprano", "Soprano", "Alto", "Tenor", "Bass"]) == [
        "Solo",
        "Soprano",
        "Alto",
        "Tenor",
        "Bass",
    ]


def test_system_scoped_multi_verse_lyric_enrichment(tmp_path: Path):
    """System-scoped __systems__ lyrics attach Verse 1 and Verse 2 per system without cross-system drift."""
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="3.1">
  <part-list>
    <score-part id="P1"><part-name>Soprano</part-name></score-part>
  </part-list>
  <part id="P1">
    <measure number="1">
      <note><pitch><step>C</step><octave>5</octave></pitch><duration>4</duration><voice>1</voice></note>
      <note><pitch><step>D</step><octave>5</octave></pitch><duration>4</duration><voice>1</voice></note>
    </measure>
    <measure number="2">
      <print new-system="yes"/>
      <note><pitch><step>E</step><octave>5</octave></pitch><duration>4</duration><voice>1</voice></note>
    </measure>
  </part>
</score-partwise>
"""
    score_file = tmp_path / "sys_scoped.musicxml"
    score_file.write_text(xml, encoding="utf-8")

    # System 0 has only 1 syllable ("Doo") even though m.1 has 2 notes;
    # System 1 has Verse 1 ("Peace") and Verse 2 ("Joy") on m.2's first note.
    lyrics_by_voice = {
        0: [("Doo", "single"), ("Peace", "single")],
        "__systems__": {
            0: [
                {1: [("Doo", "single")]},
                {1: [("Peace", "single")], 2: [("Joy", "single")]},
            ]
        },
    }
    enrich_musicxml_with_lyrics(score_file, lyrics_by_voice, ["Soprano"])

    tree = ET.parse(score_file)
    m1_notes = tree.findall(".//measure[@number='1']/note")
    m2_notes = tree.findall(".//measure[@number='2']/note")

    # m.1 note 0 gets "Doo", m.1 note 1 stays empty (no drift from System 1!)
    assert m1_notes[0].findtext("lyric[@number='1']/text") == "Doo"
    assert m1_notes[1].find("lyric") is None

    # m.2 note 0 gets both Verse 1 ("Peace") and Verse 2 ("Joy")
    assert m2_notes[0].findtext("lyric[@number='1']/text") == "Peace"
    assert m2_notes[0].findtext("lyric[@number='2']/text") == "Joy"


def test_direction_and_tempo_words_filtered_from_lyrics() -> None:
    """Musical direction and tempo terms must be rejected by _is_lyric_word."""
    from app.services.lyrics_extractor import _is_lyric_word
    assert not _is_lyric_word("tempo")
    assert not _is_lyric_word("Slower")
    assert not _is_lyric_word("rubato")
    assert not _is_lyric_word("rehearsal")
    assert not _is_lyric_word("only")
    assert not _is_lyric_word("tutti")
    assert not _is_lyric_word("divisi")
    assert not _is_lyric_word("rit.")
    # Valid lyrics must still pass
    assert _is_lyric_word("heart")
    assert _is_lyric_word("river")
    assert _is_lyric_word("evening")
