"""Per-aircraft finite state machine with ADS-B physics overrides."""

from __future__ import annotations

import time

from core.confidence import HARD_TRANSITION, blend, decay
from core.models import ATCEvent, AircraftState, EventType, Phase, Position

# Map EventType → target Phase
EVENT_TO_PHASE: dict[EventType, Phase] = {
    EventType.TAXI_TO_RUNWAY: Phase.TAXIING,
    EventType.HOLD_SHORT: Phase.HOLDING_SHORT,
    EventType.LINE_UP_WAIT: Phase.LINED_UP,
    EventType.CLEARED_TAKEOFF: Phase.TAKEOFF_ROLL,
    EventType.CONTACT_DEPARTURE: Phase.AIRBORNE,
    EventType.CLEARED_LAND: Phase.INBOUND,
    EventType.GO_AROUND: Phase.AIRBORNE,
}


class AircraftFSM:
    """7-state FSM for a single aircraft."""

    def __init__(self, callsign: str) -> None:
        self.callsign = callsign
        self.phase = Phase.UNKNOWN
        self.runway: str | None = None
        self.sequence_num: int | None = None
        self.last_position: Position | None = None
        self.last_atc_event: ATCEvent | None = None
        self.phase_confidence = 0.0
        self.runway_confidence = 0.0
        self.sequence_confidence = 0.0
        self.updated_at = 0.0

    def process(
        self, atc_event: ATCEvent | None, position: Position | None
    ) -> AircraftState:
        now = 0.0
        if position:
            now = position.timestamp
        elif atc_event:
            now = atc_event.timestamp
        else:
            now = self.updated_at

        # ── 1. ADS-B physics overrides (highest priority) ────────────
        if position:
            self.last_position = position

            if position.on_ground and position.ground_speed_kt > 80:
                self.phase = Phase.TAKEOFF_ROLL
                self.phase_confidence = 0.95
                self.updated_at = now
                return self._snapshot()

            if not position.on_ground and (
                position.alt_ft > 300 or position.ground_speed_kt > 120
            ):
                self.phase = Phase.AIRBORNE
                self.phase_confidence = 0.95
                self.updated_at = now
                return self._snapshot()

        # ── 2. ATC event transitions ─────────────────────────────────
        if atc_event:
            self.last_atc_event = atc_event
            target_phase = EVENT_TO_PHASE.get(atc_event.event_type)

            if target_phase:
                # Compute blended confidence
                adsb_conf = self._adsb_phase_conf(position, target_phase)
                if position:
                    new_conf = blend(atc_event.confidence, adsb_conf)
                else:
                    new_conf = atc_event.confidence

                # Only transition if blended confidence >= 0.5
                if new_conf >= 0.5:
                    self.phase = target_phase
                    self.phase_confidence = new_conf

            # Update runway if provided
            if atc_event.runway is not None:
                self.runway = atc_event.runway
                self.runway_confidence = atc_event.confidence

            # Update sequence if provided
            if atc_event.sequence_num is not None:
                self.sequence_num = atc_event.sequence_num
                self.sequence_confidence = atc_event.confidence

            self.updated_at = now
            return self._snapshot()

        # ── 3. Position-only update (soft signal) ────────────────────
        if position:
            adsb_conf = self._adsb_phase_conf(position, self.phase)
            if self.phase != Phase.UNKNOWN:
                self.phase_confidence = blend(self.phase_confidence, adsb_conf)
            self.updated_at = now
            return self._snapshot()

        # ── 4. No input — decay confidence ───────────────────────────
        elapsed = now - self.updated_at if now > self.updated_at else 0.0
        if elapsed > 0:
            self.phase_confidence = decay(self.phase_confidence, elapsed)
        self.updated_at = now
        return self._snapshot()

    def _adsb_phase_conf(self, position: Position | None, phase: Phase) -> float:
        """Estimate ADS-B confidence for a given phase based on position data."""
        if position is None:
            return 0.0
        if phase == Phase.TAXIING:
            if position.on_ground and position.ground_speed_kt < 50:
                return 0.8
        elif phase == Phase.TAKEOFF_ROLL:
            if position.on_ground and position.ground_speed_kt > 80:
                return 0.95
        elif phase == Phase.AIRBORNE:
            if not position.on_ground and position.alt_ft > 300:
                return 0.95
        elif phase == Phase.HOLDING_SHORT:
            if position.on_ground and position.ground_speed_kt < 5:
                return 0.7
        elif phase == Phase.LINED_UP:
            if position.on_ground and position.ground_speed_kt < 10:
                return 0.6
        elif phase == Phase.INBOUND:
            if not position.on_ground:
                return 0.7
        return 0.3

    def _snapshot(self) -> AircraftState:
        return AircraftState(
            callsign=self.callsign,
            phase=self.phase,
            runway=self.runway,
            sequence_num=self.sequence_num,
            last_position=self.last_position,
            last_atc_event=self.last_atc_event,
            phase_confidence=round(self.phase_confidence, 4),
            runway_confidence=round(self.runway_confidence, 4),
            sequence_confidence=round(self.sequence_confidence, 4),
            updated_at=self.updated_at,
        )


# ── CLI demo ─────────────────────────────────────────────────────────────

if __name__ == "__main__":
    fsm = AircraftFSM("SWA1234")

    # Event 1: taxi clearance
    e1 = ATCEvent(
        timestamp=1700000005.0,
        raw_text="[09:00:05] GND: SWA1234, taxi to runway 28L",
        callsign="SWA1234",
        event_type=EventType.TAXI_TO_RUNWAY,
        runway="28L",
        sequence_num=None,
        confidence=0.95,
    )
    state = fsm.process(e1, None)
    print(f"1) {state.phase.value:15s}  rwy={state.runway}  conf={state.phase_confidence:.2f}")

    # Event 2: hold short
    e2 = ATCEvent(
        timestamp=1700000088.0,
        raw_text="[09:01:28] TWR: SWA1234, hold short of runway 28L",
        callsign="SWA1234",
        event_type=EventType.HOLD_SHORT,
        runway="28L",
        sequence_num=None,
        confidence=0.95,
    )
    state = fsm.process(e2, None)
    print(f"2) {state.phase.value:15s}  rwy={state.runway}  conf={state.phase_confidence:.2f}")

    # Event 3: ADS-B physics override — airborne
    p3 = Position(
        timestamp=1700000152.0,
        callsign="SWA1234",
        lat=37.6152,
        lon=-122.3580,
        alt_ft=400,
        ground_speed_kt=160,
        on_ground=False,
    )
    state = fsm.process(None, p3)
    print(f"3) {state.phase.value:15s}  rwy={state.runway}  conf={state.phase_confidence:.2f}")
