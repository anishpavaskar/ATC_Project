"""Unit tests for transcript_parser — one per EventType + edge cases."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from core.models import ATCEvent, EventType
from core.transcript_parser import parse_transcript

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
CONFIG_PATH = str(DATA_DIR / "ksfo_config.json")


@pytest.fixture
def parse_line():
    """Parse a single ATC line and return the first ATCEvent or None."""

    def _parse(line: str) -> ATCEvent | None:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write(line + "\n")
            f.flush()
            events = parse_transcript(f.name, CONFIG_PATH)
        return events[0] if events else None

    return _parse


# ── One test per EventType ───────────────────────────────────────────────


class TestEventTypes:
    def test_taxi_to_runway(self, parse_line):
        e = parse_line("[09:00:10] GND: UAL456, taxi to runway 28R via Charlie.")
        assert e is not None, "Should parse TAXI_TO_RUNWAY"
        assert e.event_type == EventType.TAXI_TO_RUNWAY, f"Expected TAXI_TO_RUNWAY, got {e.event_type}"
        assert e.callsign == "UAL456", f"Expected UAL456, got {e.callsign}"
        assert e.runway == "28R", f"Expected 28R, got {e.runway}"
        assert e.confidence >= 0.80, f"Confidence {e.confidence} should be >= 0.80"

    def test_hold_short(self, parse_line):
        e = parse_line("[09:01:00] TWR: DAL77, hold short of runway 28L.")
        assert e is not None, "Should parse HOLD_SHORT"
        assert e.event_type == EventType.HOLD_SHORT, f"Expected HOLD_SHORT, got {e.event_type}"
        assert e.callsign == "DAL77", f"Expected DAL77, got {e.callsign}"
        assert e.runway == "28L", f"Expected 28L, got {e.runway}"
        assert e.confidence >= 0.80, f"Confidence {e.confidence} should be >= 0.80"

    def test_line_up_wait(self, parse_line):
        e = parse_line("[09:02:00] TWR: SWA1234, runway 28L, line up and wait.")
        assert e is not None, "Should parse LINE_UP_WAIT"
        assert e.event_type == EventType.LINE_UP_WAIT, f"Expected LINE_UP_WAIT, got {e.event_type}"
        assert e.callsign == "SWA1234", f"Expected SWA1234, got {e.callsign}"
        assert e.runway == "28L", f"Expected 28L, got {e.runway}"
        assert e.confidence >= 0.80, f"Confidence {e.confidence} should be >= 0.80"

    def test_cleared_takeoff(self, parse_line):
        e = parse_line("[09:03:00] TWR: AAL402, runway 01R, cleared for takeoff.")
        assert e is not None, "Should parse CLEARED_TAKEOFF"
        assert e.event_type == EventType.CLEARED_TAKEOFF, f"Expected CLEARED_TAKEOFF, got {e.event_type}"
        assert e.callsign == "AAL402", f"Expected AAL402, got {e.callsign}"
        assert e.runway == "01R", f"Expected 01R, got {e.runway}"
        assert e.confidence >= 0.80, f"Confidence {e.confidence} should be >= 0.80"

    def test_contact_departure(self, parse_line):
        e = parse_line("[09:04:00] TWR: SWA1234, contact departure on 120.9.")
        assert e is not None, "Should parse CONTACT_DEPARTURE"
        assert e.event_type == EventType.CONTACT_DEPARTURE, f"Expected CONTACT_DEPARTURE, got {e.event_type}"
        assert e.callsign == "SWA1234", f"Expected SWA1234, got {e.callsign}"
        assert e.confidence >= 0.80, f"Confidence {e.confidence} should be >= 0.80"

    def test_cleared_land(self, parse_line):
        e = parse_line("[09:03:30] TWR: DAL217, runway 28R, cleared to land.")
        assert e is not None, "Should parse CLEARED_LAND"
        assert e.event_type == EventType.CLEARED_LAND, f"Expected CLEARED_LAND, got {e.event_type}"
        assert e.callsign == "DAL217", f"Expected DAL217, got {e.callsign}"
        assert e.runway == "28R", f"Expected 28R, got {e.runway}"
        assert e.confidence >= 0.80, f"Confidence {e.confidence} should be >= 0.80"

    def test_go_around(self, parse_line):
        e = parse_line("[09:04:20] TWR: DAL217, go around, traffic on runway.")
        assert e is not None, "Should parse GO_AROUND"
        assert e.event_type == EventType.GO_AROUND, f"Expected GO_AROUND, got {e.event_type}"
        assert e.callsign == "DAL217", f"Expected DAL217, got {e.callsign}"
        assert e.confidence >= 0.80, f"Confidence {e.confidence} should be >= 0.80"

    def test_sequence_call(self, parse_line):
        e = parse_line("[09:02:50] APP: UAL890, number 1 traffic is a 737.")
        assert e is not None, "Should parse SEQUENCE_CALL"
        assert e.event_type == EventType.SEQUENCE_CALL, f"Expected SEQUENCE_CALL, got {e.event_type}"
        assert e.callsign == "UAL890", f"Expected UAL890, got {e.callsign}"
        assert e.sequence_num == 1, f"Expected sequence 1, got {e.sequence_num}"
        assert e.confidence >= 0.80, f"Confidence {e.confidence} should be >= 0.80"


# ── Edge cases ───────────────────────────────────────────────────────────


class TestEdgeCases:
    def test_no_callsign(self, parse_line):
        """Line with event keyword but no identifiable callsign."""
        e = parse_line("[09:01:30] TWR: hold short of runway 28L.")
        assert e is not None, "Should still parse the event"
        assert e.callsign is None, f"Expected None callsign, got {e.callsign}"
        assert e.confidence <= 0.60, f"No-callsign confidence should be <= 0.60, got {e.confidence}"

    def test_ambiguous_runway(self, parse_line):
        """Runway number not in KSFO config → reduced confidence."""
        e = parse_line("[09:02:00] TWR: SWA1234, hold short of runway 15.")
        assert e is not None, "Should parse HOLD_SHORT"
        assert e.runway is None, "Runway 15 not in KSFO config, should be None"
        assert e.confidence < 0.80, f"Ambiguous runway should reduce confidence, got {e.confidence}"

    def test_chatter_returns_none(self, parse_line):
        """Irrelevant chatter should not produce an event."""
        e = parse_line("[09:02:15] TWR: Standby, checking the ATIS for you.")
        assert e is None, "Chatter line should return None"
