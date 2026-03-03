# ATC Radar — Claude Code Agent Prompts
## How to use this file
1. Paste one checkpoint prompt at a time into Claude Code chat
2. Each prompt has 3 phases: BUILD → VALIDATE → CONFIRM
3. Do not proceed to the next checkpoint until you see ✅ CHECKPOINT PASSED
4. Claude Code will self-validate against CLAUDE.md and ARCHITECTURE.md each time

---

## CHECKPOINT 1 — Pre-flight (no code)
```
Read CLAUDE.md and ARCHITECTURE.md fully before doing anything.

Respond with:
1) Airport + stack
2) Checkpoints 1–10 names in order
3) The 7 phases (exact enum values)
4) The 8 event types (exact enum values)
5) Time model: how transcript HH:MM:SS maps to epoch, and where base_epoch lives

Do not write any code yet.
If any of these are ambiguous or inconsistent across docs, propose exact doc edits first.
```
Expected response: a clean summary hitting all 5 points. If the agent flags an inconsistency, fix the docs before continuing.

---

## CHECKPOINT 2 — Models + Config

### BUILD
```
Read CLAUDE.md and ARCHITECTURE.md §3.

Build checkpoint 2:
- core/models.py: dataclasses ATCEvent, Position, AircraftState, Snapshot
  + enums EventType (8 values) and Phase (7 values), exactly as specced
- data/ksfo_config.json: KSFO center + 4 runways (28L, 28R, 01L, 01R) with threshold coords

No logic. Types and config only.
```

### VALIDATE
```
Validate checkpoint 2 against CLAUDE.md Key Models section.

Check:
1. Every field listed in CLAUDE.md Key Models exists in models.py with correct type
2. All 8 EventType values present
3. All 7 Phase values present
4. ksfo_config.json has all 4 runways with lat/lon
5. Run: python -c "from core.models import ATCEvent, Phase, EventType; print('OK')"

List any discrepancies. Fix them. Then respond: ✅ CHECKPOINT 2 PASSED or ❌ FAILED: <reason>
```

---

## CHECKPOINT 3 — Mock Data

### BUILD
```
Read CLAUDE.md and ARCHITECTURE.md §8.

Build checkpoint 3:
- data/transcript_ksfo_sample.txt: 40+ lines of realistic KSFO ATC
  - Cover all 8 event types at least once
  - Use runways 28L, 28R, 01L, 01R
  - Mix: SWA, UAL, DAL, AAL, SKW callsigns + 2 GA N-numbers
  - Format: [HH:MM:SS] FACILITY: CALLSIGN, phraseology
  - Time range: 09:00:00–09:05:00
- data/adsb_ksfo_sample.json: 8 aircraft, 90s of ticks at 10s intervals
  - Callsigns must overlap with transcript
  - on_ground=true + speed 5-20kt for taxiing aircraft
  - on_ground=false + speed 80-160kt + alt 0→3000ft for departures
  - Realistic KSFO lat/lon (37.60–37.64°N, 122.35–122.42°W)
```

### VALIDATE
```
Validate checkpoint 3.

Check:
1. Count lines in transcript — must be ≥ 40
2. Confirm all 8 EventType trigger phrases appear in the transcript
3. Confirm all 8 ADS-B callsigns appear in transcript too
4. Confirm ADS-B JSON parses cleanly:
   python -c "import json; d=json.load(open('data/adsb_ksfo_sample.json')); print(len(d), 'ticks')"
5. Spot-check: one aircraft should show a clear TAXIING→AIRBORNE arc in the ADS-B data

List any gaps. Fix them. Then respond: ✅ CHECKPOINT 3 PASSED or ❌ FAILED: <reason>
```

---

## CHECKPOINT 4 — Transcript Parser

### BUILD
```
Read CLAUDE.md and ARCHITECTURE.md §7.

Build checkpoint 4 — core/transcript_parser.py:
- Input: path to transcript txt file + path to ksfo_config.json
- Output: List[ATCEvent] sorted by timestamp (epoch float)
- Time conversion: load base_epoch and transcript_start_time from config.
  Convert each line's [HH:MM:SS] to epoch:
  epoch = base_epoch + (line_seconds - start_seconds)
  where line_seconds = HH*3600 + MM*60 + SS
- One function per EventType, each returns ATCEvent|None
- Pure regex only — no NLP libraries
- Callsign regex: ([A-Z]{2,3}\d{2,4}[A-Z]?) | (N\d{4,5}[A-Z]{0,2})
- Runway regex: \b(0?[1-9]|[12]\d|3[0-6])[LRC]?\b
  THEN validate extracted runway against config runway IDs.
  If not in config: set runway=None, reduce confidence by 0.15
- Sequence regex: #(\d) | number (one|two|three|\d)
- Confidence: exact phrase=0.95, partial=0.70, callsign inferred=0.50 cap
- Store original line in raw_text field
- __main__ block: prints all parsed events as pretty JSON
```

### VALIDATE
```
Validate checkpoint 4.

Run: python core/transcript_parser.py

Check:
1. Output is valid JSON list
2. Count of parsed events — should be ≥ 20 from a 40-line transcript
3. Every event has: timestamp (epoch float), raw_text, callsign (or null), event_type, confidence
4. At least one event of each EventType appears in output
5. No event has confidence > 0.95 or < 0.0
6. Check one CLEARED_TAKEOFF event — runway should be "28L" or "28R" (config-validated)
7. At least 5 lines must parse to None (chatter/noise) — confirm this in output
8. Verify epoch conversion:
   python -c "
   import json
   events = json.load(open('/tmp/events.json'))  # redirect __main__ output first
   t0 = events[0]['timestamp']
   print('first event epoch:', t0)  # should be >= 1700000000.0
   "

Fix any issues. Then respond: ✅ CHECKPOINT 4 PASSED or ❌ FAILED: <reason>
```

---

## CHECKPOINT 5 — ADS-B Reader

### BUILD
```
Read CLAUDE.md and ARCHITECTURE.md §8.

Build checkpoint 5 — core/adsb_reader.py:
- load_all(path) → List[Position] sorted by timestamp
- stream_positions(path, start_time, speed_multiplier=1.0) → generator yielding
  Position objects with wall-clock timing (use time.sleep)
- Infer on_ground: use JSON flag if present, else alt_ft < 100 AND speed < 50kt
- __main__ block: prints first 10 positions from sample file
```

### VALIDATE
```
Validate checkpoint 5.

Run: python core/adsb_reader.py

Check:
1. Prints exactly 10 Position objects
2. Each has all fields: timestamp, callsign, lat, lon, alt_ft, ground_speed_kt, on_ground
3. on_ground is bool (not int)
4. Run:
   python -c "
   from core.adsb_reader import load_all
   positions = load_all('data/adsb_ksfo_sample.json')
   print(len(positions), 'total positions')
   print(set(p.callsign for p in positions), 'unique callsigns')
   "
5. Unique callsigns should match the 8 aircraft in mock data

Fix issues. Then respond: ✅ CHECKPOINT 5 PASSED or ❌ FAILED: <reason>
```

---

## CHECKPOINT 6 — State Machine + Confidence

### BUILD
```
Read CLAUDE.md Phases + Confidence Rules, and ARCHITECTURE.md §4.

Build checkpoint 6:

core/confidence.py:
- HARD_TRANSITION = 0.85
- blend(atc_conf, adsb_conf, atc_weight=0.7) → float
- decay(current_conf, seconds_elapsed, rate=0.1) → float, floor at 0.0

core/state_machine.py:
- Class AircraftFSM(callsign: str)
- process(atc_event: ATCEvent|None, position: Position|None) → AircraftState
- Implement all transitions from ARCHITECTURE.md §4 diagram
- ADS-B physics overrides (check first, beat everything):
    on_ground=True  AND speed > 80kt           → force TAKEOFF_ROLL
    on_ground=False AND (alt_ft > 300 OR speed > 120kt) → force AIRBORNE
- Never transition to a state with blended confidence < 0.5 — stay current
- __main__ block: simulate 3 hardcoded events, print state after each
```

### VALIDATE
```
Validate checkpoint 6.

Run: python core/state_machine.py

Check:
1. 3 state transitions printed cleanly
2. Each AircraftState has phase_confidence, runway_confidence, sequence_confidence
3. Test AIRBORNE physics override:
   python -c "
   from core.models import Position
   from core.state_machine import AircraftFSM
   from core.models import Phase
   fsm = AircraftFSM('TEST1')
   p = Position(timestamp=0, callsign='TEST1', lat=37.62, lon=-122.38,
                alt_ft=500, ground_speed_kt=120, on_ground=False)
   state = fsm.process(None, p)
   assert state.phase == Phase.AIRBORNE, f'Got {state.phase}'
   print('AIRBORNE override OK')
   "
4. Test TAKEOFF_ROLL physics override:
   python -c "
   from core.models import Position
   from core.state_machine import AircraftFSM
   from core.models import Phase
   fsm = AircraftFSM('TEST2')
   p = Position(timestamp=0, callsign='TEST2', lat=37.62, lon=-122.38,
                alt_ft=0, ground_speed_kt=90, on_ground=True)
   state = fsm.process(None, p)
   assert state.phase == Phase.TAKEOFF_ROLL, f'Got {state.phase}'
   print('TAKEOFF_ROLL override OK')
   "
5. Test low-confidence ATC does NOT force transition:
   Create ATCEvent with confidence=0.40, process it, assert phase stays UNKNOWN

Fix issues. Then respond: ✅ CHECKPOINT 6 PASSED or ❌ FAILED: <reason>
```

---

## CHECKPOINT 7 — Fusion Engine

### BUILD
```
Read CLAUDE.md Fusion Policy and ARCHITECTURE.md §6.

Build checkpoint 7 — core/fusion_engine.py:
- Class FusionEngine(config_path, transcript_path, adsb_path)
- run_batch() → Dict[str, AircraftState]
  - Load all data, merge and sort by timestamp
  - One AircraftFSM per callsign, created on first contact
  - Return final state dict after all data processed
- step(sim_time: float) → Dict[str, AircraftState]
  - Process all events up to sim_time, return current snapshot
- __main__: print summary table — callsign | phase | runway | phase_conf
```

### VALIDATE
```
Validate checkpoint 7.

Run: python core/fusion_engine.py

Check:
1. Summary table prints without errors
2. All 8 callsigns from mock data appear in output
3. No aircraft shows a phase contradicting its ADS-B arc
   (aircraft at alt > 500ft must not be TAXIING)
4. At least one aircraft has runway assigned (not None)
5. No confidence score > 1.0 or < 0.0 anywhere
6. Test step() isolation:
   python -c "
   from core.fusion_engine import FusionEngine
   fe = FusionEngine('data/ksfo_config.json',
                     'data/transcript_ksfo_sample.txt',
                     'data/adsb_ksfo_sample.json')
   early = fe.step(1700000030.0)
   late  = fe.step(1700000090.0)
   print('early:', len(early), 'late:', len(late))
   # late aircraft count should be >= early
   "

Fix issues. Then respond: ✅ CHECKPOINT 7 PASSED or ❌ FAILED: <reason>
```

---

## CHECKPOINT 8 — Snapshot CLI

### BUILD
```
Read ARCHITECTURE.md §8 JSON shape exactly.

Build checkpoint 8 — snapshot.py at project root:
- python snapshot.py → runs fusion engine batch, prints JSON snapshot
- JSON shape exactly as specced in ARCHITECTURE.md §8
- Aircraft with phase=UNKNOWN include "unknown": true
- --pretty flag for indented output
- --out <file> flag to write to file
```

### VALIDATE
```
Validate checkpoint 8.

Run: python snapshot.py --pretty

Check:
1. Output is valid JSON: python snapshot.py | python -m json.tool
2. Top-level keys: airport, snapshot_time, aircraft
3. Each aircraft entry has: phase, runway, sequence_num, position, confidence, last_updated
4. confidence sub-object has: phase, runway, sequence (null OK)
5. UNKNOWN aircraft flagged with "unknown": true
6. File output works: python snapshot.py --out /tmp/snap.json && python -m json.tool /tmp/snap.json

Fix issues. Then respond: ✅ CHECKPOINT 8 PASSED or ❌ FAILED: <reason>
```

---

## CHECKPOINT 9 — Streamlit UI

### BUILD
```
Read ARCHITECTURE.md §9 layout diagram.

Build checkpoint 9 — ui/app.py:

Map (main panel):
- Folium map, center KSFO (37.6213, -122.3790), zoom 14
- CircleMarker per aircraft that has a known position
- Color by phase: UNKNOWN=gray, TAXIING/HOLDING_SHORT=yellow,
  LINED_UP/TAKEOFF_ROLL=orange, AIRBORNE=red, INBOUND=blue
- Popup: callsign, phase, runway, all 3 confidence scores, last_updated

Sidebar:
- Replay speed: selectbox [0.5x, 1x, 2x, 5x]
- Current sim time display
- Aircraft table: callsign | phase | runway | phase_conf (all aircraft)
- Export Snapshot: st.download_button with JSON

Replay:
- st.session_state tracks sim_time
- Auto-advance on rerun by (tick_interval / speed)
- Pause/Play button in header

Dependencies: streamlit, folium, streamlit-folium
```

### VALIDATE
```
Validate checkpoint 9.

Run: streamlit run ui/app.py

Check:
1. App loads with no Python errors in terminal
2. Map renders centered on KSFO area with visible airport surroundings
3. At least one colored aircraft marker on map
4. Click marker → popup shows all required fields including confidence scores
5. Sidebar aircraft table has correct columns, all aircraft listed
6. Change speed → sim time visibly advances faster/slower
7. Export Snapshot → downloaded file is valid JSON
8. An aircraft with no ADS-B position appears in sidebar only, NOT on map

Fix issues. Then respond: ✅ CHECKPOINT 9 PASSED or ❌ FAILED: <reason>
```

---

## CHECKPOINT 10 — Tests

### BUILD
```
Read ARCHITECTURE.md §7 event table.

Build checkpoint 10 — tests/test_parser.py:
- One test per EventType (8 tests) using realistic ATC input strings
- Each test asserts: correct event_type, correct runway where applicable,
  callsign not None, confidence >= 0.80
- 3 edge case tests:
  a) No callsign in line → callsign=None, confidence <= 0.60
  b) Ambiguous runway mention → confidence < 0.80
  c) Irrelevant chatter line → parse returns None
- pytest fixtures for parser instance
```

### VALIDATE
```
Validate checkpoint 10.

Run: pytest tests/ -v

Check:
1. All 11 tests collected and pass
2. No bare assert without a failure message
3. Edge case (c): confirm "Standby" or similar noise line returns None
4. Run full stack smoke test:
   python snapshot.py --pretty | python -m json.tool
   streamlit run ui/app.py &
   sleep 5 && curl -s http://localhost:8501 | grep -q "ATC" && echo "UI OK"

Fix failures. Then respond: ✅ CHECKPOINT 10 PASSED — MVP COMPLETE or ❌ FAILED: <reason>
```

---

## FUTURE — LLM Parser Upgrade (v2)

### BUILD
```
Read core/transcript_parser.py fully before touching anything.

Add LLM fallback without modifying any existing regex logic:

1. core/llm_parser.py:
   - llm_parse(line: str) → ATCEvent|None
   - POST to http://localhost:11434/api/generate (ollama local API)
   - System prompt constrains output to strict JSON matching ATCEvent schema
   - Cap returned confidence at 0.80
   - Timeout 3s, return None on any failure — never crash the pipeline

2. core/transcript_parser.py additions only:
   - USE_LLM = os.getenv("ATC_USE_LLM", "false") == "true"
   - If regex confidence < 0.65 AND USE_LLM: call llm_parse as fallback
   - Log which path was used per line (regex vs llm)

3. snapshot.py: add --no-llm flag (sets USE_LLM=false regardless of env)

Constraint: existing regex tests must still pass unchanged.
```

### VALIDATE
```
Validate LLM upgrade.

Check:
1. pytest tests/ -v — all original tests pass
2. ATC_USE_LLM=false python snapshot.py --pretty → output identical to before
3. ATC_USE_LLM=true python snapshot.py --pretty → runs without error
4. Test llm_parser directly:
   python -c "
   from core.llm_parser import llm_parse
   r = llm_parse('[09:02:11] TWR: SWA12, winds 280 at 12, rwy two eight left, cleared takeoff')
   print(r)
   assert r is None or r.confidence <= 0.80
   print('confidence cap OK')
   "
5. Kill ollama process, re-run — pipeline must not crash, just skip LLM path

Fix issues. Then respond: ✅ LLM UPGRADE PASSED or ❌ FAILED: <reason>
```
