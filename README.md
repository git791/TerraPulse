# TerraPulse 🌊

**APAC's Real-Time Community Resilience Intelligence Grid**

> APAC Gen AI Academy Hackathon · Track: Data Intelligence & Decision Acceleration  
> Author: Mohammed Ayaan Adil Ahmed

---

## What is TerraPulse?

TerraPulse fuses satellite, IoT, and citizen data into a live, hyperlocal **Resilience Score** for every ~100m hex cell in a city, and puts that intelligence into the hands of both disaster-response officers and the most vulnerable citizens — fast enough to act on, not just report on.

### Three interfaces, one data layer

| Interface | Who uses it | What it does |
|---|---|---|
| 🗺️ **Ops Dashboard** | EOC disaster officers | Live hex-grid map of Bengaluru with risk scores, Ops Copilot chat, top-10 risk ranking, human-in-the-loop confirmation modal |
| 📱 **Citizen Copilot** | Residents (WhatsApp/SMS/voice) | Multilingual hyperlocal guidance — nearest shelter, flood ETA, evacuation steps |
| 📋 **Community Registrar** | NGO / community health workers | Register vulnerable households (mobility, medical, language needs) so they're prioritised |

---

## Quick Start

### Prerequisites
- Python 3.11+
- A Gemini API key (get one free at [aistudio.google.com](https://aistudio.google.com/app/apikey))
- Optional: Google Maps JavaScript API key for the premium map view

### 1. Clone & configure

```bash
git clone <repo-url>
cd TerraPulse
cp .env.example .env
# Edit .env and add your GEMINI_API_KEY
```

### 2. Install backend dependencies

```bash
cd backend
pip install -r requirements.txt
```

### 3. Run the backend

```bash
# From the project root
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

The API will start at `http://localhost:8000`. On startup it:
- Generates the Bengaluru hex grid (~250 cells covering the Bellandur lake / ORR flood zone)
- Runs the synthetic monsoon scenario data generator
- Computes composite Resilience Scores for all cells
- Loads everything into the in-memory SQLite store

### 4. Open the frontend

Open `frontend/index.html` in your browser (or use a simple static server):

```bash
# Using Python's built-in server from the frontend folder
cd frontend
python -m http.server 3000
# Then open http://localhost:3000
```

Or just open `frontend/index.html` directly — it works as a static file.

---

## Architecture

```
TerraPulse/
├── backend/
│   ├── main.py                 # FastAPI entrypoint (8 API routes)
│   ├── config.py               # Env var loading
│   ├── requirements.txt
│   ├── agents/
│   │   ├── ops_copilot.py      # Gemini Ops Copilot (HITL-gated)
│   │   ├── citizen_copilot.py  # Gemini multilingual Citizen Copilot
│   │   └── registrar.py        # NGO household registration agent
│   ├── data/
│   │   ├── h3_grid.py          # H3 hex grid for Bengaluru
│   │   ├── synthetic_data.py   # Monsoon scenario data generator
│   │   └── scoring.py          # Resilience score computation
│   └── db/
│       └── mock_db.py          # SQLite in-memory store
└── frontend/
    ├── index.html              # Ops Dashboard
    ├── citizen.html            # Citizen Copilot (WhatsApp UI)
    ├── registrar.html          # Community Registrar form
    ├── css/styles.css
    └── js/
        ├── dashboard.js
        ├── citizen.js
        └── registrar.js
```

### Resilience Score Formula

```
resilience_score(hex, t) =
    w1 × hazard_exposure(hex, t)       [default: 0.45]
  + w2 × infrastructure_fragility(hex)  [default: 0.30]
  + w3 × population_vulnerability(hex)  [default: 0.25]
```

Weights are configurable per hazard type via `.env`.

| Score | Risk Level |
|---|---|
| ≥ 0.75 | 🔴 CRITICAL |
| ≥ 0.55 | 🟠 HIGH |
| ≥ 0.35 | 🟡 MEDIUM |
| < 0.35 | 🟢 LOW |

---

## Human-in-the-Loop (HITL)

Per the PRD's Responsible AI principles:
> *"Automating dispatch decisions end-to-end without a human in the loop is explicitly out of scope. The Ops Copilot recommends; a human officer confirms."*

When the Ops Copilot generates a dispatch recommendation:
1. A **confirmation modal** appears in the dashboard
2. The officer reviews the recommendation and cited data
3. Officer clicks **Confirm** or **Override** (with reason required)
4. Only then is the action logged to `recommendations_log`

Configure HITL behaviour in `.env`:
```
HUMAN_IN_THE_LOOP_REQUIRED=true
HUMAN_IN_THE_LOOP_CONFIRMATION_TIMEOUT_SECONDS=300
HUMAN_IN_THE_LOOP_OVERRIDE_REASON_REQUIRED=true
```

---

## API Reference

| Endpoint | Method | Description |
|---|---|---|
| `/api/grid` | GET | Full hex grid with resilience scores |
| `/api/top-risks` | GET | Top 10 highest-risk cells with reasons |
| `/api/stats` | GET | Summary stats (high/medium/low counts) |
| `/api/ops-copilot` | POST | Chat with Ops Copilot |
| `/api/confirm-action` | POST | Officer confirms/overrides a recommendation |
| `/api/citizen-copilot` | POST | Chat with Citizen Copilot |
| `/api/register` | POST | Register a vulnerable household |
| `/api/health` | GET | Health check |

Full interactive docs: `http://localhost:8000/docs`

---

## Stack

| Layer | Technology |
|---|---|
| Backend | FastAPI, Python 3.11+ |
| AI Agents | Google Gemini 2.0 Flash via `google-generativeai` |
| Hex Grid | H3 library (resolution 9, ~174m cells) |
| Scoring | pandas / cuDF-compatible scoring logic |
| Local DB | SQLite in-memory (swap `USE_BIGQUERY=true` for GCP) |
| Maps | Google Maps JS API (Leaflet/OSM fallback) |
| Frontend | Pure HTML + Vanilla CSS + Vanilla JS |

---

## Demo Scenario

The prototype simulates a **Bengaluru monsoon flood event** centred on the Bellandur lake / Outer Ring Road corridor — one of India's most well-documented urban flood zones. The synthetic data generator creates realistic:
- Water-level and rainfall sensor readings
- Infrastructure fragility scores (narrow lanes, old drainage in BTM/Koramangala vs. newer ORR corridors)
- Population vulnerability gradients (dense informal settlements vs. planned layouts)
- Citizen WhatsApp/SMS reports

---

## Roadmap

- Live integration with BBMP sensor network and IMD weather API
- WhatsApp Business API production approval
- Multi-city deployment (Chennai, Kolkata, Jakarta, Manila)
- Formal bias audit of vulnerability-scoring weights

---

## Responsible AI

- Vulnerability data is opt-in and used only to prioritise assistance, never to restrict access
- Every Ops Copilot recommendation cites the specific data driving it
- Human officers retain final authority over all dispatch decisions
- Accessibility registry data is access-restricted (not surfaced as raw personal data)

---

*Built with Google Antigravity at the APAC Gen AI Academy Hackathon.*
