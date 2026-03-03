"""Confidence scoring helpers for ATC Semantic Radar."""

from __future__ import annotations

HARD_TRANSITION = 0.85


def blend(atc_conf: float, adsb_conf: float, atc_weight: float = 0.7) -> float:
    """Weighted blend of ATC and ADS-B confidence scores."""
    return atc_weight * atc_conf + (1.0 - atc_weight) * adsb_conf


def decay(current_conf: float, seconds_elapsed: float, rate: float = 0.1) -> float:
    """Decay confidence over time. Rate is per-tick (call). Floor at 0.0."""
    return max(current_conf - rate * (seconds_elapsed / 120.0), 0.0)
