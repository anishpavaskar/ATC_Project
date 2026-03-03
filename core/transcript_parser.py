"""ATC transcript parser — pure regex, no NLP."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from core.models import ATCEvent, EventType

# ── Regex patterns ───────────────────────────────────────────────────────

TIMESTAMP_RE = re.compile(r"\[(\d{2}):(\d{2}):(\d{2})\]")
CALLSIGN_RE = re.compile(r"\b([A-Z]{2,3}\d{2,4}[A-Z]?)\b|\b(N\d{3,5}[A-Z]{0,2})\b")
RUNWAY_RE = re.compile(r"\b(0?[1-9]|[12]\d|3[0-6])[LRC]?\b")
SEQUENCE_RE = re.compile(r"#(\d)|number\s+(one|two|three|four|five|six|seven|eight|nine|\d)", re.IGNORECASE)

WORD_TO_INT = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9,
}


# ── Helpers ──────────────────────────────────────────────────────────────

def _hms_to_seconds(h: int, m: int, s: int) -> int:
    return h * 3600 + m * 60 + s


def _extract_callsign(text: str) -> str | None:
    m = CALLSIGN_RE.search(text)
    if m:
        return m.group(1) or m.group(2)
    return None


def _extract_runway(text: str, valid_runways: set[str]) -> tuple[str | None, float]:
    """Return (runway, confidence_penalty).

    If runway found but not in config, return (None, -0.15).
    """
    for m in RUNWAY_RE.finditer(text):
        rwy = m.group(0)
        if rwy in valid_runways:
            return rwy, 0.0
        # Try with leading zero stripped / added
        if rwy.lstrip("0") in valid_runways:
            return rwy.lstrip("0"), 0.0
    # Check if a runway-like token exists but didn't match config
    if RUNWAY_RE.search(text):
        return None, -0.15
    return None, 0.0


def _extract_sequence(text: str) -> int | None:
    m = SEQUENCE_RE.search(text)
    if not m:
        return None
    if m.group(1):
        return int(m.group(1))
    word = m.group(2).lower()
    return WORD_TO_INT.get(word, int(word) if word.isdigit() else None)


# ── Per-EventType matchers ───────────────────────────────────────────────

def _match_taxi_to_runway(text: str, ts: float, valid_runways: set[str]) -> ATCEvent | None:
    if not re.search(r"taxi\s+(to\s+runway|to\s+\d|via)", text, re.IGNORECASE):
        return None
    callsign = _extract_callsign(text)
    runway, penalty = _extract_runway(text, valid_runways)
    conf = 0.95 if re.search(r"taxi\s+to\s+runway", text, re.IGNORECASE) else 0.70
    if callsign is None:
        conf = min(conf, 0.50)
    conf = max(conf + penalty, 0.0)
    return ATCEvent(ts, text, callsign, EventType.TAXI_TO_RUNWAY, runway, None, conf)


def _match_hold_short(text: str, ts: float, valid_runways: set[str]) -> ATCEvent | None:
    if not re.search(r"hold\s+short", text, re.IGNORECASE):
        return None
    callsign = _extract_callsign(text)
    runway, penalty = _extract_runway(text, valid_runways)
    conf = 0.95 if re.search(r"hold\s+short\s+of\s+runway", text, re.IGNORECASE) else 0.70
    if callsign is None:
        conf = min(conf, 0.50)
    conf = max(conf + penalty, 0.0)
    return ATCEvent(ts, text, callsign, EventType.HOLD_SHORT, runway, None, conf)


def _match_line_up_wait(text: str, ts: float, valid_runways: set[str]) -> ATCEvent | None:
    if not re.search(r"line\s+up\s+and\s+wait|position\s+and\s+hold", text, re.IGNORECASE):
        return None
    callsign = _extract_callsign(text)
    runway, penalty = _extract_runway(text, valid_runways)
    conf = 0.95
    if callsign is None:
        conf = min(conf, 0.50)
    conf = max(conf + penalty, 0.0)
    return ATCEvent(ts, text, callsign, EventType.LINE_UP_WAIT, runway, None, conf)


def _match_cleared_takeoff(text: str, ts: float, valid_runways: set[str]) -> ATCEvent | None:
    if not re.search(r"cleared\s+(for\s+)?takeoff", text, re.IGNORECASE):
        return None
    callsign = _extract_callsign(text)
    runway, penalty = _extract_runway(text, valid_runways)
    conf = 0.95 if re.search(r"cleared\s+for\s+takeoff", text, re.IGNORECASE) else 0.70
    if callsign is None:
        conf = min(conf, 0.50)
    conf = max(conf + penalty, 0.0)
    return ATCEvent(ts, text, callsign, EventType.CLEARED_TAKEOFF, runway, None, conf)


def _match_contact_departure(text: str, ts: float, valid_runways: set[str]) -> ATCEvent | None:
    if not re.search(r"contact\s+departure|frequency\s+change", text, re.IGNORECASE):
        return None
    callsign = _extract_callsign(text)
    conf = 0.95 if re.search(r"contact\s+departure", text, re.IGNORECASE) else 0.70
    if callsign is None:
        conf = min(conf, 0.50)
    return ATCEvent(ts, text, callsign, EventType.CONTACT_DEPARTURE, None, None, conf)


def _match_cleared_land(text: str, ts: float, valid_runways: set[str]) -> ATCEvent | None:
    if not re.search(r"cleared\s+to\s+land|cleared\s+landing", text, re.IGNORECASE):
        return None
    callsign = _extract_callsign(text)
    runway, penalty = _extract_runway(text, valid_runways)
    conf = 0.95 if re.search(r"cleared\s+to\s+land", text, re.IGNORECASE) else 0.70
    if callsign is None:
        conf = min(conf, 0.50)
    conf = max(conf + penalty, 0.0)
    return ATCEvent(ts, text, callsign, EventType.CLEARED_LAND, runway, None, conf)


def _match_go_around(text: str, ts: float, valid_runways: set[str]) -> ATCEvent | None:
    if not re.search(r"go(ing)?\s+around|missed\s+approach", text, re.IGNORECASE):
        return None
    callsign = _extract_callsign(text)
    conf = 0.95 if re.search(r"go\s+around", text, re.IGNORECASE) else 0.70
    if re.search(r"going\s+around", text, re.IGNORECASE) and not re.search(r"go\s+around", text, re.IGNORECASE):
        conf = 0.70  # pilot readback is partial match
    if callsign is None:
        conf = min(conf, 0.50)
    return ATCEvent(ts, text, callsign, EventType.GO_AROUND, None, None, conf)


def _match_sequence_call(text: str, ts: float, valid_runways: set[str]) -> ATCEvent | None:
    seq = _extract_sequence(text)
    if seq is None:
        return None
    callsign = _extract_callsign(text)
    conf = 0.95
    if callsign is None:
        conf = min(conf, 0.50)
    return ATCEvent(ts, text, callsign, EventType.SEQUENCE_CALL, None, seq, conf)


# Ordered by specificity — more specific patterns first to avoid false matches
MATCHERS = [
    _match_cleared_takeoff,
    _match_cleared_land,
    _match_contact_departure,
    _match_go_around,
    _match_line_up_wait,
    _match_hold_short,
    _match_taxi_to_runway,
    _match_sequence_call,
]


# ── Main parser ──────────────────────────────────────────────────────────

def load_config(config_path: str) -> dict:
    with open(config_path) as f:
        return json.load(f)


def parse_transcript(transcript_path: str, config_path: str) -> list[ATCEvent]:
    """Parse a timestamped ATC transcript into a sorted list of ATCEvents."""
    config = load_config(config_path)
    base_epoch: float = config["base_epoch"]
    start_time: str = config["transcript_start_time"]
    sh, sm, ss = (int(x) for x in start_time.split(":"))
    start_seconds = _hms_to_seconds(sh, sm, ss)

    valid_runways: set[str] = {r["id"] for r in config["runways"]}

    events: list[ATCEvent] = []

    with open(transcript_path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue

            # Extract timestamp
            ts_match = TIMESTAMP_RE.search(line)
            if not ts_match:
                continue
            h, m, s = int(ts_match.group(1)), int(ts_match.group(2)), int(ts_match.group(3))
            line_seconds = _hms_to_seconds(h, m, s)
            epoch = base_epoch + (line_seconds - start_seconds)

            # Try each matcher in priority order — first match wins
            for matcher in MATCHERS:
                event = matcher(line, epoch, valid_runways)
                if event is not None:
                    events.append(event)
                    break

    events.sort(key=lambda e: e.timestamp)
    return events


# ── CLI ──────────────────────────────────────────────────────────────────

def _event_to_dict(e: ATCEvent) -> dict:
    return {
        "timestamp": e.timestamp,
        "raw_text": e.raw_text,
        "callsign": e.callsign,
        "event_type": e.event_type.value,
        "runway": e.runway,
        "sequence_num": e.sequence_num,
        "confidence": e.confidence,
    }


if __name__ == "__main__":
    data_dir = Path(__file__).resolve().parent.parent / "data"
    transcript = str(data_dir / "transcript_ksfo_sample.txt")
    config = str(data_dir / "ksfo_config.json")

    events = parse_transcript(transcript, config)
    print(json.dumps([_event_to_dict(e) for e in events], indent=2))
