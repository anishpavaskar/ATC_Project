# ATC Semantic Radar — MVP Architecture
**Airport:** KSFO (San Francisco International)  
**Stack:** Python 3.11+, Streamlit, Folium, regex-only parser, plain JSON  
**UI:** Streamlit + Folium (fastest path to running demo)

---

## 1. System Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                        DATA SOURCES                             │
│                                                                 │
│   transcript_sample.txt          adsb_sample.json              │
│   (timestamped ATC text)         (timestamped positions)        │
└────────────┬────────────────────────────┬───────────────────────┘
             │                            │
             ▼                            ▼
┌────────────────────┐       ┌────────────────────────┐
│  TranscriptParser  │       │      ADSBReader         │
│                    │       │                         │
│  regex + rules →   │       │  mock playback or       │
│  List[ATCEvent]    │       │  real dump1090 feed     │
└────────┬───────────┘       └───────────┬────────────┘
         │  ATCEvent stream              │  Position stream
         └──────────────┬────────────────┘
                        ▼
           ┌────────────────────────┐
           │     FusionEngine       │
           │                        │
           │  per-aircraft          │
           │  StateMachine          │
           │  + confidence scorer   │
           └────────────┬───────────┘
                        │  Dict[callsign → AircraftState]
                        ▼
           ┌────────────────────────┐
           │     Snapshot           │
           │                        │
           │  JSON export           │
           │  (snapshot.py CLI)     │
           └────────────┬───────────┘
                        │
                        ▼
           ┌────────────────────────┐
           │     Streamlit UI       │
           │                        │
           │  Folium map            │
           │  State labels          │
           │  Replay slider         │
           └────────────────────────┘
```

---

## 2. File Tree

```
atc_radar/
│
├── README.md
├── requirements.txt
│
├── data/
│   ├── transcript_ksfo_sample.txt     # ~40 lines of realistic KSFO phraseology
│   ├── adsb_ksfo_sample.json          # ~20 aircraft, 60s of position ticks
│   └── ksfo_config.json               # airport meta: runways, coords, thresholds
│
├── core/
│   ├── models.py                      # dataclasses: ATCEvent, Position, AircraftState, Snapshot
│   ├── transcript_parser.py           # regex ruleset → List[ATCEvent]
│   ├── adsb_reader.py                 # loads JSON feed, yields Position ticks
│   ├── state_machine.py               # per-aircraft FSM (7 states)
│   ├── fusion_engine.py               # merges ATC + ADS-B, runs FSMs, scores confidence
│   └── confidence.py                  # confidence scoring helpers
│
├── ui/
│   └── app.py                         # Streamlit app (map + sidebar + replay)
│
├── snapshot.py                        # CLI: python snapshot.py → prints JSON state
└── tests/
    └── test_parser.py                 # unit tests for core phraseology rules
```

---

## 3. Data Models (`core/models.py`)

```python
@dataclass
class ATCEvent:
    timestamp: float          # unix epoch (converted from HH:MM:SS via base_epoch)
    raw_text: str             # original transcript line, for debugging
    callsign: str | None
    event_type: EventType     # enum (see §5)
    runway: str | None        # "28L", "01R", etc. — must match config runway IDs
    sequence_num: int | None  # 1, 2, 3 or None
    confidence: float         # 0.0–1.0

@dataclass
class Position:
    timestamp: float
    callsign: str
    lat: float
    lon: float
    alt_ft: int
    ground_speed_kt: int
    on_ground: bool           # from ADS-B flag

@dataclass
class AircraftState:
    callsign: str
    phase: Phase              # enum (see §4)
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
```

---

## 4. Aircraft Phase State Machine (`core/state_machine.py`)

**7 states:**

```
UNKNOWN
  │
  ├─[taxi clearance]──────────► TAXIING
  │                                │
  │                    [hold short]▼
  │                            HOLDING_SHORT
  │                                │
  │                    [line up]───▼
  │                            LINED_UP
  │                                │
  │                    [cleared TO]▼
  │                            TAKEOFF_ROLL   ← ADS-B: speed > 80kt + on_ground
  │                                │
  │                    [airborne / spd+alt]
  │                                ▼
  │                            AIRBORNE
  │
  └─[cleared land]────────────► INBOUND
```

**Transition rules (priority order):**
1. **ADS-B physics override (unambiguous):**
   - Force `TAKEOFF_ROLL` if `on_ground == true` AND `speed > 80kt`
   - Force `AIRBORNE` if `on_ground == false` AND (`alt_ft > 300` OR `speed > 120kt`)
   - These fire regardless of ATC confidence — physics wins
2. ATC event with confidence ≥ 0.85 → hard transition
3. ATC event with confidence 0.5–0.84 → transition + lower phase_confidence
4. ADS-B position (speed/alt) as soft signal → influences confidence weighting
5. Neither → stay in current phase, decay confidence over time

---

## 5. Event Types (`EventType` enum)

| Enum | Trigger phrase examples | Fields extracted |
|------|------------------------|-----------------|
| `TAXI_TO_RUNWAY` | "taxi to runway", "taxi via" | callsign, runway |
| `HOLD_SHORT` | "hold short of runway", "hold short" | callsign, runway |
| `LINE_UP_WAIT` | "line up and wait", "position and hold" | callsign, runway |
| `CLEARED_TAKEOFF` | "cleared for takeoff", "cleared takeoff" | callsign, runway |
| `CONTACT_DEPARTURE` | "contact departure", "frequency change" | callsign |
| `CLEARED_LAND` | "cleared to land", "cleared landing" | callsign, runway |
| `GO_AROUND` | "go around", "missed approach" | callsign |
| `SEQUENCE_CALL` | "#1", "number one", "number 2 traffic" | callsign, sequence_num |

---

## 6. Fusion Logic (`core/fusion_engine.py`)

```
For each time tick:

1. Advance ADS-B reader → new Position objects
2. Advance transcript parser → new ATCEvent objects (up to current tick)
3. For each aircraft seen in either feed:
   a. Run StateMachine.process(atc_event, position)
   b. Compute blended confidence:
      - runway_confidence = max(atc_conf, adsb_positional_conf)
      - phase_confidence  = weighted blend (ATC 0.7 + ADS-B 0.3 when both present)
   c. If position unknown and phase unknown → mark UNKNOWN, do NOT gap-fill
4. Emit updated AircraftState per callsign
```

**Gap-fill policy:** If ADS-B has no position for a callsign for >30s, `last_position = None`. If ATC has no event for >120s, confidence decays by 0.1/tick.

---

## 7. Transcript Parser Design (`core/transcript_parser.py`)

Uses **pure regex + rule matching** (no LLM, no ML model). 

```
Input line:  "[09:14:32] GND: SWA1234, taxi to runway 28L via Bravo, hold short"
                  │           │                    │              │
               timestamp   callsign             runway          event_type
```

Callsign patterns: `[A-Z]{2,3}\d{2,4}[A-Z]?` (airline + flight num)  
Runway patterns: `\b(0?[1-9]|[12]\d|3[0-6])[LRC]?\b`  
Sequence patterns: `#(\d)|number (\w+)` (with word-to-int mapping)

Each rule returns `confidence` based on:
- Exact phrase match → 0.95
- Partial/noisy match → 0.65–0.80
- Callsign only inferred from context → 0.50

**Runway validation:** after extracting a runway string with regex, validate it against `ksfo_config.json runways` list. If not found in config, discard it (set `runway=None`, reduce confidence by 0.15). This prevents false positives from wind headings, frequencies, and other numbers.

---

## 8. ADS-B Mock Data Format (`data/adsb_ksfo_sample.json`)

```json
[
  {
    "timestamp": 1700000000.0,
    "callsign": "SWA1234",
    "lat": 37.6213,
    "lon": -122.3790,
    "alt_ft": 0,
    "ground_speed_kt": 12,
    "on_ground": true
  },
  ...
]
```

Real dump1090 JSON is identical shape — reader will work with both.

---

## 9. Streamlit UI Layout (`ui/app.py`)

```
┌─────────────────────────────────────────────────────┐
│  ATC Semantic Radar — KSFO             [⏸ Pause]    │
├──────────────────────┬──────────────────────────────┤
│                      │  SIDEBAR                     │
│   FOLIUM MAP         │  ─────────────               │
│                      │  Replay Speed: [1x ▼]        │
│  ● SWA1234           │  Sim Time: 09:14:32          │
│    TAXIING / 28L     │                              │
│    conf: 0.91        │  Aircraft List:              │
│                      │  SWA1234  TAXIING   0.91     │
│  ● UAL890            │  UAL890   LINED_UP  0.88     │
│    LINED_UP / 28R    │  DAL55    AIRBORNE  0.95     │
│    conf: 0.88        │                              │
│                      │  [Export JSON Snapshot]      │
│  ● DAL55             │                              │
│    AIRBORNE          │                              │
└──────────────────────┴──────────────────────────────┘
```

Aircraft markers color-coded by phase:
- 🟡 TAXIING / HOLDING_SHORT
- 🟠 LINED_UP / TAKEOFF_ROLL  
- 🔴 AIRBORNE
- ⚪ UNKNOWN

---

## 10. KSFO Airport Config (`data/ksfo_config.json`)

```json
{
  "icao": "KSFO",
  "name": "San Francisco International",
  "center": { "lat": 37.6213, "lon": -122.3790 },
  "base_epoch": 1700000000.0,
  "transcript_start_time": "09:00:00",
  "runways": [
    { "id": "28L", "threshold_lat": 37.6157, "threshold_lon": -122.3571 },
    { "id": "28R", "threshold_lat": 37.6090, "threshold_lon": -122.3571 },
    { "id": "01L", "threshold_lat": 37.6036, "threshold_lon": -122.3848 },
    { "id": "01R", "threshold_lat": 37.6036, "threshold_lon": -122.3728 }
  ]
}
```

`base_epoch` anchors the transcript to the ADS-B timeline. Transcript `[HH:MM:SS]` is converted to epoch as:
```
epoch = base_epoch + (HH:MM:SS_seconds - transcript_start_time_seconds)
```
Both feeds share the same epoch space after conversion.

---

## 11. Build Order (Checkpoints)

| # | Component | File(s) | Deliverable |
|---|-----------|---------|-------------|
| ✅ 1 | **This doc** | `ARCHITECTURE.md` | You're reading it |
| ⬜ 2 | **Models + config** | `models.py`, `ksfo_config.json` | Importable types |
| ⬜ 3 | **Mock data** | `transcript_ksfo_sample.txt`, `adsb_ksfo_sample.json` | Realistic test inputs |
| ⬜ 4 | **Parser** | `transcript_parser.py` | ATCEvent list from transcript |
| ⬜ 5 | **ADS-B reader** | `adsb_reader.py` | Position tick iterator |
| ⬜ 6 | **State machine** | `state_machine.py`, `confidence.py` | Per-aircraft FSM |
| ⬜ 7 | **Fusion engine** | `fusion_engine.py` | Full AircraftState dict |
| ⬜ 8 | **Snapshot CLI** | `snapshot.py` | `python snapshot.py` → JSON |
| ⬜ 9 | **Streamlit UI** | `ui/app.py` | Running map with replay |
| ⬜ 10 | **Tests** | `tests/test_parser.py` | Parser regression tests |

Each checkpoint is independently runnable/verifiable before moving to the next.

---

## 12. Dependencies (`requirements.txt`)

```
streamlit>=1.32
folium>=0.16
streamlit-folium>=0.20
python-dateutil>=2.9
regex>=2024.0
pytest>=8.0        # optional, tests only
```

**No paid APIs. No LLMs at runtime. No audio. Fully offline.**

---

## Ready to build?

Reply with **"go"** (or a checkpoint number) and I'll generate that checkpoint's complete code.
