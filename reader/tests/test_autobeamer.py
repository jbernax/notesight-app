import xml.etree.ElementTree as ET
import pytest
import verovio

from app.services.autobeamer import autobeam_musicxml_tree


def test_autobeam_eighth_note_pair():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="4.0">
  <part id="P1">
    <measure number="1">
      <attributes>
        <divisions>2</divisions>
        <time><beats>4</beats><beat-type>4</beat-type></time>
        <clef><sign>G</sign><line>2</line></clef>
      </attributes>
      <note>
        <pitch><step>C</step><octave>4</octave></pitch>
        <duration>1</duration>
        <type>eighth</type>
      </note>
      <note>
        <pitch><step>D</step><octave>4</octave></pitch>
        <duration>1</duration>
        <type>eighth</type>
      </note>
    </measure>
  </part>
</score-partwise>"""
    root = ET.fromstring(xml)
    added = autobeam_musicxml_tree(root)
    assert added == 2

    notes = root.findall(".//note")
    beam0 = notes[0].findall("beam")
    beam1 = notes[1].findall("beam")

    assert len(beam0) == 1
    assert beam0[0].get("number") == "1"
    assert beam0[0].text == "begin"

    assert len(beam1) == 1
    assert beam1[0].get("number") == "1"
    assert beam1[0].text == "end"


def test_autobeam_eighth_and_two_sixteenths_user_example():
    """An 8th note beamed to two 16th notes."""
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="4.0">
  <part-list>
    <score-part id="P1"><part-name>Music</part-name></score-part>
  </part-list>
  <part id="P1">
    <measure number="1">
      <attributes>
        <divisions>4</divisions>
        <time><beats>4</beats><beat-type>4</beat-type></time>
        <clef><sign>G</sign><line>2</line></clef>
      </attributes>
      <!-- Beat 1: 8th note + two 16th notes -->
      <note>
        <pitch><step>E</step><octave>4</octave></pitch>
        <duration>2</duration>
        <type>eighth</type>
      </note>
      <note>
        <pitch><step>G</step><octave>4</octave></pitch>
        <duration>1</duration>
        <type>16th</type>
      </note>
      <note>
        <pitch><step>F</step><octave>4</octave></pitch>
        <duration>1</duration>
        <type>16th</type>
      </note>
    </measure>
  </part>
</score-partwise>"""
    root = ET.fromstring(xml)
    added = autobeam_musicxml_tree(root)
    assert added == 5  # Note 0: 1 beam, Note 1: 2 beams, Note 2: 2 beams

    notes = root.findall(".//note")
    n0_beams = {b.get("number"): b.text for b in notes[0].findall("beam")}
    n1_beams = {b.get("number"): b.text for b in notes[1].findall("beam")}
    n2_beams = {b.get("number"): b.text for b in notes[2].findall("beam")}

    assert n0_beams == {"1": "begin"}
    assert n1_beams == {"1": "continue", "2": "begin"}
    assert n2_beams == {"1": "end", "2": "end"}

    # Validate that Verovio renders vector beam elements without errors
    tk = verovio.toolkit()
    sanitized_xml = ET.tostring(root, encoding="utf-8").decode("utf-8")
    assert tk.loadData(sanitized_xml) is True
    svg = tk.renderToSVG(1)
    assert 'class="beam"' in svg


def test_autobeam_four_sixteenths():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="4.0">
  <part id="P1">
    <measure number="1">
      <attributes>
        <divisions>4</divisions>
        <time><beats>4</beats><beat-type>4</beat-type></time>
        <clef><sign>G</sign><line>2</line></clef>
      </attributes>
      <note><pitch><step>C</step><octave>4</octave></pitch><duration>1</duration><type>16th</type></note>
      <note><pitch><step>D</step><octave>4</octave></pitch><duration>1</duration><type>16th</type></note>
      <note><pitch><step>E</step><octave>4</octave></pitch><duration>1</duration><type>16th</type></note>
      <note><pitch><step>F</step><octave>4</octave></pitch><duration>1</duration><type>16th</type></note>
    </measure>
  </part>
</score-partwise>"""
    root = ET.fromstring(xml)
    added = autobeam_musicxml_tree(root)
    assert added == 8  # 4 notes x 2 beams

    notes = root.findall(".//note")
    assert {b.get("number"): b.text for b in notes[0].findall("beam")} == {"1": "begin", "2": "begin"}
    assert {b.get("number"): b.text for b in notes[1].findall("beam")} == {"1": "continue", "2": "continue"}
    assert {b.get("number"): b.text for b in notes[2].findall("beam")} == {"1": "continue", "2": "continue"}
    assert {b.get("number"): b.text for b in notes[3].findall("beam")} == {"1": "end", "2": "end"}


def test_autobeam_dotted_eighth_and_sixteenth():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="4.0">
  <part id="P1">
    <measure number="1">
      <attributes>
        <divisions>4</divisions>
        <time><beats>4</beats><beat-type>4</beat-type></time>
      </attributes>
      <note><pitch><step>C</step><octave>4</octave></pitch><duration>3</duration><type>eighth</type><dot/></note>
      <note><pitch><step>D</step><octave>4</octave></pitch><duration>1</duration><type>16th</type></note>
    </measure>
  </part>
</score-partwise>"""
    root = ET.fromstring(xml)
    added = autobeam_musicxml_tree(root)
    assert added == 3

    notes = root.findall(".//note")
    assert {b.get("number"): b.text for b in notes[0].findall("beam")} == {"1": "begin"}
    assert {b.get("number"): b.text for b in notes[1].findall("beam")} == {"1": "end", "2": "backward hook"}


def test_autobeam_rest_breaks_beam_group():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="4.0">
  <part id="P1">
    <measure number="1">
      <attributes>
        <divisions>2</divisions>
        <time><beats>4</beats><beat-type>4</beat-type></time>
      </attributes>
      <note><pitch><step>C</step><octave>4</octave></pitch><duration>1</duration><type>eighth</type></note>
      <note><rest/><duration>1</duration><type>eighth</type></note>
      <note><pitch><step>E</step><octave>4</octave></pitch><duration>1</duration><type>eighth</type></note>
    </measure>
  </part>
</score-partwise>"""
    root = ET.fromstring(xml)
    added = autobeam_musicxml_tree(root)
    # Since each eighth is isolated by the rest, no beam groups of >=2 notes are formed
    assert added == 0
    assert len(root.findall(".//beam")) == 0


def test_autobeam_chord_notes_do_not_duplicate_beams():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="4.0">
  <part id="P1">
    <measure number="1">
      <attributes>
        <divisions>2</divisions>
        <time><beats>4</beats><beat-type>4</beat-type></time>
      </attributes>
      <!-- Onset 1: Chord C4 + E4 -->
      <note><pitch><step>C</step><octave>4</octave></pitch><duration>1</duration><type>eighth</type></note>
      <note><chord/><pitch><step>E</step><octave>4</octave></pitch><duration>1</duration><type>eighth</type></note>
      <!-- Onset 2: D4 -->
      <note><pitch><step>D</step><octave>4</octave></pitch><duration>1</duration><type>eighth</type></note>
    </measure>
  </part>
</score-partwise>"""
    root = ET.fromstring(xml)
    added = autobeam_musicxml_tree(root)
    assert added == 2

    notes = root.findall(".//note")
    # Base note receives beam begin
    assert len(notes[0].findall("beam")) == 1
    assert notes[0].find("beam").text == "begin"

    # Secondary chord note does NOT receive beam
    assert len(notes[1].findall("beam")) == 0

    # Second beat note receives beam end
    assert len(notes[2].findall("beam")) == 1
    assert notes[2].find("beam").text == "end"


def test_autobeam_preserves_existing_beams():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="4.0">
  <part id="P1">
    <measure number="1">
      <attributes>
        <divisions>2</divisions>
        <time><beats>4</beats><beat-type>4</beat-type></time>
      </attributes>
      <note>
        <pitch><step>C</step><octave>4</octave></pitch>
        <duration>1</duration>
        <type>eighth</type>
        <beam number="1">begin</beam>
      </note>
      <note>
        <pitch><step>D</step><octave>4</octave></pitch>
        <duration>1</duration>
        <type>eighth</type>
        <beam number="1">end</beam>
      </note>
    </measure>
  </part>
</score-partwise>"""
    root = ET.fromstring(xml)
    added = autobeam_musicxml_tree(root)
    assert added == 0  # No new beams added because beat already has beams
    assert len(root.findall(".//beam")) == 2
