import xml.etree.ElementTree as ET
from pathlib import Path
import pytest
from app.services.stitcher import merge_musicxml_files


SAMPLE_PAGE_1_XML = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="3.1">
  <part-list>
    <score-part id="P1">
      <part-name>Piano</part-name>
    </score-part>
  </part-list>
  <part id="P1">
    <measure number="1">
      <note><pitch><step>C</step><octave>4</octave></pitch><duration>4</duration></note>
    </measure>
    <measure number="2">
      <note><pitch><step>D</step><octave>4</octave></pitch><duration>4</duration></note>
    </measure>
  </part>
</score-partwise>
"""

SAMPLE_PAGE_2_XML = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="3.1">
  <part-list>
    <score-part id="P1">
      <part-name>Piano</part-name>
    </score-part>
  </part-list>
  <part id="P1">
    <measure number="1">
      <note><pitch><step>E</step><octave>4</octave></pitch><duration>4</duration></note>
    </measure>
    <measure number="2">
      <note><pitch><step>F</step><octave>4</octave></pitch><duration>4</duration></note>
    </measure>
  </part>
</score-partwise>
"""


def test_merge_single_page_musicxml(tmp_path: Path):
    """A single page MusicXML is copied without alteration."""
    page1 = tmp_path / "page1.musicxml"
    page1.write_text(SAMPLE_PAGE_1_XML, encoding="utf-8")

    out_file = tmp_path / "output.musicxml"
    result = merge_musicxml_files([page1], out_file)

    assert result.exists()
    tree = ET.parse(result)
    measures = tree.findall(".//part/measure")
    assert len(measures) == 2
    assert [m.get("number") for m in measures] == ["1", "2"]


def test_merge_multiple_page_musicxml_renumbers_measures(tmp_path: Path):
    """Merging two pages renumbers subsequent measures sequentially."""
    page1 = tmp_path / "page1.musicxml"
    page2 = tmp_path / "page2.musicxml"
    page1.write_text(SAMPLE_PAGE_1_XML, encoding="utf-8")
    page2.write_text(SAMPLE_PAGE_2_XML, encoding="utf-8")

    out_file = tmp_path / "merged.musicxml"
    result = merge_musicxml_files([page1, page2], out_file)

    assert result.exists()
    tree = ET.parse(result)
    measures = tree.findall(".//part/measure")
    assert len(measures) == 4
    # Measures must be sequentially numbered 1, 2, 3, 4
    assert [m.get("number") for m in measures] == ["1", "2", "3", "4"]


def test_merge_empty_file_list_raises_error(tmp_path: Path):
    """Passing empty list raises ValueError."""
    with pytest.raises(ValueError, match="At least one MusicXML"):
        merge_musicxml_files([], tmp_path / "out.musicxml")


def test_merge_multi_part_musicxml(tmp_path: Path):
    """Merging pages with multiple parts (e.g. SATB) preserves parts and aligns parallel measures."""
    page1_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <score-partwise version="3.1">
      <part-list>
        <score-part id="P1"><part-name>Soprano</part-name></score-part>
        <score-part id="P2"><part-name>Alto</part-name></score-part>
      </part-list>
      <part id="P1">
        <measure number="1"><note><pitch><step>C</step><octave>5</octave></pitch></note></measure>
      </part>
      <part id="P2">
        <measure number="1"><note><pitch><step>G</step><octave>4</octave></pitch></note></measure>
      </part>
    </score-partwise>"""

    page2_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <score-partwise version="3.1">
      <part-list>
        <score-part id="P1"><part-name>Soprano</part-name></score-part>
        <score-part id="P2"><part-name>Alto</part-name></score-part>
      </part-list>
      <part id="P1">
        <measure number="1"><note><pitch><step>D</step><octave>5</octave></pitch></note></measure>
      </part>
      <part id="P2">
        <measure number="1"><note><pitch><step>A</step><octave>4</octave></pitch></note></measure>
      </part>
    </score-partwise>"""

    p1 = tmp_path / "page1.musicxml"
    p2 = tmp_path / "page2.musicxml"
    p1.write_text(page1_xml, encoding="utf-8")
    p2.write_text(page2_xml, encoding="utf-8")

    out = tmp_path / "merged_multi.musicxml"
    merge_musicxml_files([p1, p2], out)

    tree = ET.parse(out)
    root = tree.getroot()
    parts = root.findall(".//part")
    assert len(parts) == 2
    p1_elem = root.find(".//part[@id='P1']")
    p2_elem = root.find(".//part[@id='P2']")
    assert p1_elem is not None
    assert p2_elem is not None
    assert [m.get("number") for m in p1_elem.findall("measure")] == ["1", "2"]
    assert [m.get("number") for m in p2_elem.findall("measure")] == ["1", "2"]


def test_merge_musicxml_with_metadata(tmp_path: Path):
    """Merging MusicXML files with metadata injects title, composer, and arranger."""
    page1 = tmp_path / "page1.musicxml"
    page1.write_text(SAMPLE_PAGE_1_XML, encoding="utf-8")

    out_file = tmp_path / "output_meta.musicxml"
    meta = {
        "title": "Evening Song",
        "composer": "A Composer",
        "arranger": "An Arranger",
    }
    merge_musicxml_files([page1], out_file, metadata=meta)

    tree = ET.parse(out_file)
    root = tree.getroot()

    work_title = root.find(".//work/work-title")
    assert work_title is not None
    assert work_title.text == "Evening Song"

    composer = root.find(".//identification/creator[@type='composer']")
    assert composer is not None
    assert composer.text == "A Composer"

    arranger = root.find(".//identification/creator[@type='arranger']")
    assert arranger is not None
    assert arranger.text == "An Arranger"


def test_merge_new_parts_on_subsequent_page_no_duplication(tmp_path: Path):
    """Regression test: Page 2 introducing new parts must NOT duplicate measures."""
    page1_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <score-partwise version="3.1">
      <part-list>
        <score-part id="P1"><part-name>Solo</part-name></score-part>
      </part-list>
      <part id="P1">
        <measure number="1"><note><pitch><step>C</step><octave>4</octave></pitch></note></measure>
      </part>
    </score-partwise>"""

    page2_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <score-partwise version="3.1">
      <part-list>
        <score-part id="P1"><part-name>Soprano</part-name></score-part>
        <score-part id="P2"><part-name>Alto</part-name></score-part>
      </part-list>
      <part id="P1">
        <measure number="1"><note><pitch><step>D</step><octave>4</octave></pitch></note></measure>
        <measure number="2"><note><pitch><step>E</step><octave>4</octave></pitch></note></measure>
      </part>
      <part id="P2">
        <measure number="1"><note><pitch><step>F</step><octave>4</octave></pitch></note></measure>
        <measure number="2"><note><pitch><step>G</step><octave>4</octave></pitch></note></measure>
      </part>
    </score-partwise>"""

    p1 = tmp_path / "p1.musicxml"
    p2 = tmp_path / "p2.musicxml"
    p1.write_text(page1_xml, encoding="utf-8")
    p2.write_text(page2_xml, encoding="utf-8")

    out = tmp_path / "merged_no_dup.musicxml"
    merge_musicxml_files([p1, p2], out)

    tree = ET.parse(out)
    root = tree.getroot()

    p1_elem = root.find(".//part[@id='P1']")
    p2_elem = root.find(".//part[@id='P2']")

    assert p1_elem is not None
    assert p2_elem is not None

    p1_measures = [m.get("number") for m in p1_elem.findall("measure")]
    p2_measures = [m.get("number") for m in p2_elem.findall("measure")]

    # P1 has measure 1 from p1 and measures 2, 3 from p2
    assert p1_measures == ["1", "2", "3"]
    # P2 was newly added on page 2: padded with measure 1 rest, then measures 2, 3
    # Crucially, measures must NOT be duplicated (e.g. ['1', '2', '2', '3'])
    assert p2_measures == ["1", "2", "3"]
    assert len(p2_measures) == 3


def test_merge_strips_ghost_measures_and_keeps_parts_in_lockstep(tmp_path: Path):
    """Regression test: Ghost empty measure on page 1 in P2 must be removed before page 2 is merged."""
    page1_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <score-partwise version="3.1">
      <part-list>
        <score-part id="P1"><part-name>Soprano</part-name></score-part>
        <score-part id="P2"><part-name>Alto</part-name></score-part>
      </part-list>
      <part id="P1">
        <measure number="1"><note><pitch><step>C</step><octave>5</octave></pitch><duration>4</duration></note></measure>
        <measure number="2"><note><pitch><step>D</step><octave>5</octave></pitch><duration>4</duration></note></measure>
      </part>
      <part id="P2">
        <measure number="1"><note><pitch><step>E</step><octave>4</octave></pitch><duration>4</duration></note></measure>
        <measure number="2"><print new-system="yes"/></measure>
        <measure number="3"><note><pitch><step>F</step><octave>4</octave></pitch><duration>4</duration></note></measure>
      </part>
    </score-partwise>"""

    page2_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <score-partwise version="3.1">
      <part-list>
        <score-part id="P1"><part-name>Soprano</part-name></score-part>
        <score-part id="P2"><part-name>Alto</part-name></score-part>
      </part-list>
      <part id="P1">
        <measure number="1"><note><pitch><step>G</step><octave>5</octave></pitch><duration>4</duration></note></measure>
      </part>
      <part id="P2">
        <measure number="1"><note><pitch><step>A</step><octave>4</octave></pitch><duration>4</duration></note></measure>
      </part>
    </score-partwise>"""

    p1 = tmp_path / "p1_ghost.musicxml"
    p2 = tmp_path / "p2_ghost.musicxml"
    p1.write_text(page1_xml, encoding="utf-8")
    p2.write_text(page2_xml, encoding="utf-8")

    out = tmp_path / "merged_ghost_clean.musicxml"
    merge_musicxml_files([p1, p2], out)

    tree = ET.parse(out)
    root = tree.getroot()
    p1_measures = [m.get("number") for m in root.findall(".//part[@id='P1']/measure")]
    p2_measures = [m.get("number") for m in root.findall(".//part[@id='P2']/measure")]
    assert p1_measures == ["1", "2", "3"]
    assert p2_measures == ["1", "2", "3"]


def test_merge_new_parts_on_subsequent_page_creates_valid_whole_rests_and_attributes(tmp_path: Path):
    """
    Regression test: When a part enters on a subsequent page,
    its padded measures must include valid <duration>, <voice>, <type>whole</type>,
    and measure 1 must define <attributes> to avoid OSMD 'duration is not valid: u' crash.
    """
    page1_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <score-partwise version="4.0">
      <part-list>
        <score-part id="P1"><part-name>Soprano</part-name></score-part>
      </part-list>
      <part id="P1">
        <measure number="1">
          <attributes>
            <divisions>8</divisions>
            <key><fifths>-1</fifths></key>
            <time><beats>4</beats><beat-type>4</beat-type></time>
            <clef><sign>G</sign><line>2</line></clef>
          </attributes>
          <note><pitch><step>C</step><octave>5</octave></pitch><duration>32</duration></note>
        </measure>
      </part>
    </score-partwise>"""

    page2_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <score-partwise version="4.0">
      <part-list>
        <score-part id="P1"><part-name>Soprano</part-name></score-part>
        <score-part id="P2"><part-name>Bass</part-name></score-part>
      </part-list>
      <part id="P1">
        <measure number="1">
          <note><pitch><step>D</step><octave>5</octave></pitch><duration>32</duration></note>
        </measure>
      </part>
      <part id="P2">
        <measure number="1">
          <attributes>
            <divisions>8</divisions>
            <clef><sign>F</sign><line>4</line></clef>
          </attributes>
          <note><pitch><step>G</step><octave>2</octave></pitch><duration>32</duration></note>
        </measure>
      </part>
    </score-partwise>"""

    p1 = tmp_path / "p1_satb.musicxml"
    p2 = tmp_path / "p2_satb.musicxml"
    p1.write_text(page1_xml, encoding="utf-8")
    p2.write_text(page2_xml, encoding="utf-8")

    out = tmp_path / "merged_satb_clean.musicxml"
    merge_musicxml_files([p1, p2], out)

    tree = ET.parse(out)
    root = tree.getroot()
    p2_m1 = root.find(".//part[@id='P2']/measure[@number='1']")
    assert p2_m1 is not None

    # Measure 1 of newly introduced P2 MUST have attributes with divisions and time
    attr = p2_m1.find("attributes")
    assert attr is not None
    assert attr.findtext("divisions") == "8"
    assert attr.findtext("time/beats") == "4"
    assert attr.findtext("time/beat-type") == "4"
    # P2 clef should be carried over into measure 1
    assert attr.findtext("clef/sign") == "F"

    # Padded note in measure 1 must have rest measure="yes", duration, voice, and type
    note = p2_m1.find("note")
    assert note is not None
    rest = note.find("rest")
    assert rest is not None and rest.get("measure") == "yes"
    assert note.findtext("duration") == "32"
    assert note.findtext("voice") == "1"
    assert note.findtext("type") == "whole"


def test_merge_entering_solo_staff_with_continuing_grandstaff(tmp_path: Path):
    """
    Regression test: When page 1 has a 2-staff choir grandstaff and page 2 introduces
    a 1-staff descant/solo part above the choir grandstaff (such that page 2 has [Solo, Choir]),
    the stitcher must align the 2-staff Choir part with page 1's Choir part, rather than
    accidentally matching Solo with Choir by raw sequential index.
    """
    page1_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <score-partwise version="4.0">
      <part-list>
        <score-part id="P1"><part-name>Choir</part-name></score-part>
      </part-list>
      <part id="P1">
        <measure number="1">
          <attributes>
            <divisions>8</divisions>
            <staves>2</staves>
            <clef number="1"><sign>G</sign><line>2</line></clef>
            <clef number="2"><sign>F</sign><line>4</line></clef>
          </attributes>
          <note><pitch><step>C</step><octave>4</octave></pitch><duration>32</duration><staff>1</staff><lyric><text>Doo</text></lyric></note>
        </measure>
      </part>
    </score-partwise>"""

    # Page 2 has Part 1: Solo/Descant (1 staff, G clef), Part 2: Choir (2 staves, G+F clefs)
    page2_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <score-partwise version="4.0">
      <part-list>
        <score-part id="P1"><part-name>Solo</part-name></score-part>
        <score-part id="P2"><part-name>Choir</part-name></score-part>
      </part-list>
      <part id="P1">
        <measure number="1">
          <attributes>
            <divisions>8</divisions>
            <clef><sign>G</sign><line>2</line></clef>
          </attributes>
          <note><pitch><step>E</step><octave>5</octave></pitch><duration>32</duration><lyric><text>Solo</text></lyric></note>
        </measure>
      </part>
      <part id="P2">
        <measure number="1">
          <attributes>
            <divisions>8</divisions>
            <staves>2</staves>
            <clef number="1"><sign>G</sign><line>2</line></clef>
            <clef number="2"><sign>F</sign><line>4</line></clef>
          </attributes>
          <note><pitch><step>C</step><octave>4</octave></pitch><duration>32</duration><staff>1</staff><lyric><text>Choir</text></lyric></note>
        </measure>
      </part>
    </score-partwise>"""

    p1 = tmp_path / "p1_descant.musicxml"
    p2 = tmp_path / "p2_descant.musicxml"
    p1.write_text(page1_xml, encoding="utf-8")
    p2.write_text(page2_xml, encoding="utf-8")

    out = tmp_path / "merged_descant.musicxml"
    merge_musicxml_files([p1, p2], out)

    tree = ET.parse(out)
    root = tree.getroot()

    parts = root.findall(".//part")
    assert len(parts) == 2

    # P1 (Choir) must have 2 measures: measure 1 from p1, measure 2 from p2's Choir (P2)
    p1_measures = parts[0].findall("measure")
    assert len(p1_measures) == 2
    lyr0 = p1_measures[0].find(".//lyric/text")
    assert lyr0 is not None and lyr0.text == "Doo"
    lyr1 = p1_measures[1].find(".//lyric/text")
    assert lyr1 is not None and lyr1.text == "Choir"

    # P2 (Solo/Descant) must have measure 1 as whole rest, measure 2 with solo note
    p2_measures = parts[1].findall("measure")
    assert len(p2_measures) == 2
    assert p2_measures[0].find(".//rest") is not None
    lyr_solo = p2_measures[1].find(".//lyric/text")
    assert lyr_solo is not None and lyr_solo.text == "Solo"


def test_merge_4_part_satb_with_5_part_solo_plus_satb(tmp_path: Path):
    """
    Regression test: Page 1 has 4 single-staff SATB parts (G, G, G, F)
    and Page 6 has 5 single-staff parts (Solo + SATB: G, G, G, G, F).
    Stitcher must align Page 1's S, A, T, B with Page 6's S, A, T, B (parts 2..5)
    and insert Page 6's entering Solo (part 1) at the top of part-list as Solo.
    """
    page1_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <score-partwise version="3.1">
      <part-list>
        <score-part id="P1"><part-name>Soprano</part-name><part-abbreviation>S</part-abbreviation></score-part>
        <score-part id="P2"><part-name>Alto</part-name><part-abbreviation>A</part-abbreviation></score-part>
        <score-part id="P3"><part-name>Tenor</part-name><part-abbreviation>T</part-abbreviation></score-part>
        <score-part id="P4"><part-name>Bass</part-name><part-abbreviation>B</part-abbreviation></score-part>
      </part-list>
      <part id="P1"><measure number="1"><attributes><divisions>8</divisions><time><beats>4</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes><note><pitch><step>B</step><octave>4</octave></pitch><duration>32</duration><voice>1</voice><type>whole</type><lyric number="1"><text>Doo</text></lyric></note></measure></part>
      <part id="P2"><measure number="1"><attributes><divisions>8</divisions><time><beats>4</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes><note><pitch><step>G</step><octave>4</octave></pitch><duration>32</duration><voice>1</voice><type>whole</type><lyric number="1"><text>Doo</text></lyric></note></measure></part>
      <part id="P3"><measure number="1"><attributes><divisions>8</divisions><time><beats>4</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes><note><pitch><step>D</step><octave>4</octave></pitch><duration>32</duration><voice>1</voice><type>whole</type><lyric number="1"><text>Doo</text></lyric></note></measure></part>
      <part id="P4"><measure number="1"><attributes><divisions>8</divisions><time><beats>4</beats><beat-type>4</beat-type></time><clef><sign>F</sign><line>4</line></clef></attributes><note><pitch><step>G</step><octave>2</octave></pitch><duration>32</duration><voice>1</voice><type>whole</type><lyric number="1"><text>Doo</text></lyric></note></measure></part>
    </score-partwise>"""

    page6_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <score-partwise version="3.1">
      <part-list>
        <score-part id="P1"><part-name>Solo</part-name><part-abbreviation>Solo</part-abbreviation></score-part>
        <score-part id="P2"><part-name>Soprano</part-name><part-abbreviation>S</part-abbreviation></score-part>
        <score-part id="P3"><part-name>Alto</part-name><part-abbreviation>A</part-abbreviation></score-part>
        <score-part id="P4"><part-name>Tenor</part-name><part-abbreviation>T</part-abbreviation></score-part>
        <score-part id="P5"><part-name>Bass</part-name><part-abbreviation>B</part-abbreviation></score-part>
      </part-list>
      <part id="P1"><measure number="1"><attributes><divisions>8</divisions><time><beats>4</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes><note><pitch><step>D</step><octave>5</octave></pitch><duration>32</duration><voice>1</voice><type>whole</type><lyric number="1"><text>Morning</text></lyric></note></measure></part>
      <part id="P2"><measure number="1"><attributes><divisions>8</divisions><time><beats>4</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes><note><pitch><step>B</step><octave>4</octave></pitch><duration>32</duration><voice>1</voice><type>whole</type><lyric number="1"><text>Here</text></lyric></note></measure></part>
      <part id="P3"><measure number="1"><attributes><divisions>8</divisions><time><beats>4</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes><note><pitch><step>G</step><octave>4</octave></pitch><duration>32</duration><voice>1</voice><type>whole</type><lyric number="1"><text>Here</text></lyric></note></measure></part>
      <part id="P4"><measure number="1"><attributes><divisions>8</divisions><time><beats>4</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes><note><pitch><step>D</step><octave>4</octave></pitch><duration>32</duration><voice>1</voice><type>whole</type><lyric number="1"><text>Here</text></lyric></note></measure></part>
      <part id="P5"><measure number="1"><attributes><divisions>8</divisions><time><beats>4</beats><beat-type>4</beat-type></time><clef><sign>F</sign><line>4</line></clef></attributes><note><pitch><step>G</step><octave>2</octave></pitch><duration>32</duration><voice>1</voice><type>whole</type><lyric number="1"><text>Here</text></lyric></note></measure></part>
    </score-partwise>"""

    p1 = tmp_path / "p1_solo.musicxml"
    p6 = tmp_path / "p6_solo.musicxml"
    p1.write_text(page1_xml, encoding="utf-8")
    p6.write_text(page6_xml, encoding="utf-8")

    out = tmp_path / "merged_solo.musicxml"
    merge_musicxml_files([p1, p6], out)

    tree = ET.parse(out)
    root = tree.getroot()

    score_parts = root.findall("./part-list/score-part")
    names = [sp.findtext("part-name") for sp in score_parts]
    abbrs = [sp.findtext("part-abbreviation") for sp in score_parts]
    assert names == ["Solo", "Soprano", "Alto", "Tenor", "Bass"]
    assert abbrs == ["Solo", "S", "A", "T", "B"]

    # Solo (first part in part-list) has rest in m.1 and "Morning" in m.2
    solo_id = score_parts[0].get("id")
    solo_part = root.find(f"./part[@id='{solo_id}']")
    assert solo_part is not None
    solo_measures = solo_part.findall("measure")
    assert len(solo_measures) == 2
    assert solo_measures[0].find(".//rest") is not None
    assert solo_measures[1].findtext(".//lyric/text") == "Morning"

    # Bass (fifth part in part-list) has "Doo" in m.1 and "Here" in m.2
    bass_id = score_parts[4].get("id")
    bass_part = root.find(f"./part[@id='{bass_id}']")
    assert bass_part is not None
    bass_measures = bass_part.findall("measure")
    assert len(bass_measures) == 2
    assert bass_measures[0].findtext(".//lyric/text") == "Doo"
    assert bass_measures[1].findtext(".//lyric/text") == "Here"


def test_stitch_satb_piano_with_satbarb_expansion(tmp_path: Path):
    """
    Regression test for a score where page 1 has SATB + Piano (5 parts).
    Page 2 has S, A, T, Barítono, Bass (5 parts, Piano resting).
    Stitcher must keep Piano as Piano (GM 1, resting in m.2) and add Barítono (resting in m.1, singing in m.2),
    positioning Barítono in the vocal choir above Piano.
    """
    page1_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <score-partwise version="3.1">
      <part-list>
        <score-part id="P1"><part-name>Soprano</part-name><part-abbreviation>S</part-abbreviation></score-part>
        <score-part id="P2"><part-name>Alto</part-name><part-abbreviation>A</part-abbreviation></score-part>
        <score-part id="P3"><part-name>Tenor</part-name><part-abbreviation>T</part-abbreviation></score-part>
        <score-part id="P4"><part-name>Bass</part-name><part-abbreviation>B</part-abbreviation></score-part>
        <score-part id="P5"><part-name>Piano</part-name><part-abbreviation>Pno</part-abbreviation></score-part>
      </part-list>
      <part id="P1"><measure number="1"><attributes><divisions>4</divisions><time><beats>3</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes><note><pitch><step>D</step><octave>4</octave></pitch><duration>12</duration><voice>1</voice><type>half</type><lyric><text>light</text></lyric></note></measure></part>
      <part id="P2"><measure number="1"><attributes><divisions>4</divisions><time><beats>3</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes><note><pitch><step>A</step><octave>3</octave></pitch><duration>12</duration><voice>1</voice><type>half</type><lyric><text>light</text></lyric></note></measure></part>
      <part id="P3"><measure number="1"><attributes><divisions>4</divisions><time><beats>3</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes><note><pitch><step>F</step><octave>3</octave></pitch><duration>12</duration><voice>1</voice><type>half</type><lyric><text>light</text></lyric></note></measure></part>
      <part id="P4"><measure number="1"><attributes><divisions>4</divisions><time><beats>3</beats><beat-type>4</beat-type></time><clef><sign>F</sign><line>4</line></clef></attributes><note><pitch><step>D</step><octave>3</octave></pitch><duration>12</duration><voice>1</voice><type>half</type><lyric><text>light</text></lyric></note></measure></part>
      <part id="P5"><measure number="1"><attributes><divisions>4</divisions><time><beats>3</beats><beat-type>4</beat-type></time><staves>2</staves><clef><sign>G</sign><line>2</line></clef><clef><sign>F</sign><line>4</line></clef></attributes><note><pitch><step>D</step><octave>3</octave></pitch><duration>12</duration><voice>1</voice><type>half</type><staff>1</staff></note></measure></part>
    </score-partwise>"""

    page2_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <score-partwise version="3.1">
      <part-list>
        <score-part id="P1"><part-name>Soprano</part-name><part-abbreviation>S</part-abbreviation></score-part>
        <score-part id="P2"><part-name>Alto</part-name><part-abbreviation>A</part-abbreviation></score-part>
        <score-part id="P3"><part-name>Tenor</part-name><part-abbreviation>T</part-abbreviation></score-part>
        <score-part id="P4"><part-name>Barítono</part-name><part-abbreviation>Bar</part-abbreviation></score-part>
        <score-part id="P5"><part-name>Bass</part-name><part-abbreviation>B</part-abbreviation></score-part>
      </part-list>
      <part id="P1"><measure number="1"><attributes><divisions>4</divisions><time><beats>3</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes><note><pitch><step>D</step><octave>4</octave></pitch><duration>12</duration><voice>1</voice><type>half</type><lyric><text>river</text></lyric></note></measure></part>
      <part id="P2"><measure number="1"><attributes><divisions>4</divisions><time><beats>3</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes><note><pitch><step>A</step><octave>3</octave></pitch><duration>12</duration><voice>1</voice><type>half</type><lyric><text>river</text></lyric></note></measure></part>
      <part id="P3"><measure number="1"><attributes><divisions>4</divisions><time><beats>3</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes><note><pitch><step>F</step><octave>3</octave></pitch><duration>12</duration><voice>1</voice><type>half</type><lyric><text>river</text></lyric></note></measure></part>
      <part id="P4"><measure number="1"><attributes><divisions>4</divisions><time><beats>3</beats><beat-type>4</beat-type></time><clef><sign>F</sign><line>4</line></clef></attributes><note><pitch><step>D</step><octave>3</octave></pitch><duration>12</duration><voice>1</voice><type>half</type><lyric><text>baritone_river</text></lyric></note></measure></part>
      <part id="P5"><measure number="1"><attributes><divisions>4</divisions><time><beats>3</beats><beat-type>4</beat-type></time><clef><sign>F</sign><line>4</line></clef></attributes><note><pitch><step>A</step><octave>2</octave></pitch><duration>12</duration><voice>1</voice><type>half</type><lyric><text>bass_river</text></lyric></note></measure></part>
    </score-partwise>"""

    p1 = tmp_path / "p1.musicxml"
    p2 = tmp_path / "p2.musicxml"
    p1.write_text(page1_xml, encoding="utf-8")
    p2.write_text(page2_xml, encoding="utf-8")

    out = tmp_path / "merged_satbarb.musicxml"
    merge_musicxml_files([p1, p2], out)

    tree = ET.parse(out)
    root = tree.getroot()

    score_parts = root.findall("./part-list/score-part")
    names = [sp.findtext("part-name") for sp in score_parts]
    abbrs = [sp.findtext("part-abbreviation") for sp in score_parts]

    # Order must be SATBarB + Piano
    assert names == ["Soprano", "Alto", "Tenor", "Barítono", "Bass", "Piano"]
    assert abbrs == ["S", "A", "T", "Bar", "B", "Pno"]

    # Barítono is 4th part: rest in m.1, baritone_river in m.2
    bar_part_id = score_parts[3].get("id")
    bar_part = root.find(f"./part[@id='{bar_part_id}']")
    assert bar_part is not None
    bar_measures = bar_part.findall("measure")
    assert len(bar_measures) == 2
    assert bar_measures[0].find(".//rest") is not None
    assert bar_measures[1].findtext(".//lyric/text") == "baritone_river"

    # Bass is 5th part: heart in m.1, bass_river in m.2
    bass_part_id = score_parts[4].get("id")
    bass_part = root.find(f"./part[@id='{bass_part_id}']")
    assert bass_part is not None
    bass_measures = bass_part.findall("measure")
    assert len(bass_measures) == 2
    assert bass_measures[0].findtext(".//lyric/text") == "light"
    assert bass_measures[1].findtext(".//lyric/text") == "bass_river"

    # Piano is 6th part: note in m.1, rest in m.2
    piano_part_id = score_parts[5].get("id")
    piano_part = root.find(f"./part[@id='{piano_part_id}']")
    assert piano_part is not None
    piano_measures = piano_part.findall("measure")
    assert len(piano_measures) == 2
    assert piano_measures[0].find(".//note/pitch") is not None
    assert piano_measures[1].find(".//rest") is not None
    assert score_parts[5].findtext("midi-instrument/midi-program") == "1"






