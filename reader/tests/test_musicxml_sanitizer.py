import pytest
from app.services.musicxml_sanitizer import (
    sanitize_musicxml_string,
    sanitize_musicxml_tree,
)
import defusedxml.ElementTree as ET
import verovio


def test_sanitize_chord_following_rest_removed():
    xml = """<?xml version="1.0" encoding="utf-8"?>
    <score-partwise version="4.0">
      <part-list>
        <score-part id="P1"><part-name>Piano</part-name></score-part>
      </part-list>
      <part id="P1">
        <measure number="1">
          <note><rest/><duration>1</duration><voice>1</voice><staff>1</staff></note>
          <note><chord/><pitch><step>C</step><octave>4</octave></pitch><duration>1</duration><voice>1</voice><staff>1</staff></note>
        </measure>
      </part>
    </score-partwise>"""

    root = ET.fromstring(xml)
    corrections = sanitize_musicxml_tree(root)
    assert corrections == 1

    # Verify that chord element was removed
    notes = root.findall(".//note")
    assert len(notes) == 2
    assert notes[0].find("rest") is not None
    assert notes[1].find("chord") is None
    assert notes[1].find("pitch") is not None


def test_sanitize_valid_chord_retained():
    xml = """<?xml version="1.0" encoding="utf-8"?>
    <score-partwise version="4.0">
      <part-list>
        <score-part id="P1"><part-name>Piano</part-name></score-part>
      </part-list>
      <part id="P1">
        <measure number="1">
          <note><pitch><step>C</step><octave>4</octave></pitch><duration>1</duration><voice>1</voice><staff>1</staff></note>
          <note><chord/><pitch><step>E</step><octave>4</octave></pitch><duration>1</duration><voice>1</voice><staff>1</staff></note>
        </measure>
      </part>
    </score-partwise>"""

    root = ET.fromstring(xml)
    corrections = sanitize_musicxml_tree(root)
    assert corrections == 0

    notes = root.findall(".//note")
    assert len(notes) == 2
    assert notes[1].find("chord") is not None


def test_sanitize_musicxml_string_adds_declaration():
    xml_without_decl = """<score-partwise version="4.0">
      <part-list>
        <score-part id="P1"><part-name>Piano</part-name></score-part>
      </part-list>
      <part id="P1">
        <measure number="1">
          <note><pitch><step>C</step><octave>4</octave></pitch><duration>1</duration></note>
        </measure>
      </part>
    </score-partwise>"""

    sanitized, corrections = sanitize_musicxml_string(xml_without_decl)
    assert sanitized.startswith("<?xml")
    assert "<score-partwise" in sanitized


def test_sanitizer_prevents_verovio_segfault():
    # Construct exact structure from Lullabye measure 14 that crashes Verovio
    crash_xml = """<?xml version="1.0" encoding="utf-8"?>
    <score-partwise version="4.0">
      <part-list>
        <score-part id="P1"><part-name>Piano</part-name></score-part>
      </part-list>
      <part id="P1">
        <measure number="1">
          <attributes>
            <divisions>2</divisions>
            <staves>2</staves>
          </attributes>
          <note>
            <rest />
            <duration>1</duration>
            <voice>5</voice>
            <type>eighth</type>
            <staff>2</staff>
          </note>
          <note>
            <chord />
            <pitch>
              <step>G</step>
              <octave>2</octave>
            </pitch>
            <duration>1</duration>
            <voice>5</voice>
            <type>eighth</type>
            <staff>2</staff>
          </note>
        </measure>
      </part>
    </score-partwise>"""

    sanitized_xml, corrections = sanitize_musicxml_string(crash_xml)
    assert corrections == 1

    # Verovio must parse the sanitized version cleanly without crashing
    tk = verovio.toolkit()
    loaded = tk.loadData(sanitized_xml)
    assert loaded is True
    midi = tk.renderToMIDI()
    assert len(midi) > 0


def test_sanitize_adds_beams_to_unbeamed_eighth_notes():
    xml = """<?xml version="1.0" encoding="utf-8"?>
    <score-partwise version="4.0">
      <part-list>
        <score-part id="P1"><part-name>Violin</part-name></score-part>
      </part-list>
      <part id="P1">
        <measure number="1">
          <attributes>
            <divisions>2</divisions>
            <time><beats>4</beats><beat-type>4</beat-type></time>
            <clef><sign>G</sign><line>2</line></clef>
          </attributes>
          <note><pitch><step>C</step><octave>4</octave></pitch><duration>1</duration><type>eighth</type></note>
          <note><pitch><step>D</step><octave>4</octave></pitch><duration>1</duration><type>eighth</type></note>
        </measure>
      </part>
    </score-partwise>"""

    sanitized, corrections = sanitize_musicxml_string(xml)
    assert corrections >= 2
    assert "<beam" in sanitized
    assert 'number="1">begin</beam>' in sanitized
    assert 'number="1">end</beam>' in sanitized


def test_convert_same_pitch_slurs_to_ties_and_preserve_phrase_slurs():
    xml = """<?xml version="1.0" encoding="utf-8"?>
    <score-partwise version="4.0">
      <part-list>
        <score-part id="P1"><part-name>Soprano</part-name></score-part>
      </part-list>
      <part id="P1">
        <measure number="1">
          <note>
            <pitch><step>F</step><alter>1</alter><octave>4</octave></pitch>
            <duration>6</duration>
            <voice>1</voice>
            <type>half</type><dot/>
            <notations><slur type="start"/></notations>
          </note>
        </measure>
        <measure number="2">
          <note>
            <pitch><step>F</step><alter>1</alter><octave>4</octave></pitch>
            <duration>2</duration>
            <voice>1</voice>
            <type>quarter</type>
            <notations><slur type="stop"/></notations>
          </note>
          <note>
            <pitch><step>G</step><octave>4</octave></pitch>
            <duration>2</duration>
            <voice>1</voice>
            <type>quarter</type>
            <notations><slur type="start"/></notations>
          </note>
          <note>
            <pitch><step>A</step><octave>4</octave></pitch>
            <duration>2</duration>
            <voice>1</voice>
            <type>quarter</type>
            <notations><slur type="stop"/></notations>
          </note>
        </measure>
      </part>
    </score-partwise>"""

    root = ET.fromstring(xml)
    sanitize_musicxml_tree(root)
    notes = root.findall(".//note")
    # First 2 notes have identical pitch F#4 -> converted from slur to tie
    assert notes[0].find("tie[@type='start']") is not None
    assert notes[0].find("notations/tied[@type='start']") is not None
    assert notes[0].find("notations/slur") is None
    assert notes[1].find("tie[@type='stop']") is not None
    assert notes[1].find("notations/tied[@type='stop']") is not None
    assert notes[1].find("notations/slur") is None
    # Notes 2 and 3 have different pitches (G4 -> A4) -> phrase slur preserved
    assert notes[2].find("notations/slur[@type='start']") is not None
    assert notes[3].find("notations/slur[@type='stop']") is not None


def test_prune_unmatched_slurs():
    xml = """<?xml version="1.0" encoding="utf-8"?>
    <score-partwise version="4.0">
      <part-list>
        <score-part id="P1"><part-name>Soprano</part-name></score-part>
      </part-list>
      <part id="P1">
        <measure number="1">
          <note>
            <pitch><step>D</step><octave>4</octave></pitch>
            <duration>2</duration>
            <voice>1</voice>
            <type>quarter</type>
            <notations><slur type="stop"/></notations>
          </note>
          <note>
            <pitch><step>E</step><octave>4</octave></pitch>
            <duration>2</duration>
            <voice>1</voice>
            <type>quarter</type>
            <notations><slur type="start"/></notations>
          </note>
        </measure>
      </part>
    </score-partwise>"""

    root = ET.fromstring(xml)
    sanitize_musicxml_tree(root)
    # Both the orphan stop slur and the unclosed start slur must be pruned
    assert root.findall(".//slur") == []


def test_sanitize_measure_rests_and_durations_fixes_missing_duration():
    """
    Ensure notes with missing duration or <rest measure="yes"/> without duration
    are populated with valid duration, type, and voice, and missing part 1 attributes are created.
    """
    xml = """<?xml version="1.0" encoding="utf-8"?>
    <score-partwise version="4.0">
      <part-list>
        <score-part id="P1"><part-name>Soprano</part-name></score-part>
        <score-part id="P2"><part-name>Bass</part-name></score-part>
      </part-list>
      <part id="P1">
        <measure number="1">
          <attributes>
            <divisions>4</divisions>
            <time><beats>3</beats><beat-type>4</beat-type></time>
            <key><fifths>1</fifths></key>
          </attributes>
          <note><pitch><step>C</step><octave>4</octave></pitch><type>quarter</type></note>
        </measure>
      </part>
      <part id="P2">
        <measure number="1">
          <note><rest measure="yes"/></note>
        </measure>
      </part>
    </score-partwise>"""

    root = ET.fromstring(xml)
    corrections = sanitize_musicxml_tree(root)
    assert corrections > 0

    p1_note = root.find(".//part[@id='P1']/measure/note")
    assert p1_note is not None
    # Quarter note with divisions=4 must have duration 4
    assert p1_note.findtext("duration") == "4"

    p2_m1 = root.find(".//part[@id='P2']/measure")
    assert p2_m1 is not None
    # P2 measure 1 must have acquired attributes with divisions=4, time=3/4
    p2_attr = p2_m1.find("attributes")
    assert p2_attr is not None
    assert p2_attr.findtext("divisions") == "4"
    assert p2_attr.findtext("time/beats") == "3"

    p2_note = p2_m1.find("note")
    assert p2_note is not None
    # Whole measure rest in 3/4 with divisions=4 has duration: 4 * 4 * 3 / 4 = 12
    assert p2_note.findtext("duration") == "12"
    assert p2_note.findtext("type") == "whole"
    assert p2_note.findtext("voice") == "1"


def test_sanitize_measure_rests_and_durations_fixes_partial_attributes():
    """Ensure parts with attributes missing divisions or time are backfilled."""
    xml = """<?xml version="1.0" encoding="utf-8"?>
    <score-partwise version="4.0">
      <part-list>
        <score-part id="P1"><part-name>P1</part-name></score-part>
        <score-part id="P2"><part-name>P2</part-name></score-part>
      </part-list>
      <part id="P1">
        <measure number="1">
          <attributes>
            <divisions>8</divisions>
            <time><beats>4</beats><beat-type>4</beat-type></time>
            <key><fifths>2</fifths></key>
          </attributes>
          <note><pitch><step>C</step><octave>4</octave></pitch><duration>32</duration></note>
        </measure>
      </part>
      <part id="P2">
        <measure number="1">
          <attributes>
            <clef><sign>F</sign><line>4</line></clef>
          </attributes>
          <note><rest measure="yes"/></note>
        </measure>
      </part>
    </score-partwise>"""

    root = ET.fromstring(xml)
    sanitize_musicxml_tree(root)

    p2_attr = root.find(".//part[@id='P2']/measure/attributes")
    assert p2_attr is not None
    assert p2_attr.findtext("divisions") == "8"
    assert p2_attr.findtext("time/beats") == "4"
    assert p2_attr.findtext("key/fifths") == "2"
    assert p2_attr.findtext("clef/sign") == "F"


def test_sanitize_tree_text_nodes_cleans_noncharacters():
    from app.services.musicxml_sanitizer import sanitize_tree_text_nodes, sanitize_musicxml_string
    import xml.etree.ElementTree as standard_ET

    root = standard_ET.Element("score-partwise", attrib={"name": "Test\ufffeAttr"})
    part = standard_ET.SubElement(root, "part", id="P1")
    note = standard_ET.SubElement(part, "note")
    text_el = standard_ET.SubElement(note, "text")
    text_el.text = "Tem\ufffeDe"
    text_el.tail = "Tail\ufffeEnd"

    fixed = sanitize_tree_text_nodes(root)
    assert fixed == 3
    assert root.attrib["name"] == "TestAttr"
    assert text_el.text == "TemDe"
    assert text_el.tail == "TailEnd"

    # Also test sanitize_musicxml_string strips invalid token before parsing
    raw_xml_str = """<?xml version="1.0" encoding="utf-8"?>
    <score-partwise version="4.0">
      <part-list>
        <score-part id="P1"><part-name>Piano\ufffe</part-name></score-part>
      </part-list>
      <part id="P1">
        <measure number="1">
          <note><pitch><step>C</step><octave>4</octave></pitch><duration>4</duration></note>
        </measure>
      </part>
    </score-partwise>"""
    cleaned, corrections = sanitize_musicxml_string(raw_xml_str)
    assert "\ufffe" not in cleaned
    assert "Piano" in cleaned


def test_sanitize_musicxml_file_heals_invalid_tokens(tmp_path):
    from app.services.musicxml_sanitizer import sanitize_musicxml_file
    from app.services.stitcher import _parse_xml
    from pathlib import Path

    file_path = tmp_path / "corrupt_token.musicxml"
    # Write raw bytes containing U+FFFE (\xef\xbf\xbe) which causes Expat invalid token error
    raw_content = b"""<?xml version="1.0" encoding="utf-8"?>
    <score-partwise version="4.0">
      <part-list>
        <score-part id="P1"><part-name>Corrupt Part</part-name></score-part>
      </part-list>
      <part id="P1">
        <measure number="1">
          <note>
            <pitch><step>A</step><octave>4</octave></pitch>
            <duration>4</duration>
            <lyric number="1"><text>Tem\xef\xbf\xbeDe</text></lyric>
          </note>
        </measure>
      </part>
    </score-partwise>"""
    file_path.write_bytes(raw_content)

    # sanitize_musicxml_file should catch the ParseError and heal the file
    corrections = sanitize_musicxml_file(file_path)
    assert corrections >= 0

    # _parse_xml should now parse without raising ParseError
    tree = _parse_xml(file_path)
    assert tree.getroot() is not None
    assert tree.getroot().findtext(".//lyric/text") == "TemDe"




