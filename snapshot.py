"""Snapshot CLI — runs fusion engine batch and prints JSON snapshot."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from core.fusion_engine import FusionEngine
from core.models import AircraftState, Phase


def _state_to_dict(state: AircraftState) -> dict:
    """Convert AircraftState to JSON-serialisable dict."""
    pos = None
    if state.last_position:
        p = state.last_position
        pos = {
            "lat": p.lat,
            "lon": p.lon,
            "alt_ft": p.alt_ft,
            "ground_speed_kt": p.ground_speed_kt,
            "on_ground": p.on_ground,
        }

    entry: dict = {
        "phase": state.phase.value,
        "runway": state.runway,
        "sequence_num": state.sequence_num,
        "position": pos,
        "confidence": {
            "phase": round(state.phase_confidence, 4),
            "runway": round(state.runway_confidence, 4),
            "sequence": round(state.sequence_confidence, 4) if state.sequence_confidence else None,
        },
        "last_updated": state.updated_at,
    }

    if state.phase == Phase.UNKNOWN:
        entry["unknown"] = True

    return entry


def build_snapshot() -> dict:
    data_dir = Path(__file__).resolve().parent / "data"
    fe = FusionEngine(
        config_path=str(data_dir / "ksfo_config.json"),
        transcript_path=str(data_dir / "transcript_ksfo_sample.txt"),
        adsb_path=str(data_dir / "adsb_ksfo_sample.json"),
    )
    states = fe.run_batch()

    return {
        "airport": "KSFO",
        "snapshot_time": max(s.updated_at for s in states.values()) if states else 0.0,
        "aircraft": {cs: _state_to_dict(s) for cs, s in sorted(states.items())},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="ATC Radar snapshot")
    parser.add_argument("--pretty", action="store_true", help="Indented JSON output")
    parser.add_argument("--out", type=str, default=None, help="Write JSON to file")
    args = parser.parse_args()

    snapshot = build_snapshot()
    indent = 2 if args.pretty else None
    output = json.dumps(snapshot, indent=indent)

    if args.out:
        Path(args.out).write_text(output + "\n")
        print(f"Written to {args.out}")
    else:
        print(output)


if __name__ == "__main__":
    main()
