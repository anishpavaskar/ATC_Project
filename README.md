# ATC Semantic Radar — KSFO

A real-time airport situational awareness tool that fuses ATC radio transcripts with ADS-B position data to produce a per-aircraft state map — displayed on an interactive Streamlit + Folium map with replay capability.

## Goal

Build a system that can ingest raw ATC communications and aircraft position feeds for any airport, determine what phase each aircraft is in (taxiing, holding short, taking off, airborne, inbound, etc.), and present it as a live radar-style display with confidence scores — no machine learning required at runtime.

The long-term vision is to support live data feeds (ADS-B Exchange, LiveATC) and LLM-assisted transcript parsing for higher accuracy.

## What it does today (MVP)

- **Parses ATC transcripts** — regex-based extraction of 8 event types (taxi to runway, hold short, line up & wait, cleared for takeoff, contact departure, cleared to land, go around, sequence call) from timestamped controller/pilot phraseology
- **Reads ADS-B position data** — ingests lat/lon/alt/speed/on_ground ticks per aircraft
- **Fuses both sources** through a per-aircraft finite state machine that tracks 7 phases: `UNKNOWN → TAXIING → HOLDING_SHORT → LINED_UP → TAKEOFF_ROLL → AIRBORNE` and `INBOUND`
- **Physics overrides** — ADS-B data can force state transitions (e.g., on_ground + speed > 80kt → TAKEOFF_ROLL) regardless of what the transcript says
- **Confidence scoring** — blends ATC (70%) and ADS-B (30%) signals, penalizes missing callsigns, invalid runways, and stale data
- **Streamlit UI** — Folium map with color-coded aircraft markers, Play/Pause replay, timeline slider, speed control (0.5x–5x), aircraft table, and JSON snapshot export
- **Snapshot CLI** — headless batch mode that outputs a JSON snapshot of all aircraft states

Currently runs against mock data for KSFO (8 aircraft, 4 runways: 28L, 28R, 01L, 01R).

## Quick start

```bash
cd ATC_Project
pip install streamlit folium streamlit-folium
```

**Run the UI:**
```bash
streamlit run ui/app.py
```

**Run the snapshot CLI:**
```bash
PYTHONPATH=. python3 snapshot.py --pretty
```

**Run tests:**
```bash
PYTHONPATH=. pytest tests/ -v
```

## Project structure

```
ATC_Project/
├── core/
│   ├── models.py             # Enums (Phase, EventType) + dataclasses (ATCEvent, Position, AircraftState)
│   ├── transcript_parser.py  # Regex-based ATC transcript → list of ATCEvents
│   ├── adsb_reader.py        # ADS-B JSON → list of Positions
│   ├── confidence.py         # Confidence blending, decay, thresholds
│   ├── state_machine.py      # Per-aircraft FSM with physics overrides
│   └── fusion_engine.py      # Merges transcript + ADS-B on unified timeline
├── data/
│   ├── ksfo_config.json      # Airport config (runways, center coords, base_epoch)
│   ├── transcript_ksfo_sample.txt  # 54-line mock ATC transcript
│   └── adsb_ksfo_sample.json      # 80 position ticks for 8 aircraft
├── ui/
│   └── app.py                # Streamlit + Folium map with replay
├── tests/
│   └── test_parser.py        # 11 tests (8 event types + 3 edge cases)
├── snapshot.py               # CLI batch snapshot
├── ARCHITECTURE.md           # Detailed system spec
├── CLAUDE.md                 # Claude Code project instructions
└── PROMPTS.md                # Checkpoint prompts used during build
```

## How it was built

The MVP was built in 10 sequential checkpoints, each following a BUILD → VALIDATE → COMMIT pattern:

| # | Checkpoint | What it produced |
|---|-----------|-----------------|
| 1 | Pre-flight | Verified docs consistency, fixed AircraftState field mismatch |
| 2 | Models + Config | `core/models.py`, `data/ksfo_config.json` |
| 3 | Mock Data | `transcript_ksfo_sample.txt`, `adsb_ksfo_sample.json` |
| 4 | Transcript Parser | `core/transcript_parser.py` — regex matchers for all 8 event types |
| 5 | ADS-B Reader | `core/adsb_reader.py` — JSON loader + streaming generator |
| 6 | State Machine | `core/state_machine.py`, `core/confidence.py` — FSM + confidence scoring |
| 7 | Fusion Engine | `core/fusion_engine.py` — merged timeline, gap-fill policy |
| 8 | Snapshot CLI | `snapshot.py` — `--pretty` and `--out` flags |
| 9 | Streamlit UI | `ui/app.py` — map, replay, sidebar, export |
| 10 | Tests | `tests/test_parser.py` — 11 passing tests |

The full checkpoint prompts are preserved in [PROMPTS.md](PROMPTS.md) for reproducibility.

## Future (v2)

- LLM-assisted transcript parsing (Ollama/phi3) for higher accuracy on ambiguous phraseology
- Live ADS-B feeds (ADS-B Exchange API)
- Live ATC audio transcription (LiveATC + Whisper)
- Multi-airport support
- Conflict/incursion detection alerts
