"""ATC Semantic Radar — Streamlit UI with Folium map and replay."""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import folium
import streamlit as st
from streamlit_folium import st_folium

# Ensure project root is on path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.fusion_engine import FusionEngine
from core.models import AircraftState, Phase

# ── Constants ────────────────────────────────────────────────────────────

KSFO_CENTER = (37.6213, -122.3790)
ZOOM = 14
TICK_INTERVAL = 10.0  # seconds per simulation step

PHASE_COLORS: dict[Phase, str] = {
    Phase.UNKNOWN: "gray",
    Phase.TAXIING: "#DAA520",       # goldenrod/yellow
    Phase.HOLDING_SHORT: "#DAA520",
    Phase.LINED_UP: "orange",
    Phase.TAKEOFF_ROLL: "orange",
    Phase.AIRBORNE: "red",
    Phase.INBOUND: "blue",
}

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# ── Page config ──────────────────────────────────────────────────────────

st.set_page_config(page_title="ATC Semantic Radar — KSFO", layout="wide")


# ── Load engine (cached) ────────────────────────────────────────────────

@st.cache_resource
def load_engine() -> FusionEngine:
    return FusionEngine(
        config_path=str(DATA_DIR / "ksfo_config.json"),
        transcript_path=str(DATA_DIR / "transcript_ksfo_sample.txt"),
        adsb_path=str(DATA_DIR / "adsb_ksfo_sample.json"),
    )


@st.cache_resource
def get_time_bounds() -> tuple[float, float]:
    fe = load_engine()
    timestamps = [t for t, _, _ in fe._timeline]
    return min(timestamps), max(timestamps)


# ── Session state init ───────────────────────────────────────────────────

t_min, t_max = get_time_bounds()

if "sim_time" not in st.session_state:
    st.session_state.sim_time = t_min
if "playing" not in st.session_state:
    st.session_state.playing = False


# ── Header ───────────────────────────────────────────────────────────────

header_cols = st.columns([6, 1])
header_cols[0].title("ATC Semantic Radar — KSFO")

if header_cols[1].button("Pause" if st.session_state.playing else "Play"):
    st.session_state.playing = not st.session_state.playing


# ── Sidebar ──────────────────────────────────────────────────────────────

with st.sidebar:
    speed_label = st.selectbox("Replay Speed", ["0.5x", "1x", "2x", "5x"], index=1)
    speed = float(speed_label.replace("x", ""))

    # Display sim time as HH:MM:SS
    config = json.loads((DATA_DIR / "ksfo_config.json").read_text())
    base_epoch = config["base_epoch"]
    start_parts = config["transcript_start_time"].split(":")
    start_secs = int(start_parts[0]) * 3600 + int(start_parts[1]) * 60 + int(start_parts[2])
    elapsed = st.session_state.sim_time - base_epoch
    sim_secs = start_secs + elapsed
    h, rem = divmod(int(sim_secs), 3600)
    m, s = divmod(rem, 60)
    st.metric("Sim Time", f"{h:02d}:{m:02d}:{s:02d}")

    st.divider()

    # Sim time slider
    st.session_state.sim_time = st.slider(
        "Timeline",
        min_value=t_min,
        max_value=t_max,
        value=st.session_state.sim_time,
        step=TICK_INTERVAL,
        format="%.0f",
    )


# ── Get current state ───────────────────────────────────────────────────

fe = load_engine()
states = fe.step(st.session_state.sim_time)


# ── Sidebar aircraft table ──────────────────────────────────────────────

with st.sidebar:
    st.subheader("Aircraft")
    table_data = []
    for cs in sorted(states):
        s = states[cs]
        table_data.append({
            "Callsign": cs,
            "Phase": s.phase.value,
            "Runway": s.runway or "-",
            "Conf": f"{s.phase_confidence:.2f}",
        })
    st.dataframe(table_data, use_container_width=True, hide_index=True)

    # Export snapshot
    snapshot_dict = {
        "airport": "KSFO",
        "snapshot_time": st.session_state.sim_time,
        "aircraft": {},
    }
    for cs, s in sorted(states.items()):
        pos = None
        if s.last_position:
            p = s.last_position
            pos = {"lat": p.lat, "lon": p.lon, "alt_ft": p.alt_ft,
                   "ground_speed_kt": p.ground_speed_kt, "on_ground": p.on_ground}
        entry = {
            "phase": s.phase.value, "runway": s.runway,
            "sequence_num": s.sequence_num, "position": pos,
            "confidence": {"phase": round(s.phase_confidence, 4),
                           "runway": round(s.runway_confidence, 4),
                           "sequence": round(s.sequence_confidence, 4) if s.sequence_confidence else None},
            "last_updated": s.updated_at,
        }
        if s.phase == Phase.UNKNOWN:
            entry["unknown"] = True
        snapshot_dict["aircraft"][cs] = entry

    st.download_button(
        "Export JSON Snapshot",
        data=json.dumps(snapshot_dict, indent=2),
        file_name="atc_snapshot.json",
        mime="application/json",
    )


# ── Map ──────────────────────────────────────────────────────────────────

m = folium.Map(location=KSFO_CENTER, zoom_start=ZOOM, tiles="OpenStreetMap")

for cs, s in states.items():
    if s.last_position is None:
        continue
    p = s.last_position
    color = PHASE_COLORS.get(s.phase, "gray")
    popup_html = (
        f"<b>{cs}</b><br>"
        f"Phase: {s.phase.value}<br>"
        f"Runway: {s.runway or '-'}<br>"
        f"Phase conf: {s.phase_confidence:.2f}<br>"
        f"Runway conf: {s.runway_confidence:.2f}<br>"
        f"Seq conf: {s.sequence_confidence:.2f}<br>"
        f"Updated: {s.updated_at:.0f}"
    )
    folium.CircleMarker(
        location=(p.lat, p.lon),
        radius=8,
        color=color,
        fill=True,
        fill_color=color,
        fill_opacity=0.8,
        popup=folium.Popup(popup_html, max_width=250),
        tooltip=f"{cs} — {s.phase.value}",
    ).add_to(m)

st_folium(m, width=900, height=550, returned_objects=[])


# ── Auto-advance ─────────────────────────────────────────────────────────

if st.session_state.playing and st.session_state.sim_time < t_max:
    time.sleep(TICK_INTERVAL / speed)
    st.session_state.sim_time = min(st.session_state.sim_time + TICK_INTERVAL, t_max)
    st.rerun()
