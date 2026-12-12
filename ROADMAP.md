# HACKSTAGE 2026 — ROADMAP & ACTION PLAN

**Challenge:** Tools for Artists & Talents  
**Team:** Stefan (Frontend) + Usama (Backend)  
**Timeline:** Dec 12 10:00 → Dec 13 10:00 (24h)  
**Pre-jury:** Dec 12 20:00–22:00 (submit link + 2-sentence pitch)  
**Final Jury:** Dec 13 8:00 AM  
**Current:** Dec 12 16:10 — ~4h to pre-jury, ~16h to final

---

## 🎯 WINNING STRATEGY (per rules)

| Criterion | Weight | Our Angle |
|---|---|---|
| **Impact** (30%) | Demo shows artists getting UGC automatically → measurable fan growth |
| **Functionality** (25%) | Live demo on iPhone SE: piano roll, practice coach, hum-to-notes, Jackpot render |
| **Originality** (20%) | First AI that turns *any song + any take* → polished vertical video instantly |
| **Applicability** (15%) | Built on real APIs (.NET + Web Audio + FFmpeg), deployable tomorrow |
| **Presentation** (10%) | 4-min pitch: problem → live demo → impact metrics → ask |

**Target:** ≥ 2.5 weighted average (win threshold)

---

## 📦 CURRENT STATE (as of 16:10)

| Component | Status | URL |
|---|---|---|
| **Frontend (Vite + TS + Tone.js)** | ✅ Running | http://172.20.10.2:5174 |
| **Backend (.NET 8 API)** | ✅ Running | http://172.20.10.2:5080 |
| **Songs API** | ✅ 4 seed songs | `/songs`, `/songs/{id}`, `/songs/{id}/midi` |
| **Coach API** | ✅ `/coach`, `/coach/take` | Returns verdicts, tempo analysis, tips |
| **Piano Roll (Epic 6)** | ✅ Full editing | Edit / Practice / Hum tabs |
| **Epic 10 Spec** | ✅ Written | `docs/epic-10-jackpot.md` (816 lines) |
| **Selly Demo** | ✅ Live | http://172.20.10.2:8765/selly-demo.html |
| **GitHub Fork** | ✅ Pushed | https://github.com/stefan12232/music-app-coach |

**Missing (to build in next 4h):**
- Transcriber service (Python/Basic Pitch) — hum-to-notes needs this
- Jackpot render pipeline (Week 1 of Epic 10 plan)
- wave-toy integration (harmonic lab for artists)
- Mobile-first responsive polish

---

## 🗓️ TIME-BOXED ACTION PLAN (Next 4h → Pre-Jury)

### PHASE 1: 16:10–17:30 (80 min) — CORE COMPLETION
| Time | Task | Owner | Agent |
|---|---|---|---|
| 16:10–16:30 | Fix transcriber (Python) — use `tensorflow-macos` + `tensorflow-metal` | Usama (BE) | Agent 1 |
| 16:10–16:40 | Integrate wave-toy as "Harmonic Lab" tab in frontend | Stefan (FE) | Agent 2 |
| 16:30–17:00 | Mobile-first responsive polish (iPhone SE 375×667) | Stefan (FE) | Agent 3 |
| 16:40–17:10 | Jackpot MVP: Canvas → PNG sequence → FFmpeg CLI (Week 1 Epic 10) | Both | Agent 4 |
| 17:00–17:30 | End-to-end test: Song → Practice → Hum → Jackpot render | Both | All |

### PHASE 2: 17:30–19:00 (90 min) — DEMO PREP
| Time | Task | Owner | Agent |
|---|---|---|---|
| 17:30–18:00 | Record demo video (4 min max) showing full flow | Stefan | Agent 5 |
| 18:00–18:30 | Pre-jury submission materials (link + 2-sentence pitch) | Both | Agent 6 |
| 18:30–19:00 | Dry run pitch + Q&A prep | Both | — |

### PHASE 3: 19:00–20:00 — PRE-JURY SUBMISSION
- Submit at 20:00 sharp via QR code link
- 3 min demo + 2 min Q&A with jurors/mentors at table

### PHASE 4: 20:00–06:00 (overnight) — POLISH FOR FINAL JURY
| Time | Task | Owner |
|---|---|---|
| 20:00–22:00 | Jackpot API + queue (Week 2 Epic 10) | Usama |
| 22:00–02:00 | Templates: Artist React, Karaoke, Piano Roll | Stefan |
| 02:00–04:00 | Festival grid + gamification hooks | Both |
| 04:00–06:00 | Load test, observability, security | Both |
| 06:00–08:00 | Final demo video + presentation deck | Both |

### PHASE 5: 08:00 — FINAL SUBMISSION
- Push final code to GitHub (private repo, grant jury read access)
- Submit via same link

---

## 🤖 AGENT ASSIGNMENTS (Nested, Parallel)

### Agent 1: Transcriber Fix (Backend)
```bash
cd /Users/stefan5036/music-app-coach/transcriber
# Use tensorflow-macos + tensorflow-metal for Apple Silicon
# Install in venv, test /transcribe endpoint
```

### Agent 2: wave-toy Integration (Frontend)
```bash
# Clone wave-toy, embed as new "Harmonic Lab" tab
# Connect to Web Audio API, add preset sharing
```

### Agent 3: Mobile-First Polish (Frontend)
```bash
# Responsive breakpoints: 375px (iPhone SE), 768px, 1024px
# Touch-friendly piano roll, larger hit targets, safe areas
```

### Agent 4: Jackpot Render MVP (Full-Stack)
```bash
# canvas-render.ts (Playwright + Canvas 2D)
# FFmpeg encode PNG + audio → MP4
# CLI: node render.js --song ode-to-joy --take take-1 --out demo.mp4
```

### Agent 5: Demo Video Recording
```bash
# Screen record iPhone SE + Mac split screen
# 4 min max: Problem → Live Demo → Impact → Ask
```

### Agent 6: Pre-Jury Submission
```bash
# Prepare: GitHub link + 2-sentence pitch
# Pitch: "Jackpot turns any artist's song + fan takes into instant TikTok/Reels videos — zero editing. Artists get UGC, fans get shareable moments, festivals get highlight reels. Live demo on iPhone SE."
```

---

## 🔗 WAVE-TOY INTEGRATION PLAN

**Why:** Gorgeous additive synthesis playground — perfect for "Tools for Artists" challenge. Artists design sounds visually, export to their tracks.

**Integration:**
1. New tab: **"Harmonic Lab"** (between Hum + Edit)
2. Embed `toy.html` in iframe or port to React/Canvas
3. Connect partials → Tone.js synth → save as instrument preset
4. Deep-link sharing: `app/harmonic-lab#preset=organ-drawbars`
5. Export: JSON partials → backend → MIDI CC automation lanes

**Files to adapt from wave-toy:**
- `js/engine.js` → `harmonic-engine.ts` (partial model, presets, serialization)
- `js/render.js` → `HarmonicCanvas.tsx` (4 views: waveform, beats, spectrum, XY)
- `js/audio.js` → `HarmonicAudio.ts` (OscillatorNode bank, PeriodicWave, AnalyserNode)

---

## 📱 MOBILE-FIRST CHECKLIST (iPhone SE 2016: 375×667)

- [ ] Viewport: `<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">`
- [ ] Safe area insets: `env(safe-area-inset-*)` for home indicator
- [ ] Touch targets: ≥ 44×44px (piano keys, buttons, tabs)
- [ ] Piano roll: horizontal scroll + pinch zoom, not mouse hover
- [ ] Tab bar: fixed bottom, thumb-reachable
- [ ] Text: ≥ 16px base (prevents zoom on focus)
- [ ] Performance: 30fps on A9 chip (reduce canvas complexity)
- [ ] PWA: manifest + service worker for offline demo

---

## 🎬 PRE-JURY SUBMISSION (20:00 TODAY)

**Link to submit:** GitHub repo (private, grant jury read) + demo video (optional)

**2-Sentence Pitch:**
> "Jackpot turns any artist's song + fan performances into instant, polished vertical videos for TikTok/Reels/Shorts — zero editing required. Artists get organic UGC at scale, fans get shareable 'I played this!' moments, festivals get automated highlight reels."

**Demo Flow (3 min):**
1. Open app on iPhone SE → Select "Ode to Joy"
2. Tab: Practice → Play along → See real-time verdicts
3. Tab: Hum → Hum melody → Transcribes to notes → Saves as song
4. Tab: Harmonic Lab (wave-toy) → Design sound → Export preset
5. **Jackpot button** → Generates 9:16 video with piano roll animation + caption
6. Show caption: "Just learned this on Hackstage! @stefan12232 #Hackstage #MusicCoach"

---

## 🌙 OVERNIGHT PRIORITIES (Post Pre-Jury)

| Priority | Task | Why |
|---|---|---|
| **P0** | Jackpot API + BullMQ queue | Core differentiator, demo-able |
| **P0** | Template: Artist React | Most impressive for jurors |
| **P1** | Template: Karaoke (lyrics sync) | Shows applicability to real workflows |
| **P1** | Festival grid (3×3 fan wall) | Hits "Live & Festivals" challenge too |
| **P2** | Gamification: XP/badges on render | Retention hook |
| **P2** | wave-toy preset sharing via URL | Viral mechanic |
| **P3** | PWA + offline support | Polish |

---

## 📁 FILES TO CREATE/MODIFY

```
music-app-coach/
├── docs/
│   ├── epic-10-jackpot.md          ✅ Done (816 lines)
│   └── ROADMAP.md                  📝 This file
├── web/
│   ├── src/
│   │   ├── prototype/
│   │   │   ├── harmonicLab.ts      📝 New (wave-toy port)
│   │   │   ├── harmonicCanvas.ts   📝 New
│   │   │   ├── harmonicAudio.ts    📝 New
│   │   │   └── index.ts            📝 Add Harmonic Lab tab
│   │   ├── ui/
│   │   │   └── mobile.css          📝 New (responsive)
│   │   └── config.ts               ✅ API_URL = localhost:5080
│   ├── selly-demo.html             ✅ Done
│   ├── vite.config.ts              ✅ Port 5174
│   └── package.json                📝 Add @playwright/test, ffmpeg-static
├── api/
│   ├── Hackstage.Api/
│   │   ├── Jackpot/                📝 New folder
│   │   │   ├── JackpotEndpoints.cs
│   │   │   ├── JackpotService.cs
│   │   │   ├── JackpotModels.cs
│   │   │   └── RenderWorker.cs
│   │   └── Program.cs              📝 Register Jackpot
│   └── appsettings.json            ✅ CORS for 5174
├── transcriber/
│   ├── requirements.txt            📝 Fix tensorflow version
│   └── app.py                      ✅ Working
└── wave-toy/                       📝 Clone + adapt
    ├── js/engine.js → harmonic-engine.ts
    ├── js/render.js → harmonicCanvas.ts
    └── js/audio.js → harmonicAudio.ts
```

---

## ⏰ TIME CHECK

| Milestone | Target | Status |
|---|---|---|
| Transcriber fixed | 16:30 | 🔄 Agent 1 |
| wave-toy integrated | 16:40 | 🔄 Agent 2 |
| Mobile polish | 17:00 | 🔄 Agent 3 |
| Jackpot CLI render | 17:10 | 🔄 Agent 4 |
| E2E test | 17:30 | ⏳ |
| Demo video | 18:00 | ⏳ |
| Pre-jury submit | 20:00 | ⏳ |
| Final jury ready | 08:00 tomorrow | ⏳ |

---

**Next Action:** Launch all 6 agents in parallel. Monitor via nested task list. Report progress every 15 min.