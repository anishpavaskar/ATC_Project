"""ADS-B JSON reader — loads position ticks into Position objects."""

from __future__ import annotations

import json
import time
from pathlib import Path

from core.models import Position


def _infer_on_ground(tick: dict) -> bool:
    """Use JSON flag if present, else alt < 100ft AND speed < 50kt."""
    if "on_ground" in tick:
        return bool(tick["on_ground"])
    return tick.get("alt_ft", 0) < 100 and tick.get("ground_speed_kt", 0) < 50


def load_all(path: str) -> list[Position]:
    """Load all position ticks from a JSON file, sorted by timestamp."""
    with open(path) as f:
        data = json.load(f)

    positions = [
        Position(
            timestamp=tick["timestamp"],
            callsign=tick["callsign"],
            lat=tick["lat"],
            lon=tick["lon"],
            alt_ft=tick["alt_ft"],
            ground_speed_kt=tick["ground_speed_kt"],
            on_ground=_infer_on_ground(tick),
        )
        for tick in data
    ]
    positions.sort(key=lambda p: p.timestamp)
    return positions


def stream_positions(
    path: str, start_time: float, speed_multiplier: float = 1.0
) -> "Generator[Position, None, None]":
    """Yield Position objects with wall-clock timing for replay."""
    positions = load_all(path)
    if not positions:
        return

    # Filter to positions at or after start_time
    positions = [p for p in positions if p.timestamp >= start_time]
    if not positions:
        return

    wall_start = time.monotonic()
    sim_start = positions[0].timestamp

    for pos in positions:
        sim_elapsed = pos.timestamp - sim_start
        wall_target = wall_start + (sim_elapsed / speed_multiplier)
        wait = wall_target - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        yield pos


# ── CLI ──────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    data_dir = Path(__file__).resolve().parent.parent / "data"
    sample = str(data_dir / "adsb_ksfo_sample.json")

    positions = load_all(sample)
    for p in positions[:10]:
        print(
            f"t={p.timestamp:.0f}  {p.callsign:8s}  "
            f"({p.lat:.4f}, {p.lon:.4f})  "
            f"alt={p.alt_ft:5d}ft  spd={p.ground_speed_kt:3d}kt  "
            f"on_ground={p.on_ground}"
        )
