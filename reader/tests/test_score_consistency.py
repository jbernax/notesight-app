"""Unit tests for score consistency post-processing rules."""

import xml.etree.ElementTree as ET
from pathlib import Path
import pytest

from app.services.score_consistency import (
    align_key_and_time_signatures,
    align_system_break_measures,
    fix_tenor_octave_and_clef,
    infer_and_align_measure_time_signatures,
    remove_empty_ghost_measures,
    repair_cross_part_rhythm_outliers,
    repair_score_consistency,
)


def test_fix_tenor_octave_and_clef() -> None:
    xml_data = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="3.1">
  <part-list>
    <score-part id="P1"><part-name>Tenor</part-name></score-part>
  </part-list>
  <part id="P1">
    <measure number="1">
      <attributes>
        <clef><sign>G</sign><line>2</line></clef>
      </attributes>
      <note><pitch><step>C</step><octave>5</octave></pitch><duration>4</duration></note>
      <note><pitch><step>E</step><octave>4</octave></pitch><duration>4</duration></note>
    </measure>
  </part>
</score-partwise>
"""
    root = ET.fromstring(xml_data)
    count = fix_tenor_octave_and_clef(root)
    assert count == 1

    clef = root.find(".//part[@id='P1']//clef")
    assert clef is not None
    assert clef.findtext("clef-octave-change") == "-1"

    notes = root.findall(".//part[@id='P1']//note")
    # C5 should become C4, E4 should become E3
    assert notes[0].findtext("pitch/octave") == "4"
    assert notes[1].findtext("pitch/octave") == "3"


def test_align_key_and_time_signatures_majority_vote() -> None:
    xml_data = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="3.1">
  <part-list>
    <score-part id="P1"><part-name>Soprano</part-name></score-part>
    <score-part id="P2"><part-name>Alto</part-name></score-part>
    <score-part id="P3"><part-name>Tenor</part-name></score-part>
  </part-list>
  <part id="P1">
    <measure number="1">
      <attributes>
        <key><fifths>2</fifths></key>
        <time><beats>4</beats><beat-type>4</beat-type></time>
      </attributes>
      <note><rest/><duration>4</duration></note>
    </measure>
  </part>
  <part id="P2">
    <measure number="1">
      <attributes>
        <key><fifths>0</fifths></key>
        <time><beats>4</beats><beat-type>4</beat-type></time>
      </attributes>
      <note><rest/><duration>4</duration></note>
    </measure>
  </part>
  <part id="P3">
    <measure number="1">
      <attributes>
        <key><fifths>2</fifths></key>
        <time><beats>4</beats><beat-type>4</beat-type></time>
      </attributes>
      <note><rest/><duration>4</duration></note>
    </measure>
  </part>
</score-partwise>
"""
    root = ET.fromstring(xml_data)
    fixed = align_key_and_time_signatures(root)
    assert fixed > 0

    # Part 2 should now have fifths=2 (majority vote was 2 vs 0)
    p2_key = root.find(".//part[@id='P2']//measure[@number='1']//key/fifths")
    assert p2_key is not None
    assert p2_key.text == "2"


def test_remove_empty_ghost_measures_carries_forward_print_and_renumbers() -> None:
    xml_data = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="3.1">
  <part-list>
    <score-part id="P1"><part-name>Soprano</part-name></score-part>
    <score-part id="P2"><part-name>Alto</part-name></score-part>
  </part-list>
  <part id="P1">
    <measure number="1">
      <note><pitch><step>A</step><octave>4</octave></pitch><duration>3</duration></note>
    </measure>
    <measure number="2">
      <note><pitch><step>B</step><octave>4</octave></pitch><duration>4</duration></note>
    </measure>
  </part>
  <part id="P2">
    <measure number="1">
      <note><pitch><step>F</step><octave>4</octave></pitch><duration>3</duration></note>
    </measure>
    <measure number="2">
      <print new-system="yes"/>
    </measure>
    <measure number="3">
      <note><pitch><step>G</step><octave>4</octave></pitch><duration>4</duration></note>
    </measure>
  </part>
</score-partwise>
"""
    root = ET.fromstring(xml_data)
    removed = remove_empty_ghost_measures(root)
    assert removed == 1

    p1_measures = root.findall(".//part[@id='P1']/measure")
    p2_measures = root.findall(".//part[@id='P2']/measure")
    assert [m.get("number") for m in p1_measures] == ["1", "2"]
    assert [m.get("number") for m in p2_measures] == ["1", "2"]
    assert p2_measures[1].find("print") is not None


def test_repair_cross_part_rhythm_outliers_homophonic_and_spurious_rest() -> None:
    xml_data = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="3.1">
  <part-list>
    <score-part id="P1"><part-name>S</part-name></score-part>
    <score-part id="P2"><part-name>A</part-name></score-part>
    <score-part id="P3"><part-name>T</part-name></score-part>
  </part-list>
  <part id="P1">
    <measure number="1">
      <attributes><divisions>2</divisions><time><beats>3</beats><beat-type>4</beat-type></time></attributes>
      <note><pitch><step>A</step><octave>4</octave></pitch><duration>3</duration><type>quarter</type><dot/></note>
      <note><pitch><step>B</step><octave>4</octave></pitch><duration>1</duration><type>eighth</type></note>
      <note><pitch><step>C</step><octave>5</octave></pitch><duration>2</duration><type>quarter</type></note>
    </measure>
  </part>
  <part id="P2">
    <measure number="1">
      <attributes><divisions>2</divisions><time><beats>3</beats><beat-type>4</beat-type></time></attributes>
      <note><pitch><step>F</step><octave>4</octave></pitch><duration>3</duration><type>quarter</type><dot/></note>
      <note><pitch><step>G</step><octave>4</octave></pitch><duration>1</duration><type>eighth</type></note>
      <note><pitch><step>A</step><octave>4</octave></pitch><duration>2</duration><type>quarter</type></note>
    </measure>
  </part>
  <part id="P3">
    <measure number="1">
      <attributes><divisions>2</divisions><time><beats>3</beats><beat-type>4</beat-type></time></attributes>
      <note><pitch><step>D</step><octave>4</octave></pitch><duration>2</duration><type>quarter</type></note>
      <note><pitch><step>D</step><octave>4</octave></pitch><duration>1</duration><type>eighth</type></note>
      <note><pitch><step>E</step><octave>4</octave></pitch><duration>2</duration><type>quarter</type></note>
    </measure>
  </part>
</score-partwise>
"""
    root = ET.fromstring(xml_data)
    repaired = repair_cross_part_rhythm_outliers(root)
    assert repaired == 1
    p3_first = root.find(".//part[@id='P3']/measure[@number='1']/note[1]")
    assert p3_first is not None
    assert p3_first.findtext("duration") == "3"
    assert p3_first.find("dot") is not None


def test_infer_and_align_measure_time_signatures_mixed_meter_and_pickup() -> None:
    xml_data = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="3.1">
  <part-list>
    <score-part id="P1"><part-name>S</part-name></score-part>
    <score-part id="P2"><part-name>A</part-name></score-part>
  </part-list>
  <part id="P1">
    <measure number="1">
      <attributes><divisions>2</divisions><time><beats>3</beats><beat-type>4</beat-type></time></attributes>
      <note><pitch><step>D</step><octave>4</octave></pitch><duration>3</duration></note>
    </measure>
    <measure number="2">
      <note><pitch><step>F</step><octave>4</octave></pitch><duration>6</duration></note>
    </measure>
    <measure number="3">
      <attributes><time><beats>3</beats><beat-type>4</beat-type></time></attributes>
      <note><pitch><step>G</step><octave>4</octave></pitch><duration>8</duration></note>
    </measure>
    <measure number="4">
      <note><pitch><step>A</step><octave>4</octave></pitch><duration>6</duration></note>
    </measure>
  </part>
  <part id="P2">
    <measure number="1">
      <attributes><divisions>2</divisions><time><beats>3</beats><beat-type>4</beat-type></time></attributes>
      <note><pitch><step>A</step><octave>3</octave></pitch><duration>3</duration></note>
    </measure>
    <measure number="2">
      <note><pitch><step>D</step><octave>4</octave></pitch><duration>6</duration></note>
    </measure>
    <measure number="3">
      <attributes><time><beats>3</beats><beat-type>4</beat-type></time></attributes>
      <note><pitch><step>E</step><octave>4</octave></pitch><duration>8</duration></note>
    </measure>
    <measure number="4">
      <note><pitch><step>F</step><octave>4</octave></pitch><duration>6</duration></note>
    </measure>
  </part>
</score-partwise>
"""
    root = ET.fromstring(xml_data)
    updated = infer_and_align_measure_time_signatures(root)
    assert updated > 0

    m1 = root.find(".//part[@id='P1']/measure[@number='1']")
    m3 = root.find(".//part[@id='P1']/measure[@number='3']")
    m4 = root.find(".//part[@id='P1']/measure[@number='4']")
    assert m1 is not None and m1.get("implicit") == "yes"
    assert m3 is not None and m3.findtext(".//time/beats") == "4"
    assert m4 is not None and m4.findtext(".//time/beats") == "3"


def test_align_barlines_and_repeats_propagates_partial_repeats_and_fixes_homr_location() -> None:
    from app.services.score_consistency import align_barlines_and_repeats

    xml_data = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="4.0">
  <part-list>
    <score-part id="P1"><part-name>S</part-name></score-part>
    <score-part id="P2"><part-name>A</part-name></score-part>
    <score-part id="P3"><part-name>T</part-name></score-part>
    <score-part id="P4"><part-name>B</part-name></score-part>
  </part-list>
  <part id="P1">
    <measure number="5">
      <barline location="right"><repeat direction="forward"/></barline>
      <note><pitch><step>B</step><octave>4</octave></pitch><duration>6</duration></note>
    </measure>
    <measure number="8">
      <barline location="left"><ending number="1" type="start">1.</ending></barline>
      <note><pitch><step>B</step><octave>4</octave></pitch><duration>6</duration></note>
      <barline location="right"><ending number="1" type="stop"/><repeat direction="backward"/></barline>
    </measure>
  </part>
  <part id="P2">
    <measure number="5">
      <note><pitch><step>G</step><octave>4</octave></pitch><duration>6</duration></note>
    </measure>
    <measure number="8">
      <note><pitch><step>E</step><octave>4</octave></pitch><duration>6</duration></note>
      <barline location="right"><repeat direction="backward"/></barline>
    </measure>
  </part>
  <part id="P3">
    <measure number="5">
      <barline location="right"><repeat direction="forward"/></barline>
      <note><pitch><step>B</step><octave>3</octave></pitch><duration>6</duration></note>
    </measure>
    <measure number="8">
      <note><pitch><step>B</step><octave>3</octave></pitch><duration>6</duration></note>
      <barline location="right"><repeat direction="backward"/></barline>
    </measure>
  </part>
  <part id="P4">
    <measure number="5">
      <note><pitch><step>E</step><octave>3</octave></pitch><duration>6</duration></note>
    </measure>
    <measure number="8">
      <note><pitch><step>E</step><octave>3</octave></pitch><duration>6</duration></note>
      <barline location="right"><repeat direction="backward"/></barline>
    </measure>
  </part>
</score-partwise>
"""
    root = ET.fromstring(xml_data)
    updated = align_barlines_and_repeats(root)
    assert updated > 0

    for pid in ("P1", "P2", "P3", "P4"):
        m5 = root.find(f".//part[@id='{pid}']/measure[@number='5']")
        assert m5 is not None
        left_bl = m5.find("barline[@location='left']")
        assert left_bl is not None
        assert left_bl.findtext("bar-style") == "heavy-light"
        assert left_bl.find("repeat[@direction='forward']") is not None
        assert m5.find("barline[@location='right']") is None

        m8 = root.find(f".//part[@id='{pid}']/measure[@number='8']")
        assert m8 is not None
        assert m8.find("barline[@location='left']/ending[@number='1'][@type='start']") is not None
        right_bl = m8.find("barline[@location='right']")
        assert right_bl is not None
        assert right_bl.findtext("bar-style") == "light-heavy"
        assert right_bl.find("ending[@number='1'][@type='stop']") is not None
        assert right_bl.find("repeat[@direction='backward']") is not None


def test_normalize_whole_measure_rests_prevents_false_8_8_in_6_8_meter() -> None:
    from app.services.musicxml_sanitizer import sanitize_measure_rests_and_durations

    xml_data = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="4.0">
  <part-list>
    <score-part id="P1"><part-name>Soprano</part-name></score-part>
    <score-part id="P2"><part-name>Contralto</part-name></score-part>
    <score-part id="P3"><part-name>Tenor</part-name></score-part>
    <score-part id="P4"><part-name>Bajo</part-name></score-part>
  </part-list>
  <part id="P1">
    <measure number="1">
      <attributes><divisions>4</divisions></attributes>
      <attributes><key><fifths>1</fifths></key><time><beats>6</beats><beat-type>8</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes>
      <note><pitch><step>B</step><octave>4</octave></pitch><duration>12</duration><type>half</type><dot/></note>
    </measure>
    <measure number="2">
      <note><rest/><duration>16</duration><type>whole</type></note>
    </measure>
  </part>
  <part id="P2">
    <measure number="1">
      <attributes><divisions>4</divisions></attributes>
      <attributes><key><fifths>1</fifths></key><time><beats>6</beats><beat-type>8</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes>
      <note><pitch><step>G</step><octave>4</octave></pitch><duration>12</duration><type>half</type><dot/></note>
    </measure>
    <measure number="2">
      <note><rest/><duration>16</duration><type>whole</type></note>
    </measure>
  </part>
  <part id="P3">
    <measure number="1">
      <attributes><divisions>4</divisions></attributes>
      <attributes><key><fifths>1</fifths></key><time><beats>6</beats><beat-type>8</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes>
      <note><pitch><step>E</step><octave>4</octave></pitch><duration>12</duration><type>half</type><dot/></note>
    </measure>
    <measure number="2">
      <note><rest/><duration>16</duration><type>whole</type></note>
    </measure>
  </part>
  <part id="P4">
    <measure number="1">
      <attributes><divisions>4</divisions></attributes>
      <attributes><key><fifths>1</fifths></key><time><beats>6</beats><beat-type>8</beat-type></time><clef><sign>F</sign><line>4</line></clef></attributes>
      <note><pitch><step>E</step><octave>3</octave></pitch><duration>12</duration><type>half</type><dot/></note>
    </measure>
    <measure number="2">
      <note><pitch><step>B</step><octave>3</octave></pitch><duration>6</duration><type>quarter</type><dot/></note>
      <note><pitch><step>G</step><octave>3</octave></pitch><duration>6</duration><type>quarter</type><dot/></note>
    </measure>
  </part>
</score-partwise>
"""
    root = ET.fromstring(xml_data)
    repair_score_consistency(root)
    sanitize_measure_rests_and_durations(root)

    # Measure 1 must have only ONE <time> element (6/8, never 4/4)
    for pid in ("P1", "P2", "P3", "P4"):
        m1_times = root.findall(f".//part[@id='{pid}']/measure[@number='1']//time")
        assert len(m1_times) == 1
        assert m1_times[0].findtext("beats") == "6"
        assert m1_times[0].findtext("beat-type") == "8"

    # Measure 2 resting parts P1..P3 must have <rest measure="yes"/> with duration 12, and NO 8/8 time change
    for pid in ("P1", "P2", "P3"):
        m2 = root.find(f".//part[@id='{pid}']/measure[@number='2']")
        assert m2 is not None
        assert m2.find(".//time") is None
        rest_note = m2.find("note")
        assert rest_note is not None
        rest_el = rest_note.find("rest")
        assert rest_el is not None and rest_el.get("measure") == "yes"
        assert rest_note.findtext("duration") == "12"


def test_align_system_break_measures_prunes_courtesy_ghost_measures() -> None:
    """Verify align_system_break_measures removes orphan measures wedged between double barlines and new-system breaks."""
    xml_data = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="3.1">
  <part-list>
    <score-part id="P1"><part-name>Soprano</part-name></score-part>
    <score-part id="P2"><part-name>Alto</part-name></score-part>
  </part-list>
  <part id="P1">
    <measure number="1">
      <note><pitch><step>C</step><octave>4</octave></pitch><duration>4</duration></note>
      <barline location="right"><bar-style>light-light</bar-style></barline>
    </measure>
    <measure number="2">
      <print new-system="yes"/>
      <attributes><key><fifths>4</fifths></key></attributes>
      <note><pitch><step>G</step><octave>4</octave></pitch><duration>4</duration><lyric><text>rá</text></lyric></note>
    </measure>
  </part>
  <part id="P2">
    <measure number="1">
      <note><pitch><step>E</step><octave>4</octave></pitch><duration>4</duration></note>
      <barline location="right"><bar-style>light-light</bar-style></barline>
    </measure>
    <measure number="2">
      <attributes><key><fifths>4</fifths></key></attributes>
      <note><pitch><step>B</step><octave>3</octave></pitch><duration>4</duration></note>
    </measure>
    <measure number="3">
      <print new-system="yes"/>
      <note><rest/><duration>4</duration></note>
    </measure>
  </part>
</score-partwise>
"""
    root = ET.fromstring(xml_data)
    removed = align_system_break_measures(root)
    assert removed == 1

    p1_measures = root.findall(".//part[@id='P1']/measure")
    p2_measures = root.findall(".//part[@id='P2']/measure")
    assert len(p1_measures) == 2
    assert len(p2_measures) == 2

    # Measure 2 in both parts must now have print new-system="yes"
    assert p1_measures[1].find("print[@new-system='yes']") is not None
    assert p2_measures[1].find("print[@new-system='yes']") is not None

    # Key fifths=4 must be carried forward into P2 Measure 2
    p2_key = p2_measures[1].find(".//attributes/key/fifths")
    assert p2_key is not None and p2_key.text == "4"


def test_align_system_break_measures_removes_lagging_extra_rest_measure() -> None:
    """Verify align_system_break_measures removes a lagging extra whole rest measure before a system break."""
    xml_data = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="3.1">
  <part-list>
    <score-part id="P1"><part-name>Soprano</part-name></score-part>
    <score-part id="P2"><part-name>Alto</part-name></score-part>
    <score-part id="P3"><part-name>Tenor</part-name></score-part>
  </part-list>
  <part id="P1">
    <measure number="1">
      <print new-system="yes"/>
      <note><pitch><step>C</step><octave>4</octave></pitch><duration>4</duration><lyric><text>A</text></lyric></note>
    </measure>
    <measure number="2">
      <note><rest/><duration>4</duration></note>
    </measure>
    <measure number="3">
      <print new-system="yes"/>
      <note><pitch><step>D</step><octave>4</octave></pitch><duration>4</duration><lyric><text>B</text></lyric></note>
    </measure>
  </part>
  <part id="P2">
    <measure number="1">
      <print new-system="yes"/>
      <note><pitch><step>E</step><octave>4</octave></pitch><duration>4</duration><lyric><text>A</text></lyric></note>
    </measure>
    <measure number="2">
      <print new-system="yes"/>
      <note><pitch><step>F</step><octave>4</octave></pitch><duration>4</duration><lyric><text>B</text></lyric></note>
    </measure>
  </part>
  <part id="P3">
    <measure number="1">
      <print new-system="yes"/>
      <note><pitch><step>G</step><octave>3</octave></pitch><duration>4</duration><lyric><text>A</text></lyric></note>
    </measure>
    <measure number="2">
      <print new-system="yes"/>
      <note><pitch><step>A</step><octave>3</octave></pitch><duration>4</duration><lyric><text>B</text></lyric></note>
    </measure>
  </part>
</score-partwise>
"""
    root = ET.fromstring(xml_data)
    removed = align_system_break_measures(root)
    assert removed == 1

    p1_ms = root.findall(".//part[@id='P1']/measure")
    p2_ms = root.findall(".//part[@id='P2']/measure")
    p3_ms = root.findall(".//part[@id='P3']/measure")
    assert len(p1_ms) == 2
    assert len(p2_ms) == 2
    assert len(p3_ms) == 2

    # Measure 2 in all 3 parts must now have print new-system="yes"
    assert p1_ms[1].find("print[@new-system='yes']") is not None
    assert p2_ms[1].find("print[@new-system='yes']") is not None
    assert p3_ms[1].find("print[@new-system='yes']") is not None



