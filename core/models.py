"""ATC Semantic Radar — data models and enums."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


# ── Enums ────────────────────────────────────────────────────────────────

class Phase(Enum):
    UNKNOWN = "UNKNOWN"
    TAXIING = "TAXIING"
    HOLDING_SHORT = "HOLDING_SHORT"
    LINED_UP = "LINED_UP"
    TAKEOFF_ROLL = "TAKEOFF_ROLL"
    AIRBORNE = "AIRBORNE"
    INBOUND = "INBOUND"


class EventType(Enum):
    TAXI_TO_RUNWAY = "TAXI_TO_RUNWAY"
    HOLD_SHORT = "HOLD_SHORT"
    LINE_UP_WAIT = "LINE_UP_WAIT"
    CLEARED_TAKEOFF = "CLEARED_TAKEOFF"
    CONTACT_DEPARTURE = "CONTACT_DEPARTURE"
    CLEARED_LAND = "CLEARED_LAND"
    GO_AROUND = "GO_AROUND"
    SEQUENCE_CALL = "SEQUENCE_CALL"


# ── Dataclasses ──────────────────────────────────────────────────────────

@dataclass
class ATCEvent:
    timestamp: float            # unix epoch (converted from HH:MM:SS via base_epoch)
    raw_text: str               # original transcript line
    callsign: str | None
    event_type: EventType
    runway: str | None          # "28L", "01R", etc. — must match config runway IDs
    sequence_num: int | None    # 1, 2, 3 or None
    confidence: float           # 0.0–1.0


@dataclass
class Position:
    timestamp: float
    callsign: str
    lat: float
    lon: float
    alt_ft: int
    ground_speed_kt: int
    on_ground: bool


@dataclass
class AircraftState:
    callsign: str
    phase: Phase
    runway: str | None
    sequence_num: int | None
    last_position: Position | None
    last_atc_event: ATCEvent | None
    phase_confidence: float
    runway_confidence: float
    sequence_confidence: float
    updated_at: float


@dataclass
class Snapshot:
    airport_icao: str
    snapshot_time: float
    aircraft: dict[str, AircraftState]
