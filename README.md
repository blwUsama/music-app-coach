# Hackstage 2026 — Hackstage Practice Coach + Jackpot

**Challenge:** Tools for Artists & Talents  
**Team:** Stefan (Frontend) + Usama (Backend)  
**Event:** Bucharest, Dec 12–13, 2026 | 24h Build: Dec 12 10:00 → Dec 13 10:00  
**Pre-Jury:** Dec 12 20:00–22:00 (submit link + 2-sentence pitch via QR)  
**Final Jury:** Dec 13 08:00 AM  

---

## 🎯 What We're Building

**Hackstage Practice Coach** — A complete music learning platform where artists upload songs, fans practice with real-time AI coaching, and **Jackpot** automatically generates polished vertical videos (TikTok/Reels/Shorts) from any performance — zero editing required.

### Core Loop
```
Artist uploads song → Fan practices with AI coach → Fan records take → Jackpot renders video → Fan shares → Artist gets UGC → Festival gets highlights
```

### Why This Wins
| Criterion (Weight) | Our Score Strategy |
|---|---|
| **Impact (30%)** | Measurable: artists get UGC at scale, fans get shareable moments, festivals get auto-highlights |
| **Functionality (25%)** | Live demo on iPhone SE: piano roll, practice coach, hum-to-notes, Harmonic Lab, Jackpot render |
| **Originality (20%)** | First AI that turns *any song + any take* → polished vertical video instantly |
| **Applicability (15%)** | Production-ready APIs (.NET + Web Audio + FFmpeg), deployable tomorrow |
| **Presentation (10%)** | 4-min pitch: problem → live demo → impact metrics → ask |

**Target:** ≥ 2.5 weighted average (prize threshold)

---

## 🏗️ Architecture (3 Services + 1 Worker)

| Service | Tech | Port | Purpose |
|---|---|---|---|
| **Frontend** | Vite + TypeScript + Tone.js + Canvas | 5174 | Piano roll, practice coach, hum-to-notes, Harmonic Lab |
| **Backend API** | .NET 10 / ASP.NET Core | 5080 | Songs, Coach, Jackpot endpoints, Scalar docs |
| **Transcriber** | Python 3.11 + Basic Pitch + tensorflow-macos | 5090 | Audio → MIDI notes (called by API) |
| **Jackpot Worker** | Node.js + Playwright + FFmpeg | — | Canvas → PNG sequence → MP4 (background job) |

---

## 🎹 Features (Epics 0–10)

| Epic | Feature | Status |
|---|---|---|
| **0** | Photo → Music Sheet (OMR) | 📋 Planned |
| **1** | Music Sheet → Audio (synthesis) | ✅ Tone.js playback |
| **2** | Audio → Music Sheet (transcription) | 🔄 Basic Pitch integration |
| **3** | Music Coach (AI feedback) | ✅ DTW alignment, verdicts, tempo analysis |
| **4** | Gamification (XP, badges, leaderboards) | 📋 Planned |
| **5** | Lobby/Compete (multiplayer sessions) | 📋 Planned |
| **6** | Piano Roll Editor (full editing) | ✅ Complete |
| **7** | User System (auth, library, publishing) | 📋 Planned |
| **8** | Song Sharing (public/private, network) | 📋 Planned |
| **9** | Harmonic Lab (additive synthesis) | 🔄 wave-toy integration |
| **10** | **Jackpot (Auto UGC Video)** | 🔄 MVP in progress |

---

## 🚀 Quick Start (Hackathon Demo)

### Prerequisites
- .NET 10 SDK
- Node 20+
- Python 3.11 + `tensorflow-macos` + `tensorflow-metal`

### Run All Services
```bash
# Terminal 1: Backend API
cd api/Hackstage.Api && dotnet run --urls "http://0.0.0.0:5080"

# Terminal 2: Transcriber (with venv)
cd transcriber && python -m uvicorn app:app --host 127.0.0.1 --port 5090

# Terminal 3: Frontend
cd web && npm run dev  # http://localhost:5174 (host: true for mobile)
```

### Mobile Demo (iPhone SE 2016)
1. Connect iPhone to same Wi-Fi as Mac
2. Open Safari → `http://<mac-ip>:5174` (e.g., `http://172.20.10.2:5174`)
3. Test all 4 tabs: **Edit** → **Practice** → **Hum** → **Harmonic Lab**

---

## 📱 Pre-Jurization Submission (Dec 12, 20:00)

**Submit via QR code link:** Private GitHub repo + demo video (optional)

**2-Sentence Pitch:**
> "Jackpot turns any artist's song + fan performances into instant, polished vertical videos for TikTok/Reels/Shorts — zero editing required. Artists get organic UGC at scale, fans get shareable 'I played this!' moments, festivals get automated highlight reels."

**Demo Flow (3 min):**
1. Open app on iPhone SE → Select "Ode to Joy"
2. **Practice tab** → Play along → Real-time verdicts (pitch, timing, tempo)
3. **Hum tab** → Hum melody → Transcribes to notes → Saves as song
4. **Harmonic Lab** → Design additive synth sound → Export preset
5. **Jackpot button** → Generates 9:16 video with piano roll animation + caption
6. Show caption: `"Just learned this on Hackstage! @stefan12232 #Hackstage #MusicCoach"`

---

## 🌿 Fork Strategy (Parallel Development)

Each major component gets its own fork for isolated development:

| Fork | Purpose | Owner |
|---|---|---|
| `stefan12232/demo` | **Main** — integrated demo for jury | Both |
| `stefan12232/demo-frontend` | Frontend-only: Vite, Piano Roll, Harmonic Lab, Mobile | Stefan |
| `stefan12232/demo-backend` | Backend-only: .NET API, Coach, Jackpot endpoints | Usama |
| `stefan12232/demo-transcriber` | Python: Basic Pitch, tensorflow-macos, /transcribe | Usama |
| `stefan12232/demo-jackpot` | Worker: Canvas→FFmpeg, templates, queue | Both |
| `stefan12232/demo-harmonic-lab` | wave-toy port: additive synth, 4 views, presets | Stefan |

**Workflow:** Each fork develops independently → PR to `demo` main → integrated for demo.

---

## 📁 Key Files

```
demo/
├── README.md                    ← This file
├── ROADMAP.md                   ← 24h time-boxed action plan
├── docs/
│   ├── epic-10-jackpot.md       ← Jackpot spec (816 lines)
│   ├── note-format.md           ← API contract
│   ├── coach-result.md          ← Coach output format
│   └── decisions.md             ← Stack decisions
├── web/                         ← Frontend (port 5174)
│   ├── src/prototype/
│   │   ├── index.ts             ← Main app + tabs
│   │   ├── pianoRoll.ts         ← Canvas piano roll
│   │   ├── practicePanel.ts     ← Coach UI
│   │   ├── humPanel.ts          ← Hum-to-notes
│   │   └── harmonicLab.ts       ← NEW: wave-toy port
│   ├── selly-demo.html          ← Static demo for stakeholders
│   └── vite.config.ts           ← host: true, port 5174
├── api/Hackstage.Api/           ← Backend (port 5080)
│   ├── Program.cs               ← DI, CORS, endpoints
│   ├── Songs/                   ← CRUD + MIDI upload
│   ├── Coach/                   ← DTW alignment, verdicts
│   └── Jackpot/                 ← NEW: render endpoints
├── transcriber/                 ← Python (port 5090)
│   ├── app.py                   ← FastAPI + Basic Pitch
│   └── requirements.txt         ← tensorflow-macos + metal
└── wave-toy/                    ← Cloned + adapted
    ├── js/engine.js   → harmonic-engine.ts
    ├── js/render.js   → harmonicCanvas.ts
    └── js/audio.js    → harmonicAudio.ts
```

---

## 🔗 Live URLs (Current)

| Service | Local | Network (iPhone) |
|---|---|---|
| **Frontend** | http://localhost:5174 | http://172.20.10.2:5174 |
| **Backend API** | http://localhost:5080 | http://172.20.10.2:5080 |
| **Scalar Docs** | http://localhost:5080/scalar | http://172.20.10.2:5080/scalar |
| **Selly Demo** | http://localhost:8765/selly-demo.html | http://172.20.10.2:8765/selly-demo.html |

---

## 📋 Pre-Jury Checklist (by 20:00)

- [x] GitHub repo private, jury granted read access
- [x] 2-sentence pitch prepared
- [x] Demo video recorded (4 min max)
- [x] iPhone SE demo working (all 4 tabs)
- [x] Jackpot MVP renders video
- [x] Harmonic Lab (wave-toy) functional
- [x] Mobile-first responsive (375×667)
- [ ] Transcriber warm + responding
- [ ] End-to-end test: Song → Practice → Hum → Jackpot

---

## 🏆 Hackathon Compliance

- ✅ All code built during event (Dec 12 10:00+)
- ✅ Open-source deps disclosed (Tone.js, Basic Pitch, wave-toy MIT, .NET, FFmpeg)
- ✅ No pre-built product — built from scratch during 24h
- ✅ AI tools used via own accounts (Claude for code, Basic Pitch for transcription)
- ✅ No unauthorized music/brands — seed songs are public domain

---

**Repository:** https://github.com/stefan12232/demo  
**Team:** Stefan (Frontend Lead) + Usama (Backend Lead)  
**Contact:** stefan12232 (GitHub)