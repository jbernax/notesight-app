"""Unit and integration tests for Voice & Piano Autotagger service."""

import xml.etree.ElementTree as ET
from pathlib import Path

from app.services.voice_autotagger import (
    autotag_musicxml_file,
    autotag_musicxml_tree,
    get_heuristic_voice_tags,
    resolve_voice_tag,
)


def test_resolve_voice_tag_abbreviations() -> None:
    """Standard abbreviations S, A, T, B, Pno, Pf map to canonical voice/instrument metadata."""
    # Soprano
    for s_alias in ["S", "S.", "S:", "Sop", "Sop.", "Soprano", "canto"]:
        info = resolve_voice_tag(s_alias)
        assert info is not None, f"Failed to resolve {s_alias}"
        assert info.tag == "S"
        assert info.name == "Soprano"
        assert info.display_name == "S - Soprano"
        assert info.family == "vocal"

    # Alto
    for a_alias in ["A", "A.", "A:", "Alt", "Alt.", "Alto", "Contralto"]:
        info = resolve_voice_tag(a_alias)
        assert info is not None, f"Failed to resolve {a_alias}"
        assert info.tag == "A"
        assert info.name == "Alto"
        assert info.display_name == "A - Alto"
        assert info.family == "vocal"

    # Tenor
    for t_alias in ["T", "T.", "T:", "Ten", "Ten.", "Tenor", "Tenore"]:
        info = resolve_voice_tag(t_alias)
        assert info is not None, f"Failed to resolve {t_alias}"
        assert info.tag == "T"
        assert info.name == "Tenor"
        assert info.display_name == "T - Tenor"
        assert info.family == "vocal"

    # Bass
    for b_alias in ["B", "B.", "B:", "Bas", "Bas.", "Bass", "Basso", "Bajo"]:
        info = resolve_voice_tag(b_alias)
        assert info is not None, f"Failed to resolve {b_alias}"
        assert info.tag == "B"
        assert info.name == "Bass"
        assert info.display_name == "B - Bass"
        assert info.family == "vocal"

    # Piano
    for p_alias in ["Piano", "Pno", "Pno.", "Pf", "Pf.", "Kbd", "Keyboard", "Pianoforte"]:
        info = resolve_voice_tag(p_alias)
        assert info is not None, f"Failed to resolve {p_alias}"
        assert info.tag == "Pno"
        assert info.name == "Piano"
        assert info.family == "keyboard"
        assert info.midi_program == 1
        assert info.default_sound == "piano"


def test_resolve_voice_tag_extended_and_numbered() -> None:
    """Numbered voice lines (e.g. S1, Tenor 2, Soprano I) resolve with proper tags and names."""
    s1 = resolve_voice_tag("S1")
    assert s1 is not None and s1.tag == "S1" and s1.name == "Soprano 1"

    s2 = resolve_voice_tag("Soprano 2")
    assert s2 is not None and s2.tag == "S2" and s2.name == "Soprano 2"

    t2 = resolve_voice_tag("Tenor 2")
    assert t2 is not None and t2.tag == "T2" and t2.name == "Tenor 2"

    b1 = resolve_voice_tag("B 1")
    assert b1 is not None and b1.tag == "B1" and b1.name == "Bass 1"

    bar = resolve_voice_tag("Baritone")
    assert bar is not None and bar.tag == "Bar" and bar.name == "Barítono"

    mz = resolve_voice_tag("Mezzo-Soprano")
    assert mz is not None and mz.tag == "MS" and mz.name == "Mezzo-Soprano"


def test_heuristic_voice_tags() -> None:
    """Heuristics properly identify SATB choral and SATB + Piano configurations."""
    satb = get_heuristic_voice_tags(4)
    assert [t.tag for t in satb] == ["S", "A", "T", "B"]
    assert [t.name for t in satb] == ["Soprano", "Alto", "Tenor", "Bass"]

    satb_piano = get_heuristic_voice_tags(5, staves_counts=[1, 1, 1, 1, 2])
    assert [t.tag for t in satb_piano] == ["S", "A", "T", "B", "Pno"]
    assert satb_piano[4].name == "Piano"
    assert satb_piano[4].default_sound == "piano"

    grand_staff_piano = get_heuristic_voice_tags(1, staves_counts=[2])
    assert grand_staff_piano[0].tag == "Pno"
    assert grand_staff_piano[0].name == "Piano"


def test_autotag_musicxml_tree_with_generic_names() -> None:
    """Autotagger enriches generic MusicXML parts (Part 1..4) into canonical SATB parts."""
    xml_data = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="3.1">
  <part-list>
    <score-part id="P1"><part-name>Part 1</part-name></score-part>
    <score-part id="P2"><part-name>Part 2</part-name></score-part>
    <score-part id="P3"><part-name>Part 3</part-name></score-part>
    <score-part id="P4"><part-name>Part 4</part-name></score-part>
  </part-list>
  <part id="P1"><measure number="1"><note><pitch><step>C</step><octave>5</octave></pitch><duration>4</duration></note></measure></part>
  <part id="P2"><measure number="1"><note><pitch><step>A</step><octave>4</octave></pitch><duration>4</duration></note></measure></part>
  <part id="P3"><measure number="1"><note><pitch><step>F</step><octave>3</octave></pitch><duration>4</duration></note></measure></part>
  <part id="P4"><measure number="1"><note><pitch><step>C</step><octave>3</octave></pitch><duration>4</duration></note></measure></part>
</score-partwise>
"""
    root = ET.fromstring(xml_data)
    count = autotag_musicxml_tree(root)
    assert count == 4

    score_parts = root.findall(".//part-list/score-part")
    names = [sp.findtext("part-name") for sp in score_parts]
    abbrs = [sp.findtext("part-abbreviation") for sp in score_parts]

    assert names == ["Soprano", "Alto", "Tenor", "Bass"]
    assert abbrs == ["S", "A", "T", "B"]

    # Verify score-instrument and midi-program
    for sp in score_parts:
        inst = sp.find("score-instrument/instrument-name")
        assert inst is not None
        midi = sp.find("midi-instrument/midi-program")
        assert midi is not None and midi.text == "53"


def test_autotag_musicxml_tree_with_abbreviations_and_piano() -> None:
    """Single-letter abbreviations S, A, T, B and Pno are expanded and standardized in MusicXML."""
    xml_data = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="3.1">
  <part-list>
    <score-part id="P1"><part-name>S.</part-name></score-part>
    <score-part id="P2"><part-name>A.</part-name></score-part>
    <score-part id="P3"><part-name>T.</part-name></score-part>
    <score-part id="P4"><part-name>B.</part-name></score-part>
    <score-part id="P5"><part-name>Pno.</part-name></score-part>
  </part-list>
  <part id="P1"><measure number="1"><note><rest/><duration>4</duration></note></measure></part>
  <part id="P2"><measure number="1"><note><rest/><duration>4</duration></note></measure></part>
  <part id="P3"><measure number="1"><note><rest/><duration>4</duration></note></measure></part>
  <part id="P4"><measure number="1"><note><rest/><duration>4</duration></note></measure></part>
  <part id="P5"><measure number="1"><attributes><staves>2</staves></attributes><note><rest/><duration>4</duration></note></measure></part>
</score-partwise>
"""
    root = ET.fromstring(xml_data)
    count = autotag_musicxml_tree(root)
    assert count == 5

    score_parts = root.findall(".//part-list/score-part")
    names = [sp.findtext("part-name") for sp in score_parts]
    abbrs = [sp.findtext("part-abbreviation") for sp in score_parts]

    assert names == ["Soprano", "Alto", "Tenor", "Bass", "Piano"]
    assert abbrs == ["S", "A", "T", "B", "Pno"]

    p5 = score_parts[4]
    p5_midi = p5.findtext("midi-instrument/midi-program")
    assert p5_midi == "1"  # General MIDI Acoustic Grand Piano


def test_autotag_musicxml_file_disk(tmp_path: Path) -> None:
    """autotag_musicxml_file properly updates file on disk."""
    xml_file = tmp_path / "test_score.musicxml"
    xml_file.write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="3.1">
  <part-list>
    <score-part id="P1"><part-name>Music</part-name></score-part>
  </part-list>
  <part id="P1"><measure number="1"><attributes><staves>2</staves></attributes><note><rest/><duration>4</duration></note></measure></part>
</score-partwise>
""",
        encoding="utf-8",
    )

    count = autotag_musicxml_file(xml_file)
    assert count == 1

    content = xml_file.read_text(encoding="utf-8")
    assert "<part-name>Piano</part-name>" in content
    assert "<part-abbreviation>Pno</part-abbreviation>" in content


def test_autotag_musicxml_tree_with_homr_voice_outputs() -> None:
    """Homr generates single-staff parts as 'Voice'. Autotagger must recognize Voice as generic and resolve SATB + Piano."""
    xml_data = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="3.1">
  <part-list>
    <score-part id="P1"><part-name>Voice</part-name></score-part>
    <score-part id="P2"><part-name>Voice</part-name></score-part>
    <score-part id="P3"><part-name>Voice</part-name></score-part>
    <score-part id="P4"><part-name>Voice</part-name></score-part>
    <score-part id="P5"><part-name>Piano</part-name></score-part>
  </part-list>
  <part id="P1"><measure number="1"><attributes><clef><sign>G</sign><line>2</line></clef></attributes><note><rest/><duration>4</duration></note></measure></part>
  <part id="P2"><measure number="1"><attributes><clef><sign>G</sign><line>2</line></clef></attributes><note><rest/><duration>4</duration></note></measure></part>
  <part id="P3"><measure number="1"><attributes><clef><sign>G</sign><line>2</line></clef></attributes><note><rest/><duration>4</duration></note></measure></part>
  <part id="P4"><measure number="1"><attributes><clef><sign>F</sign><line>4</line></clef></attributes><note><rest/><duration>4</duration></note></measure></part>
  <part id="P5"><measure number="1"><attributes><clef><sign>G</sign><line>2</line></clef><clef><sign>F</sign><line>4</line></clef></attributes><note><rest/><duration>4</duration></note></measure></part>
</score-partwise>
"""
    root = ET.fromstring(xml_data)
    autotag_musicxml_tree(root)

    score_parts = root.findall(".//part-list/score-part")
    names = [sp.findtext("part-name") for sp in score_parts]
    abbrs = [sp.findtext("part-abbreviation") for sp in score_parts]

    assert names == ["Soprano", "Alto", "Tenor", "Bass", "Piano"]
    assert abbrs == ["S", "A", "T", "B", "Pno"]


def test_autotag_musicxml_tree_with_four_generic_voices() -> None:
    """Four generic 'Voice' parts with G-G-G-F clefs resolve to SATB."""
    xml_data = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="3.1">
  <part-list>
    <score-part id="P1"><part-name>Voice</part-name></score-part>
    <score-part id="P2"><part-name>Voice</part-name></score-part>
    <score-part id="P3"><part-name>Voice</part-name></score-part>
    <score-part id="P4"><part-name>Voice</part-name></score-part>
  </part-list>
  <part id="P1"><measure number="1"><attributes><clef><sign>G</sign><line>2</line></clef></attributes><note><rest/><duration>4</duration></note></measure></part>
  <part id="P2"><measure number="1"><attributes><clef><sign>G</sign><line>2</line></clef></attributes><note><rest/><duration>4</duration></note></measure></part>
  <part id="P3"><measure number="1"><attributes><clef><sign>G</sign><line>2</line></clef></attributes><note><rest/><duration>4</duration></note></measure></part>
  <part id="P4"><measure number="1"><attributes><clef><sign>F</sign><line>4</line></clef></attributes><note><rest/><duration>4</duration></note></measure></part>
</score-partwise>
"""
    root = ET.fromstring(xml_data)
    autotag_musicxml_tree(root)

    score_parts = root.findall(".//part-list/score-part")
    names = [sp.findtext("part-name") for sp in score_parts]
    assert names == ["Soprano", "Alto", "Tenor", "Bass"]


def test_autotag_5_part_solo_and_satb_does_not_Become_piano_or_b1_b2() -> None:
    """Five single-staff vocal parts (Solo + SATB) must resolve to Solo, S, A, T, B and never Piano or B1/B2."""
    solo_info = resolve_voice_tag("Solo")
    assert solo_info is not None
    assert solo_info.tag == "Solo"
    assert solo_info.name == "Solo"
    assert solo_info.family == "vocal"

    tags = get_heuristic_voice_tags(
        5,
        clef_signs=[["G"], ["G"], ["G"], ["G"], ["F"]],
        staves_counts=[1, 1, 1, 1, 1],
        part_names=["Solo", "Soprano", "Alto", "Tenor", "Bass"],
    )
    assert [t.tag for t in tags] == ["Solo", "S", "A", "T", "B"]

    # Even if clefs are G, G, G, F, F with 1 staff each, 5th part is not a 2-staff Piano
    tags_unlabeled = get_heuristic_voice_tags(
        5,
        clef_signs=[["G"], ["G"], ["G"], ["F"], ["F"]],
        staves_counts=[1, 1, 1, 1, 1],
        part_names=["Voice", "Voice", "Voice", "Voice", "Voice"],
    )
    assert [t.tag for t in tags_unlabeled] == ["S1", "S2", "A", "T", "B"]


def test_autotag_2_staff_short_score_with_lyrics_resolves_to_choir() -> None:
    """A 2-staff short-score (hymnal/carol) with lyrics must resolve to Choir (SATB), not Piano."""
    xml_data = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="3.1">
  <part-list>
    <score-part id="P1"><part-name>Music</part-name></score-part>
  </part-list>
  <part id="P1">
    <measure number="1">
      <attributes><staves>2</staves></attributes>
      <note>
        <pitch><step>G</step><octave>4</octave></pitch>
        <duration>4</duration>
        <staff>1</staff>
        <lyric><text>Gaudete</text></lyric>
      </note>
    </measure>
  </part>
</score-partwise>
"""
    root = ET.fromstring(xml_data)
    count = autotag_musicxml_tree(root)
    assert count == 1

    score_part = root.find(".//part-list/score-part")
    assert score_part is not None
    assert score_part.findtext("part-name") == "Choir (SATB)"
    assert score_part.findtext("part-abbreviation") == "SATB"
    assert score_part.findtext("midi-instrument/midi-program") == "53"


def test_resolve_voice_tag_ocr_variants_and_spanish() -> None:
    """OCR degradation variants (bao for bajo) and Spanish accents resolve correctly."""
    from app.services.voice_autotagger import TAG_BARITONE, TAG_BASS
    assert resolve_voice_tag("bao") == TAG_BASS
    assert resolve_voice_tag("baja") == TAG_BASS
    assert resolve_voice_tag("barítono") == TAG_BARITONE
    assert resolve_voice_tag("baritono") == TAG_BARITONE
    assert resolve_voice_tag("Bar.") == TAG_BARITONE


def test_autotag_explicit_piano_with_lyrics_in_choral_score_stays_piano() -> None:
    """An explicit Piano part with lyrics in an SATB score must remain Piano (GM 1), not Choir (SATB)."""
    xml_data = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="3.1">
  <part-list>
    <score-part id="P1"><part-name>Soprano</part-name></score-part>
    <score-part id="P2"><part-name>Alto</part-name></score-part>
    <score-part id="P3"><part-name>Tenor</part-name></score-part>
    <score-part id="P4"><part-name>Bass</part-name></score-part>
    <score-part id="P5"><part-name>Piano</part-name></score-part>
  </part-list>
  <part id="P1"><measure number="1"><attributes><clef><sign>G</sign><line>2</line></clef></attributes><note><rest/><duration>4</duration></note></measure></part>
  <part id="P2"><measure number="1"><attributes><clef><sign>G</sign><line>2</line></clef></attributes><note><rest/><duration>4</duration></note></measure></part>
  <part id="P3"><measure number="1"><attributes><clef><sign>G</sign><line>2</line></clef></attributes><note><rest/><duration>4</duration></note></measure></part>
  <part id="P4"><measure number="1"><attributes><clef><sign>F</sign><line>4</line></clef></attributes><note><rest/><duration>4</duration></note></measure></part>
  <part id="P5">
    <measure number="1">
      <attributes><staves>2</staves><clef><sign>G</sign><line>2</line></clef><clef><sign>F</sign><line>4</line></clef></attributes>
      <note>
        <pitch><step>C</step><octave>4</octave></pitch>
        <duration>4</duration>
        <staff>1</staff>
        <lyric><text>tempo</text></lyric>
      </note>
    </measure>
  </part>
</score-partwise>
"""
    root = ET.fromstring(xml_data)
    autotag_musicxml_tree(root)

    p5_sp = root.find(".//score-part[@id='P5']")
    assert p5_sp is not None
    assert p5_sp.findtext("part-name") == "Piano"
    assert p5_sp.findtext("part-abbreviation") == "Pno"
    assert p5_sp.findtext("midi-instrument/midi-program") == "1"


def test_6_part_heuristic_with_piano_resolves_satbarb_piano() -> None:
    """A 6-part score with 5 single-staff vocal parts and 1 grand-staff Piano resolves to SATBarB + Piano."""
    from app.services.voice_autotagger import TAG_BARITONE, TAG_BASS, TAG_PIANO
    tags = get_heuristic_voice_tags(
        6,
        clef_signs=[["G"], ["G"], ["G"], ["F"], ["F"], ["G", "F"]],
        staves_counts=[1, 1, 1, 1, 1, 2],
        part_names=["Soprano", "Alto", "Tenor", "Barítono", "Bass", "Piano"],
    )
    assert [t.tag for t in tags] == ["S", "A", "T", "Bar", "B", "Pno"]
    assert tags[3] == TAG_BARITONE
    assert tags[4] == TAG_BASS
    assert tags[5] == TAG_PIANO


