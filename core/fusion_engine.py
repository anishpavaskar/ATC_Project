"""Fusion engine — merges ATC transcript + ADS-B feeds through per-aircraft FSMs."""

from __future__ import annotations

import json
from pathlib import Path

from core.adsb_reader import load_all as load_adsb
from core.models import AircraftState, ATCEvent, Position
from core.state_machine import AircraftFSM
from core.transcript_parser import parse_transcript

# Gap-fill policy thresholds (seconds)
POSITION_GAP_THRESHOLD = 30.0


class FusionEngine:
    def __init__(self, config_path: str, transcript_path: str, adsb_path: str) -> None:
        self.config_path = config_path
        self.transcript_path = transcript_path
        self.adsb_path = adsb_path

        # Load all data upfront
        self._atc_events: list[ATCEvent] = parse_transcript(transcript_path, config_path)
        self._positions: list[Position] = load_adsb(adsb_path)

        # Build merged timeline: list of (timestamp, atc_event | None, position | None)
        self._timeline: list[tuple[float, ATCEvent | None, Position | None]] = []
        for e in self._atc_events:
            self._timeline.append((e.timestamp, e, None))
        for p in self._positions:
            self._timeline.append((p.timestamp, None, p))
        self._timeline.sort(key=lambda x: x[0])

        # FSM registry
        self._fsms: dict[str, AircraftFSM] = {}
        # Last position timestamp per callsign (for gap-fill policy)
        self._last_pos_time: dict[str, float] = {}

    def _get_fsm(self, callsign: str) -> AircraftFSM:
        if callsign not in self._fsms:
            self._fsms[callsign] = AircraftFSM(callsign)
        return self._fsms[callsign]

    def _apply_gap_policy(self, callsign: str, now: float) -> None:
        """Clear last_position if no ADS-B data for > 30s."""
        last_t = self._last_pos_time.get(callsign)
        if last_t is not None and (now - last_t) > POSITION_GAP_THRESHOLD:
            fsm = self._get_fsm(callsign)
            fsm.last_position = None

    def run_batch(self) -> dict[str, AircraftState]:
        """Process all data and return final state dict."""
        # Reset FSMs for clean run
        self._fsms.clear()
        self._last_pos_time.clear()

        for ts, atc_event, position in self._timeline:
            callsign = None
            if atc_event and atc_event.callsign:
                callsign = atc_event.callsign
            if position:
                callsign = position.callsign

            if callsign is None:
                continue

            # Apply gap-fill policy before processing
            self._apply_gap_policy(callsign, ts)

            fsm = self._get_fsm(callsign)

            # Route event to correct FSM
            evt = atc_event if (atc_event and atc_event.callsign == callsign) else None
            pos = position if (position and position.callsign == callsign) else None

            fsm.process(evt, pos)

            # Track last position time
            if pos:
                self._last_pos_time[callsign] = ts

        # Build final snapshot
        result: dict[str, AircraftState] = {}
        for callsign, fsm in self._fsms.items():
            state = fsm._snapshot()
            # Final gap-fill check
            last_t = self._last_pos_time.get(callsign)
            if last_t is not None and state.updated_at - last_t > POSITION_GAP_THRESHOLD:
                state = AircraftState(
                    callsign=state.callsign,
                    phase=state.phase,
                    runway=state.runway,
                    sequence_num=state.sequence_num,
                    last_position=None,
                    last_atc_event=state.last_atc_event,
                    phase_confidence=state.phase_confidence,
                    runway_confidence=state.runway_confidence,
                    sequence_confidence=state.sequence_confidence,
                    updated_at=state.updated_at,
                )
            result[callsign] = state
        return result

    def step(self, sim_time: float) -> dict[str, AircraftState]:
        """Process events up to sim_time, return current snapshot."""
        # Reset FSMs for clean run up to sim_time
        self._fsms.clear()
        self._last_pos_time.clear()

        for ts, atc_event, position in self._timeline:
            if ts > sim_time:
                break

            callsign = None
            if atc_event and atc_event.callsign:
                callsign = atc_event.callsign
            if position:
                callsign = position.callsign

            if callsign is None:
                continue

            self._apply_gap_policy(callsign, ts)

            fsm = self._get_fsm(callsign)
            evt = atc_event if (atc_event and atc_event.callsign == callsign) else None
            pos = position if (position and position.callsign == callsign) else None
            fsm.process(evt, pos)

            if pos:
                self._last_pos_time[callsign] = ts

        # Build snapshot at sim_time
        result: dict[str, AircraftState] = {}
        for callsign, fsm in self._fsms.items():
            state = fsm._snapshot()
            last_t = self._last_pos_time.get(callsign)
            if last_t is not None and sim_time - last_t > POSITION_GAP_THRESHOLD:
                state = AircraftState(
                    callsign=state.callsign,
                    phase=state.phase,
                    runway=state.runway,
                    sequence_num=state.sequence_num,
                    last_position=None,
                    last_atc_event=state.last_atc_event,
                    phase_confidence=state.phase_confidence,
                    runway_confidence=state.runway_confidence,
                    sequence_confidence=state.sequence_confidence,
                    updated_at=state.updated_at,
                )
            result[callsign] = state
        return result


# ── CLI ──────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    data_dir = Path(__file__).resolve().parent.parent / "data"
    fe = FusionEngine(
        config_path=str(data_dir / "ksfo_config.json"),
        transcript_path=str(data_dir / "transcript_ksfo_sample.txt"),
        adsb_path=str(data_dir / "adsb_ksfo_sample.json"),
    )

    states = fe.run_batch()

    print(f"{'CALLSIGN':10s} {'PHASE':15s} {'RUNWAY':8s} {'PHASE_CONF':10s}")
    print("-" * 47)
    for cs in sorted(states):
        s = states[cs]
        rwy = s.runway or "-"
        print(f"{cs:10s} {s.phase.value:15s} {rwy:8s} {s.phase_confidence:.2f}")
