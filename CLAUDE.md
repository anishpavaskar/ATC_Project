# ATC Semantic Radar — CLAUDE.md
Airport: KSFO | Stack: Python 3.11, Streamlit, Folium | No paid APIs, no LLMs at runtime

## Goal
Fuse timestamped ATC transcripts + ADS-B positions → per-aircraft state map with confidence scores.

## File Tree
```
atc_radar/
├── data/
│   ├── transcript_ksfo_sample.txt
│   ├── adsb_ksfo_sample.json
│   └── ksfo_config.json
├── core/
│   ├── models.py          # ATCEvent, Position, AircraftState, Snapshot dataclasses
│   ├── transcript_parser.py  # regex rules → List[ATCEvent]
│   ├── adsb_reader.py     # yields Position ticks from JSON
│   ├── state_machine.py   # 7-state FSM per aircraft
│   ├── fusion_engine.py   # merges ATC+ADS-B, runs FSMs
│   └── confidence.py      # scoring helpers
├── ui/app.py              # Streamlit map + replay slider
├── snapshot.py            # CLI → JSON snapshot
└── tests/test_parser.py
```

## Checkpoints (build in order)
- [ ] 1 — pre-flight spec check (no code)
- [ ] 2 — models.py + ksfo_config.json
- [ ] 3 — mock data (transcript + adsb JSON)
- [ ] 4 — transcript_parser.py
- [ ] 5 — adsb_reader.py
- [ ] 6 — state_machine.py + confidence.py
- [ ] 7 — fusion_engine.py
- [ ] 8 — snapshot.py CLI
- [ ] 9 — ui/app.py (Streamlit + Folium)
- [ ] 10 — tests/test_parser.py

## Key Models
```python
ATCEvent:    timestamp (epoch), raw_text, callsign, event_type, runway, sequence_num, confidence
Position:    timestamp, callsign, lat, lon, alt_ft, ground_speed_kt, on_ground
AircraftState: callsign, phase, runway, sequence_num, last_position,
               last_atc_event, phase_confidence, runway_confidence,
               sequence_confidence, updated_at
```

## Phases (FSM)
UNKNOWN → TAXIING → HOLDING_SHORT → LINED_UP → TAKEOFF_ROLL → AIRBORNE
INBOUND (separate chain via CLEARED_LAND)

## Event Types
TAXI_TO_RUNWAY, HOLD_SHORT, LINE_UP_WAIT, CLEARED_TAKEOFF,
CONTACT_DEPARTURE, CLEARED_LAND, GO_AROUND, SEQUENCE_CALL

## Confidence Rules
- ATC exact phrase match → 0.95 | partial → 0.65–0.80 | inferred → 0.50 cap
- ADS-B physics override (beats everything): on_ground+speed>80kt → TAKEOFF_ROLL; !on_ground+(alt>300 OR speed>120kt) → AIRBORNE
- Soft blend when no override: phase = ATC×0.7 + ADS-B×0.3
- Runway must match config runway IDs; discard + −0.15 confidence if not found
- No position for >30s → last_position = None (no gap-fill)
- Unknown state → show "UNKNOWN", never guess
- Transcript HH:MM:SS → epoch via base_epoch in ksfo_config.json

## Constraints
- Pure regex parser in v1 (no LLM at runtime)
- No gap-filling missing ADS-B coverage
- All confidence scores exposed in output
- Modular: transcript_parser swap point for LLM in v2
