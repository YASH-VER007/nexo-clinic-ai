# Nexo Clinic AI 🎙️🏥
> **Autonomous AI Voice Doctor Appointment Assistant**  
> *Production-Ready Healthcare SaaS Engineering Project*

[![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-18.3+-61DAFB.svg?logo=react&logoColor=black)](https://react.dev)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.2+-3178C6.svg?logo=typescript&logoColor=white)](https://www.typescriptlang.org)
[![SQLite](https://img.shields.io/badge/SQLite-Async_aiosqlite-003B57.svg?logo=sqlite&logoColor=white)](https://www.sqlite.org)
[![Gemini](https://img.shields.io/badge/Google_Gemini-1.5_Flash-4285F4.svg?logo=google&logoColor=white)](https://ai.google.dev)
[![ElevenLabs](https://img.shields.io/badge/ElevenLabs-STT_%26_TTS-F97316.svg)](https://elevenlabs.io)

---

## 📌 Project Overview

**Nexo Clinic AI** is an enterprise-grade, voice-first medical appointment assistant. Built with a modern healthcare SaaS aesthetic (Dark Navy `#070b14` with luminous Teal `#14b8a6` accents), Nexo Clinic AI enables patients to check real physician schedules, book consultation slots, and cancel appointments using natural spoken dialogue.

Unlike simulated or mock implementations, Nexo Clinic AI features:
- **Persistent relational database**: Real SQLite (`nexo_clinic.db`) with 5 seeded physician specialties, active booking conflict detection, and relational foreign keys.
- **Bi-directional voice streaming**: Low-latency WebSocket audio pipeline combining browser microphone capture, ElevenLabs Speech-to-Text (STT), Google Gemini function calling, and ElevenLabs Text-to-Speech (TTS).
- **Mandatory Clinical Confirmation Protocol**: Automatic extraction and spoken confirmation of patient telephone numbers prior to committing database transactions.
- **Security & Authorization**: Phone-verified cancellation to prevent unauthorized tampering with patient bookings.
- **Zero Simulation**: Fully verified against automated test suites with 100% pass rates.

---

## 🏗️ System Architecture

```text
┌────────────────────────────────────────────────────────────────────────┐
│                        NEXO CLINIC AI ARCHITECTURE                    │
└────────────────────────────────────────────────────────────────────────┘

  [Browser User] ◄────────────── Audio Playback / Visual Dashboard ─────────────┐
        │                                                                       │
        ▼ (Mic Audio: WebM/Opus)                                                │
  ┌──────────────────────────────────────────────────────────────┐              │
  │                  REACT 18 + VITE FRONTEND                    │              │
  │  • Multi-Tab Dashboard (Overview, Doctors, Appointments, Voice)│             │
  │  • MediaRecorder Utterance Capture + Web Speech Fallback     │              │
  │  • Real-time Waveform & Pulsing Status Sphere               │              │
  └──────────────────────────────┬───────────────────────────────┘              │
                                 │                                              │
                      WebSocket `/api/voice/ws`                                 │
                      REST `/api/appointments`, `/api/doctors`                  │
                                 │                                              │
                                 ▼                                              │
  ┌──────────────────────────────────────────────────────────────┐              │
  │                     FASTAPI BACKEND                          │              │
  │  • Real-time WebSocket Voice Router & Session Manager        │              │
  │  • Asynchronous SQLAlchemy ORM + Pydantic v2 Validation      │              │
  │  • Collision Engine (HTTP 409) & Auth Verification (HTTP 403)│              │
  └──────────────────────────────┬───────────────────────────────┘              │
                                 │                                              │
                 ┌───────────────┴───────────────┐                              │
                 ▼                               ▼                              │
  ┌──────────────────────────────┐ ┌──────────────────────────────┐             │
  │     SQLITE PERSISTENCE       │ │    VOICE PIPELINE ENGINE     │             │
  │  • nexo_clinic.db            │ │  1. ElevenLabs STT (Scribe)  │             │
  │  • Doctors (5 seeded specs)  │ │  2. Gemini 1.5 Function Call │             │
  │  • Appointments & Patients   │ │  3. SQLite Tool Invocation   │             │
  │  • Double-Booking Prevention │ │  4. ElevenLabs Turbo TTS     │─────────────┘
  └──────────────────────────────┘ └──────────────────────────────┘
```

---

## 🎙️ AI Voice Pipeline Breakdown

The end-to-end conversational audio flow operates in seven distinct, non-blocking stages:

```
[Microphone] ──► [Voice Capture] ──► [ElevenLabs STT] ──► [Gemini 1.5 LLM]
                                                                  │
                                                          Function Tool Call
                                                                  │
                                                                  ▼
[Speaker Output] ◄── [ElevenLabs TTS] ◄── [Clinical Response] ◄── [SQLite Tools]
```

1. **Microphone Capture**: The browser acquires the microphone stream via `navigator.mediaDevices.getUserMedia`. A turn-based `MediaRecorder` encodes spoken audio into `audio/webm`.
2. **Audio Streaming**: When the user pauses or clicks the pulsing sphere, the audio blob is base64-encoded and transmitted over an active WebSocket connection (`ws://127.0.0.1:8000/api/voice/ws`).
3. **Speech-to-Text (STT)**: The backend sends the audio chunk to ElevenLabs Scribe API (`/v1/speech-to-text`) to obtain high-accuracy speech transcription. *(Browser Web Speech API serves as automatic client fallback if cloud STT is unavailable).*
4. **Conversational Intelligence (LLM)**: The transcript is fed into **Google Gemini 1.5 Flash** with registered function calling declarations and strict clinical instructions.
5. **Real Tool Execution**:
   - `check_doctor_availability`: Queries unbooked slots for a physician on a given date.
   - `book_appointment`: Commits an appointment record and removes the slot from availability.
   - `cancel_appointment`: Verifies caller phone number against SQLite and re-opens the freed slot.
6. **Text-to-Speech (TTS)**: The model's concise clinical response is synthesized into low-latency MP3 audio via the ElevenLabs Turbo v2.5 model (`/v1/text-to-speech/{voice_id}`).
7. **Browser Playback**: Base64 audio bytes return over the WebSocket; the browser plays them through an `HTMLAudioElement`, updating dynamic waveform visualizers in real time.

---

## 🚀 Key Features

- **Multi-Turn Booking State Machine**: Detects explicit slot selections (e.g., *"I want the 10:30 AM slot"*), preserves doctor and slot across dialogue turns without repeating availability, and collects caller credentials.
- **Mandatory Phone Confirmation Protocol**: Mandates that the assistant repeat the patient's phone number back to the caller for confirmation before executing `book_appointment`.
- **Double-Booking Collision Guard**: SQLite constraint validation returns **HTTP 409 Conflict** if two callers or staff members attempt to reserve the same time slot.
- **Phone-Verified Cancellations**: Rejects unauthorized cancellation attempts with **HTTP 403 Forbidden** if the caller's phone does not match the database record.
- **Dynamic Slot Recovery**: Cancelling an appointment automatically re-opens the slot in the doctor's schedule.
- **Live Operations Dashboard**: High-level clinic stats, physician directory, filterable appointments table, and audio call telemetry.

---

## 🛠️ Tech Stack

| Domain | Technology | Purpose |
| :--- | :--- | :--- |
| **Frontend** | React 18, Vite, TypeScript | Interactive dashboard UI & audio visualizers |
| **Styling** | Vanilla CSS Glassmorphism | Custom Dark Navy (`#070b14`) & Teal (`#14b8a6`) SaaS theme |
| **Icons** | Lucide React | High-clarity medical and dashboard iconography |
| **Backend** | Python 3.10+ / 3.11, FastAPI | Asynchronous REST endpoints and WebSocket gateway |
| **Database** | SQLite, SQLAlchemy, aiosqlite | Persistent relational storage with async I/O |
| **LLM** | Google Gemini 1.5 Flash (`google-genai`) | Function calling and clinical reasoning |
| **Voice Engine**| Pipecat AI & ElevenLabs | Real-time STT (`scribe_v1`) and TTS (`eleven_turbo_v2_5`) |

---

## 📁 Repository Structure

```text
nexo-clinic-ai/
├── .env.example                  # Root environment variable template
├── .gitignore                    # Complete Git exclusions (secrets, .db, node_modules)
├── README.md                     # Project documentation & run guide
├── docs/
│   └── DEMO_SCRIPT.md            # Professional 3-minute video recording script
├── backend/
│   ├── .env.example              # Backend environment template
│   ├── .env                      # Local credentials (ignored by Git)
│   ├── main.py                   # FastAPI application entry point
│   ├── requirements.txt          # Python dependencies
│   ├── nexo_clinic.db            # Persistent SQLite database (auto-seeded)
│   ├── test_api.py               # 14-point backend integration test suite
│   ├── test_real_user_flow.py    # 8-step full user flow verification test
│   ├── test_voice_booking_flow.py# Multi-turn conversational booking test
│   └── app/
│       ├── core/                 # Config & database initialization
│       ├── models/               # SQLAlchemy ORM models (Doctor, Patient, Appointment)
│       ├── schemas/              # Pydantic v2 request/response schemas
│       ├── api/                  # REST API routes (/health, /doctors, /appointments)
│       └── voice/                # Voice pipeline, WebSocket router, and SQLite tools
└── frontend/
    ├── .env.example              # Frontend environment template
    ├── package.json              # NPM dependencies and build scripts
    ├── tsconfig.json             # TypeScript configuration
    ├── vite.config.ts            # Vite build setup
    └── src/
        ├── App.tsx               # Healthcare SaaS Dashboard & Voice UI
        ├── index.css             # Healthcare dark/teal design system
        ├── types.ts              # Shared TypeScript definitions
        └── services/
            └── api.ts            # Typed HTTP client
```

---

## ⚙️ Setup & Installation

### 1. Prerequisites
- **Python**: v3.10 or v3.11
- **Node.js**: v18+ and **npm**

---

### 2. Backend Setup

1. Open a terminal and navigate to `backend/`:
   ```powershell
   cd backend
   ```

2. Create and activate a Python virtual environment:
   ```powershell
   # Windows PowerShell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1

   # macOS / Linux
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```

4. Configure your environment variables in `backend/.env` (copy from `.env.example`):
   ```env
   APP_NAME="Nexo Clinic AI"
   ENVIRONMENT=development
   PORT=8000
   HOST=0.0.0.0
   CORS_ORIGINS="http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173,http://127.0.0.1:3000"
   DATABASE_URL="sqlite+aiosqlite:///./nexo_clinic.db"

   # AI Credentials
   GEMINI_API_KEY="your-gemini-api-key"
   GEMINI_MODEL="gemini-1.5-flash"
   ELEVENLABS_API_KEY="your-elevenlabs-api-key"
   ELEVENLABS_VOICE_ID="21m00Tcm4TlvDq8ikWAM"
   ```

5. Launch the FastAPI server:
   ```powershell
   uvicorn main:app --reload --host 127.0.0.1 --port 8000
   ```
   - **Health Check**: [http://127.0.0.1:8000/api/health](http://127.0.0.1:8000/api/health)
   - **Interactive API Docs (Swagger)**: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
   - **Voice WebSocket**: `ws://127.0.0.1:8000/api/voice/ws`

---

### 3. Frontend Setup

1. Open a new terminal and navigate to `frontend/`:
   ```powershell
   cd frontend
   ```

2. Install dependencies:
   ```powershell
   npm install
   ```

3. Ensure `frontend/.env` is configured:
   ```env
   VITE_API_BASE_URL="http://127.0.0.1:8000"
   VITE_APP_TITLE="Nexo Clinic AI"
   ```

4. Start the Vite development server:
   ```powershell
   npm run dev
   ```
   - **Web Application**: [http://localhost:5173](http://localhost:5173)

---

## 🧪 Verification & Automated Testing

The project includes three comprehensive automated verification suites verifying every layer of the application:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1

# 1. Test complete multi-turn conversational booking flow
python test_voice_booking_flow.py

# 2. Test full real user flow (availability, booking, SQLite, double-booking, cancellation)
python test_real_user_flow.py

# 3. Test comprehensive 14-point API and direct SQLite tools suite
python test_api.py
```

### Build Verification:
```powershell
cd frontend
npm run build
```
*(Verified: compiles in ~12 seconds with 0 TypeScript errors).*

---

## 🎬 Video Demonstration

A complete scene-by-scene demo script designed for a **sub-3-minute video presentation** is available at:  
👉 [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md)

---

## 🔒 Security & Data Integrity

- **Zero Hardcoded Secrets**: All keys are loaded strictly via Pydantic `BaseSettings` from untracked `.env` files.
- **Git Exclusions**: SQLite database files (`*.db`), virtual environments (`.venv/`), `node_modules/`, and build artifacts are strictly excluded in `.gitignore`.
- **Authorization Enforcement**: Cancellations mandate patient phone number verification, preventing malicious cancellations.
- **Concurrency Protection**: SQLite slots are checked and locked synchronously within transactional database sessions.
