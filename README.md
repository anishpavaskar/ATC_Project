# ATC Radar — Step-by-Step Guide

## Directory layout (everything lives here)
```
ATC_Project/
├── CLAUDE.md          ← auto-loaded by Claude Code every session
├── ARCHITECTURE.md    ← deep spec, agents reference by section number
├── PROMPTS.md         ← your prompting playbook, one block at a time
├── SETUP.sh           ← one-time setup (already run)
├── README.md          ← this file
├── requirements.txt
│
├── core/              ← all business logic (checkpoints 2–7)
├── data/              ← mock + real data files (checkpoint 3)
├── ui/                ← Streamlit app (checkpoint 9)
├── tests/             ← pytest suite (checkpoint 10)
└── .claude/
    ├── hooks/         ← block-prod-direct, format-on-write
    └── settings.json
```

---

## One-time setup (run once, then done)
```bash
# From the folder containing your 3 docs + SETUP.sh:
bash SETUP.sh
cd ATC_Project
code .
```

---

## The prompting rhythm (same pattern every checkpoint)

```
┌─────────────────────────────────────────────┐
│  1. Open PROMPTS.md                         │
│  2. Paste CHECKPOINT N — BUILD block        │
│  3. Wait for agent to finish all files      │
│  4. Paste CHECKPOINT N — VALIDATE block     │
│  5a. ✅ PASSED → commit → next checkpoint   │
│  5b. ❌ FAILED → paste fix prompt → back 4  │
└─────────────────────────────────────────────┘
```

**Never skip step 4.** Even if the code looks right, the validate block runs actual Python — it catches import errors, missing fields, and wrong confidence values that a visual review misses.

---

## Checkpoint-by-checkpoint

### Checkpoint 1 — Pre-flight
```
[Paste into Claude Code chat]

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
**Pass condition:** agent correctly answers all 5 points.  
**Commit:** `git commit -m "cp1: pre-flight passed"`

---

### Checkpoint 2 — Models + Config
Paste CP2 BUILD block from PROMPTS.md → then CP2 VALIDATE.  
**Files created:** `core/models.py`, `data/ksfo_config.json`  
**Quick sanity check:**
```bash
python3 -c "from core.models import ATCEvent, Phase, EventType; print('✅ models OK')"
```
**Commit:** `git commit -am "cp2: models and config"`

---

### Checkpoint 3 — Mock Data
Paste CP3 BUILD → CP3 VALIDATE.  
**Files created:** `data/transcript_ksfo_sample.txt`, `data/adsb_ksfo_sample.json`  
**Quick sanity check:**
```bash
wc -l data/transcript_ksfo_sample.txt      # should be ≥ 40
python3 -c "import json; d=json.load(open('data/adsb_ksfo_sample.json')); print(len(d), 'ticks')"
```
**Commit:** `git commit -am "cp3: mock data"`

---

### Checkpoint 4 — Transcript Parser
Paste CP4 BUILD → CP4 VALIDATE.  
**Files created:** `core/transcript_parser.py`  
**Quick sanity check:**
```bash
python3 core/transcript_parser.py | python3 -m json.tool | head -40
```
**Commit:** `git commit -am "cp4: transcript parser"`

---

### Checkpoint 5 — ADS-B Reader
Paste CP5 BUILD → CP5 VALIDATE.  
**Files created:** `core/adsb_reader.py`  
**Quick sanity check:**
```bash
python3 core/adsb_reader.py   # should print 10 positions
```
**Commit:** `git commit -am "cp5: adsb reader"`

---

### Checkpoint 6 — State Machine + Confidence
Paste CP6 BUILD → CP6 VALIDATE.  
**Files created:** `core/state_machine.py`, `core/confidence.py`  
**Quick sanity check:**
```bash
python3 core/state_machine.py   # should print 3 transitions
```
**Commit:** `git commit -am "cp6: state machine and confidence"`

---

### Checkpoint 7 — Fusion Engine
Paste CP7 BUILD → CP7 VALIDATE.  
**Files created:** `core/fusion_engine.py`  
**Quick sanity check:**
```bash
python3 core/fusion_engine.py   # should print callsign | phase table
```
**Commit:** `git commit -am "cp7: fusion engine"`

---

### Checkpoint 8 — Snapshot CLI
Paste CP8 BUILD → CP8 VALIDATE.  
**Files created:** `snapshot.py`  
**Quick sanity check:**
```bash
python3 snapshot.py --pretty | python3 -m json.tool
```
**Commit:** `git commit -am "cp8: snapshot CLI"`

---

### Checkpoint 9 — Streamlit UI
Paste CP9 BUILD → CP9 VALIDATE.  
**Files created:** `ui/app.py`  
**Quick sanity check:**
```bash
pip install -r requirements.txt
streamlit run ui/app.py
```
**Commit:** `git commit -am "cp9: streamlit UI"`

---

### Checkpoint 10 — Tests
Paste CP10 BUILD → CP10 VALIDATE.  
**Files created:** `tests/test_parser.py`  
**Quick sanity check:**
```bash
pytest tests/ -v
```
**Commit:** `git commit -am "cp10: tests — MVP complete 🎉"`

---

## Recovery prompts

### Agent modified the wrong files
```
Stop. List every file you modified in this session.
Compare against the allowed files for checkpoint [N] in PROMPTS.md.
Revert all changes to files outside that list using git checkout.
Then continue.
```

### Validation failing after 2 attempts
```
Checkpoint [N] has failed twice.
Current file contents: [paste the broken file]
Error: [paste the error]
Read ARCHITECTURE.md §[N] and rewrite from scratch.
Do not preserve any of the previous implementation.
```

### Lost context mid-session
```
Read CLAUDE.md and ARCHITECTURE.md. 
We are mid-way through checkpoint [N].
The following files exist and are correct: [list them]
The following file is broken: [filename]
Continue from there only.
```

---

## After MVP — v2 LLM upgrade
```bash
# Install ollama
brew install ollama
ollama pull phi3:mini
ollama serve &

# Then paste the LLM UPGRADE block from PROMPTS.md
```

---

## MCP summary
| MCP | Purpose | Status |
|-----|---------|--------|
| claude-flow | Agent orchestration + memory | ✅ installed |
| filesystem | Read/write ATC_Project files across sessions | ✅ installed |
| git | Auto-commit after each checkpoint pass | ✅ installed |
| fetch | Live ADS-B / transcript feeds (v2 only) | ⬜ add later |
