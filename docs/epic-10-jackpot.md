# Epic 10 — Jackpot: Automated UGC for Artists

## 1. Overview & Vision

**Jackpot** is an automated user-generated content (UGC) pipeline that turns an artist's song, coaching data, and fan performances into polished, shareable video clips — zero editing skill required.

### The Problem
- Artists have songs and coaching data (Layer 5), fans have recordings, but nobody has time to edit videos
- Festival organizers need highlight reels but lack video production resources
- Fans want "I played this!" moments but hit the editing wall

### The Solution
A render pipeline that takes **song + coach result + fan take** → outputs a **branded, timed video** (MP4, H.264, 1080p/4K) ready for TikTok, Reels, Stories, YouTube Shorts.

### Core Loop
```
Artist uploads song → Fan records take → Coach grades it → Jackpot renders video → Fan shares → Artist gets UGC → Festival gets highlights
```

### Non-Goals
- Full video editor (timeline, cuts, transitions)
- Live streaming or real-time rendering
- Audio mixing/mastering (input audio is final)

---

## 2. User Stories

### 2.1 Artist (Creator)
| ID | Story | Acceptance |
|---|---|---|
| A-1 | As an artist, I want to generate a "react" video showing my song's piano roll lighting up with a fan's performance, so I can post it without editing. | Video renders in < 60 s; includes artist logo, song title, BPM, score summary. |
| A-2 | As an artist, I want a batch "fan wall" video grid (3×3 or 4×4) of top-scoring takes for a song. | One job, multiple inputs; outputs single MP4 grid. |
| A-3 | As an artist, I want to customize the visual template (colors, logo position, lower-third text). | Template picker with live preview; saves as preset. |
| A-4 | As an artist, I want to download the raw render (no watermark) for my own edits. | "Download source" button on completed job. |

### 2.2 Fan (Performer)
| ID | Story | Acceptance |
|---|---|---|
| F-1 | As a fan, after getting my coach result, I want one tap to generate my shareable clip. | "Create Video" button on coach result screen; shows progress; shares to camera roll / native share sheet. |
| F-2 | As a fan, I want the video to show my score, verdict badges (🎯 Perfect, 🔥 Streak), and the notes I hit/missed. | Badges animate in sync with piano roll; final score card at end. |
| F-3 | As a fan, I want to pick a 15 s / 30 s / 60 s cut for different platforms. | Duration selector before render; auto-crops to best-scoring segment. |
| F-4 | As a fan, I want to add my handle and the artist's handle as overlay text. | Two text fields; auto-@mentions on share. |

### 2.3 Festival Organizer (Curator)
| ID | Story | Acceptance |
|---|---|---|
| O-1 | As an organizer, I want a daily "best of" highlight reel from all festival song takes. | Scheduled job; pulls top N takes per song; renders grid + transitions. |
| O-2 | As an organizer, I want festival branding (logo, colors, date, stage name) baked into every render. | Festival preset applied by default; override per-song. |
| O-3 | As an organizer, I want to approve/reject clips before they go public. | Admin dashboard with queue; one-click approve + auto-publish to festival channel. |
| O-4 | As an organizer, I want per-artist breakdown videos for sponsor deliverables. | Filter by artist; batch export with naming convention `festival-artist-date.mp4`. |

---

## 3. Technical Architecture

### 3.1 High-Level Components

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              CLIENT (Web / Mobile)                          │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐    │
│  │ Coach Result │  │ Template     │  │ Duration     │  │ Submit Render│    │
│  │ Display      │  │ Picker       │  │ Selector     │  │ Job          │    │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘    │
└─────────┼─────────────────┼─────────────────┼─────────────────┼────────────┘
          │                 │                 │                 │
          ▼                 ▼                 ▼                 ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                              API GATEWAY (.NET Minimal API)                 │
│  POST /api/jackpot/render     GET /api/jackpot/status/{jobId}               │
│  GET  /api/jackpot/presets    GET  /api/jackpot/templates                   │
│  GET  /api/jackpot/preview    POST /api/jackpot/cancel/{jobId}              │
└─────────────────────────────────┬───────────────────────────────────────────┘
                                  │
                    ┌─────────────┴─────────────┐
                    ▼                           ▼
            ┌───────────────┐           ┌───────────────┐
            │  Job Queue    │           │  Asset Store  │
            │  (Redis +     │           │  (S3 / Blob   │
            │   BullMQ)     │           │   Storage)    │
            └───────┬───────┘           └───────┬───────┘
                    │                           │
        ┌───────────┼───────────┐               │
        ▼           ▼           ▼               ▼
┌───────────────┐ ┌───────────┐ ┌───────────┐ ┌───────────────┐
│ Worker:       │ │ Worker:   │ │ Worker:   │ │ Worker:       │
│ Canvas Render │ │ FFmpeg    │ │ Thumbnail │ │ Notification  │
│ (Node +       │ │ Encode    │ │ Gen       │ │ (Webhook/     │
│  Playwright)  │ │ (FFmpeg)  │ │ (Sharp)   │ │  SignalR)     │
└───────────────┘ └───────────┘ └───────────┘ └───────────────┘
```

### 3.2 Render Pipeline Stages

| Stage | Input | Output | Tool | Timeout |
|---|---|---|---|---|
| 1. **Validate** | Job request | Validated DTO | API | 500 ms |
| 2. **Assets** | Song MIDI, coach JSON, audio take | Local file paths | Asset Store | 2 s |
| 3. **Canvas** | Song notes, played notes, coach events, template | PNG frames (1920×1080 @ 30 fps) | Playwright + Canvas API | 15–45 s |
| 4. **Encode** | PNG frames + audio (WAV) | MP4 (H.264, CRF 18, preset slow) | FFmpeg | 10–30 s |
| 5. **Thumbnail** | Middle frame + metadata | WebP (320×180) | Sharp | 500 ms |
| 6. **Upload** | MP4 + WebP | Signed URLs | Asset Store | 2 s |
| 7. **Notify** | Job complete payload | Webhook / SignalR | API | 200 ms |

### 3.3 Canvas Rendering (Stage 3 Detail)

The canvas worker runs a headless Chromium page that draws:

1. **Background** — Solid color or gradient from template
2. **Piano Roll** — Scrolling note lanes (target notes dim, played notes bright)
3. **Playhead** — Moving line synced to audio time
4. **Verdict Overlays** — Animated badges at note positions (✓, ✗, ↑, ↓, 🎯)
5. **Score HUD** — Top-right: score, streak, accuracy (updates live)
6. **Lower Third** — Artist @handle, song title, fan @handle
7. **Watermark** — Bottom-right: festival/artist logo (optional)

**Performance targets:**
- 1920×1080 @ 30 fps = 30 frames/s × 30 s = 900 frames max
- Frame gen: ~12 ms/frame (Canvas 2D) → ~11 s raw
- Total stage budget: **< 30 s** for 30 s clip

### 3.4 Job Queue (BullMQ on Redis)

```typescript
// Job data shape
interface JackpotJobData {
  jobId: string;              // UUID v7
  songId: string;
  takeId: string;             // coach take ID
  templateId: string;         // preset key
  durationSec: 15 | 30 | 60;  // clip length
  startOffsetSec: number;     // where in take to start
  includeAudio: boolean;      // mix fan audio vs song audio
  branding: BrandingOverlay;  // logos, handles, colors
  priority: 'low' | 'normal' | 'high'; // festival = high
  webhookUrl?: string;        // completion callback
}
```

**Queue config:**
- `maxConcurrency: 3` per worker (CPU-bound FFmpeg)
- `attempts: 2` with exponential backoff
- `removeOnComplete: 1000`, `removeOnFail: 500`
- Stalled job detection: 5 min

### 3.5 Scaling Model

| Load | Workers | Redis | Storage | Est. Cost |
|---|---|---|---|---|
| Demo (10 jobs/hr) | 1 canvas + 1 ffmpeg | Single node | Local MinIO | $0 |
| Launch (100 jobs/hr) | 3 canvas + 3 ffmpeg | 3-node cluster | S3 + CloudFront | ~$200/mo |
| Festival (1000 jobs/hr) | 12 canvas + 12 ffmpeg | Redis Enterprise | S3 + CDN | ~$2,000/mo |

---

## 4. API Endpoints

All endpoints under `/api/jackpot`. Auth: Bearer token (artist/fan) or API key (festival).

### 4.1 POST /render — Submit a render job

**Request:**
```json
{
  "songId": "ode-to-joy",
  "takeId": "take-abc123",
  "templateId": "artist-react-v1",
  "durationSec": 30,
  "startOffsetSec": 12.5,
  "includeAudio": true,
  "branding": {
    "artistHandle": "@beethoven",
    "fanHandle": "@pianist42",
    "festivalSlug": null,
    "primaryColor": "#1DB954",
    "logoUrl": "https://cdn.example.com/logos/beethoven.png"
  },
  "priority": "normal",
  "webhookUrl": "https://app.example.com/webhooks/jackpot"
}
```

**Response (202 Accepted):**
```json
{
  "jobId": "0192f7a8-3c4d-7e8f-9a0b-c1d2e3f4a5b6",
  "status": "queued",
  "estimatedWaitSeconds": 15,
  "statusUrl": "/api/jackpot/status/0192f7a8-3c4d-7e8f-9a0b-c1d2e3f4a5b6",
  "cancelUrl": "/api/jackpot/cancel/0192f7a8-3c4d-7e8f-9a0b-c1d2e3f4a5b6"
}
```

### 4.2 GET /status/{jobId} — Poll job status

**Response (200):**
```json
{
  "jobId": "0192f7a8-3c4d-7e8f-9a0b-c1d2e3f4a5b6",
  "status": "rendering",          // queued | preparing | rendering | encoding | uploading | completed | failed | cancelled
  "progress": 0.42,               // 0–1
  "stage": "canvas-frames",       // current stage name
  "startedAt": "2026-12-12T14:30:00Z",
  "etaSeconds": 18,
  "result": null                  // populated when completed
}
```

**Completed result:**
```json
{
  "jobId": "0192f7a8-3c4d-7e8f-9a0b-c1d2e3f4a5b6",
  "status": "completed",
  "progress": 1.0,
  "stage": "done",
  "result": {
    "videoUrl": "https://cdn.example.com/jackpot/0192f7a8/render.mp4?sig=...",
    "thumbnailUrl": "https://cdn.example.com/jackpot/0192f7a8/thumb.webp?sig=...",
    "durationSec": 30,
    "resolution": "1920x1080",
    "fileSizeBytes": 4_200_000,
    "expiresAt": "2027-01-12T14:30:00Z"
  }
}
```

### 4.3 GET /presets — List available templates

**Response (200):**
```json
[
  {
    "id": "artist-react-v1",
    "name": "Artist React",
    "description": "Piano roll + score HUD + lower third",
    "thumbnailUrl": "https://cdn.example.com/templates/artist-react-v1.webp",
    "category": "artist",
    "supports": { "grid": false, "duration": [15, 30, 60] },
    "schema": { /* JSON Schema for branding overrides */ }
  },
  {
    "id": "fan-share-v1",
    "name": "Fan Share",
    "description": "Vertical 9:16, big badges, minimal chrome",
    "thumbnailUrl": "...",
    "category": "fan",
    "supports": { "grid": false, "duration": [15, 30] }
  },
  {
    "id": "festival-grid-v1",
    "name": "Festival Grid",
    "description": "3×3 or 4×4 grid of top takes",
    "thumbnailUrl": "...",
    "category": "festival",
    "supports": { "grid": true, "duration": [60, 120] }
  }
]
```

### 4.4 GET /templates/{templateId} — Get template definition (for custom builder)

**Response (200):**
```json
{
  "id": "artist-react-v1",
  "version": 1,
  "canvas": { "width": 1920, "height": 1080, "fps": 30, "bgColor": "#0d0d0d" },
  "layers": [
    { "type": "pianoRoll", "z": 10, "config": { "noteHeight": 8, "laneCount": 88, "scrollSpeed": "auto" } },
    { "type": "playhead", "z": 20, "config": { "color": "#1DB954", "width": 2 } },
    { "type": "verdictBadges", "z": 30, "config": { "animDurationMs": 400 } },
    { "type": "scoreHud", "z": 40, "config": { "position": "top-right", "showStreak": true } },
    { "type": "lowerThird", "z": 50, "config": { "artistHandle": "{{artistHandle}}", "fanHandle": "{{fanHandle}}", "songTitle": "{{songTitle}}" } },
    { "type": "watermark", "z": 60, "config": { "imageUrl": "{{logoUrl}}", "position": "bottom-right", "opacity": 0.6 } }
  ],
  "audio": { "mix": "fan", "normalize": true, "fadeInMs": 500, "fadeOutMs": 1000 }
}
```

### 4.5 GET /preview — Generate a low-res preview (for template picker)

**Request:** `GET /preview?templateId=artist-react-v1&songId=ode-to-joy&takeId=take-abc123&durationSec=10`

**Response (200):** `video/webm` (VP9, 480×270, 5 fps, 3 s) — streams immediately for instant feedback.

### 4.6 POST /cancel/{jobId} — Cancel a queued/running job

**Response (200):**
```json { "jobId": "...", "status": "cancelled", "refundedCredits": 1 } ```

### 4.7 GET /history — List user's recent jobs

**Query:** `?limit=20&offset=0&status=completed`

**Response (200):**
```json
{
  "items": [
    { "jobId": "...", "songId": "...", "templateId": "...", "status": "completed", "createdAt": "...", "thumbnailUrl": "..." }
  ],
  "total": 47
}
```

---

## 5. Data Models (C# Records)

### 5.1 Request DTOs

```csharp
// POST /api/jackpot/render
public record JackpotRenderRequest(
    string SongId,
    string TakeId,
    string TemplateId,
    int DurationSec,                    // 15 | 30 | 60 | 120
    double StartOffsetSec = 0,
    bool IncludeAudio = true,
    BrandingOverlay? Branding = null,
    JobPriority Priority = JobPriority.Normal,
    string? WebhookUrl = null
);

public record BrandingOverlay(
    string? ArtistHandle = null,
    string? FanHandle = null,
    string? FestivalSlug = null,
    string PrimaryColor = "#1DB954",
    string? LogoUrl = null,
    string? BackgroundImageUrl = null,
    string? CustomText = null
);

public enum JobPriority { Low = 0, Normal = 1, High = 2 }

// GET /api/jackpot/preview
public record JackpotPreviewRequest(
    string TemplateId,
    string SongId,
    string TakeId,
    int DurationSec = 10
);
```

### 5.2 Response DTOs

```csharp
// POST /render response
public record JackpotRenderResponse(
    string JobId,
    JobStatus Status,
    int EstimatedWaitSeconds,
    string StatusUrl,
    string CancelUrl
);

// GET /status/{jobId}
public record JackpotStatusResponse(
    string JobId,
    JobStatus Status,
    double Progress,              // 0–1
    string Stage,                 // current pipeline stage
    DateTimeOffset StartedAt,
    int? EtaSeconds,
    JackpotResult? Result
);

public enum JobStatus
{
    Queued,
    Preparing,        // downloading assets
    Rendering,        // canvas frames
    Encoding,         // ffmpeg
    Uploading,        // to object storage
    Completed,
    Failed,
    Cancelled
}

public record JackpotResult(
    string VideoUrl,
    string ThumbnailUrl,
    int DurationSec,
    string Resolution,            // "1920x1080"
    long FileSizeBytes,
    DateTimeOffset ExpiresAt
);

// GET /presets
public record JackpotPreset(
    string Id,
    string Name,
    string Description,
    string ThumbnailUrl,
    TemplateCategory Category,
    TemplateCapabilities Supports,
    JsonElement Schema            // branding override schema
);

public enum TemplateCategory { Artist, Fan, Festival }

public record TemplateCapabilities(
    bool Grid,
    int[] DurationOptions        // e.g., [15, 30, 60]
);

// GET /templates/{id}
public record JackpotTemplate(
    string Id,
    int Version,
    CanvasSpec Canvas,
    TemplateLayer[] Layers,
    AudioSpec Audio
);

public record CanvasSpec(int Width, int Height, int Fps, string BgColor);

public record TemplateLayer(
    string Type,                  // pianoRoll | playhead | verdictBadges | scoreHud | lowerThird | watermark | custom
    int Z,
    JsonElement Config            // layer-specific config
);

public record AudioSpec(
    AudioMix Mix,                 // fan | song | both
    bool Normalize,
    int FadeInMs,
    int FadeOutMs
);

public enum AudioMix { Fan, Song, Both }
```

### 5.3 Domain Events (for webhooks / SignalR)

```csharp
public record JackpotJobEvent(
    string JobId,
    JobEventType Type,
    DateTimeOffset Timestamp,
    JsonElement? Payload
);

public enum JobEventType
{
    Queued,
    Started,
    StageChanged,       // Payload: { stage, progress }
    Progress,           // Payload: { progress }
    Completed,          // Payload: JackpotResult
    Failed,             // Payload: { error, stage }
    Cancelled
}
```

---

## 6. Integration Matrix (Epics 0–8 × Epic 10)

| Epic | Feature | Jackpot Touchpoint | Direction |
|---|---|---|---|
| **Epic 0** | Project infra, CI/CD, health checks | Jackpot workers deployed as sidecars; shared Redis; health endpoint `/health/jackpot` | Jackpot → Infra |
| **Epic 1** | Song CRUD, MIDI storage | `songId` resolution; fetches MIDI for piano roll; reads tempo map for sync | Jackpot → Songs |
| **Epic 2** | Piano roll canvas (web) | Reuses **same canvas components** (note lanes, playhead) for server-side render | Shared code |
| **Epic 3** | Song editor, user library | Fan takes saved as user songs → appear in Jackpot history | Songs → Jackpot |
| **Epic 4** | Coach engine, gamification (XP, badges, streaks) | Coach result → verdict badges, score HUD, streak animation; **XP grant on render** | Coach → Jackpot |
| **Epic 5** | Festival mode, multi-artist, scheduling | Festival presets, grid template, admin approve queue, batch export | Festival → Jackpot |
| **Epic 6** | Social: follows, feed, shares | Jackpot video → feed item; auto-@mention; share sheet deep-link | Jackpot → Social |
| **Epic 7** | Notifications, webhooks, email | Job complete → push/email; webhook for festival CMS | Jackpot → Notifications |
| **Epic 8** | Analytics, dashboards | Render count, template popularity, share rate, completion funnel | Jackpot → Analytics |

### Shared Code Strategy (Epics 2 + 10)

```
/web/src/render/
  ├─ PianoRollCanvas.ts      # Shared: draws notes, playhead, lanes
  ├─ VerdictBadges.ts        # Shared: animated ✓/✗/🎯
  ├─ ScoreHUD.ts             # Shared: score, streak, accuracy
  ├─ LowerThird.ts           # Shared: handles, title
  ├─ TemplateEngine.ts       # Shared: layer composition, interpolation
  ├─ client/
  │    └─ PianoRollView.ts   # Web: interactive, mouse/keyboard
  └─ server/
       └─ RenderWorker.ts    # Node: headless, frame capture
```

---

## 7. Gamification Hooks (Epic 4 × Epic 10)

| Trigger | Reward | Implementation |
|---|---|---|
| **First render** | +50 XP, "Director" badge | Coach result → Jackpot render → `POST /gamification/grant` |
| **Share to feed** | +25 XP, "Promoter" badge | Feed post with `jackpot_video` type → grant |
| **Artist reacts (likes/comments)** | Fan +10 XP, Artist +5 XP | Social webhook → grant |
| **Festival highlight reel inclusion** | +100 XP, "Main Stage" badge | Festival admin approve → grant |
| **Streak: 7 daily renders** | +200 XP, "Content Machine" | Daily job check → grant |
| **Template explorer: try 5 presets** | +30 XP, "Stylist" badge | Preview endpoint hits → grant |

**XP Grant API (internal):**
```csharp
POST /internal/gamification/grant
{
  "userId": "fan-123",
  "source": "jackpot_render",
  "amount": 50,
  "metadata": { "jobId": "...", "templateId": "artist-react-v1" }
}
```

**Badge Definitions (extend Epic 4):**
```json
{
  "id": "director",
  "name": "Director",
  "description": "Created your first Jackpot video",
  "icon": "🎬",
  "category": "creation",
  "trigger": { "type": "jackpot_render_count", "count": 1 }
}
```

---

## 8. Festival / Artist Tie-ins (Epic 5 × Epic 10)

### 8.1 Festival Preset System
```json
{
  "festivalSlug": "summerfest-2026",
  "presets": {
    "daily-highlight": {
      "baseTemplate": "festival-grid-v1",
      "overrides": {
        "branding": {
          "primaryColor": "#FF6B35",
          "logoUrl": "https://cdn/summerfest/logo.png",
          "customText": "SummerFest 2026 • Day {{day}}"
        },
        "grid": { "rows": 3, "cols": 3, "gap": 12 }
      },
      "schedule": "0 2 * * *",          // 2 AM daily
      "sourceQuery": {                  // auto-select takes
        "festivalSlug": "summerfest-2026",
        "dateRange": "last_24h",
        "minScore": 70,
        "maxPerSong": 3,
        "sort": "score_desc"
      }
    },
    "artist-spotlight": {
      "baseTemplate": "artist-react-v1",
      "overrides": {
        "branding": { "festivalSlug": "summerfest-2026" }
      },
      "trigger": "manual",              // artist/manager triggers
      "batch": true                     // one job per artist
    }
  }
}
```

### 8.2 Festival Admin Dashboard (Epic 5 UI + Jackpot)

| View | Data | Actions |
|---|---|---|
| **Render Queue** | Pending/running/failed jobs, filter by artist/song | Retry, cancel, prioritize |
| **Approve Queue** | Completed renders with `status: "pending_approval"` | Approve → publish to festival feed; Reject → notify fan |
| **Preset Manager** | CRUD festival presets, live preview | Save, duplicate, set active |
| **Export** | Date range, artist filter | Generate ZIP with naming: `summerfest_artist_song_fan.mp4` |

### 8.3 Artist Portal Integration
- Artist sees "Fan Videos" tab on song page (Epic 3)
- One-click "React" button → opens Jackpot with `templateId: "artist-react-v1"` pre-filled
- Artist's reacts appear on fan's video (Epic 6 feed)
- Bulk "Thank you" video: select 10+ fan takes → grid render → artist posts

---

## 9. Roadmap — 80 Commits Breakdown

### Phase 0: Foundation (Commits 1–12)
| # | Commit | Scope |
|---|---|---|
| 1 | `feat(jackpot): add job queue infra (BullMQ + Redis)` | Queue, types, health check |
| 2 | `feat(jackpot): asset store abstraction (S3/MinIO)` | Upload, download, signed URLs |
| 3 | `feat(jackpot): API skeleton — render, status, cancel` | Minimal endpoints, validation |
| 4 | `feat(jackpot): C# DTOs + OpenAPI annotations` | Request/response records |
| 5 | `feat(jackpot): job domain model + EF Core migration` | JobEntity, status enum, indexes |
| 6 | `feat(jackpot): worker base class + DI setup` | Generic `IJobWorker<T>` |
| 7 | `feat(jackpot): canvas worker — Playwright launch pool` | Browser pool, page reuse, cleanup |
| 8 | `feat(jackpot): FFmpeg worker — encode pipeline` | Frames + audio → MP4, progress events |
| 9 | `feat(jackpot): thumbnail worker — Sharp` | Middle frame → WebP |
| 10 | `feat(jackpot): notification worker — SignalR + webhook` | Completion push |
| 11 | `feat(jackpot): integration test — happy path render` | End-to-end with test song |
| 12 | `chore(jackpot): CI pipeline — lint, test, build docker` | GitHub Actions |

### Phase 1: Canvas Rendering (Commits 13–28)
| # | Commit | Scope |
|---|---|---|
| 13 | `feat(render): shared PianoRollCanvas component` | Port from Epic 2, headless-compatible |
| 14 | `feat(render): VerdictBadges component` | Animated ✓/✗/octave/close/🎯 |
| 15 | `feat(render): ScoreHUD component` | Score, streak, accuracy live |
| 16 | `feat(render): LowerThird component` | Handles, song title, interpolated |
| 17 | `feat(render): Watermark component` | Logo, position, opacity |
| 18 | `feat(render): TemplateEngine — layer composition` | Z-order, config interpolation |
| 19 | `feat(render): artist-react-v1 template definition` | JSON + schema |
| 20 | `feat(render): fan-share-v1 template (9:16)` | Vertical, big badges |
| 21 | `feat(render): canvas worker — frame capture loop` | `page.screenshot()` per frame |
| 22 | `feat(render): audio sync — playhead follows time` | `requestAnimationFrame` + audio context |
| 23 | `feat(render): verdict animation timeline` | Badges appear at note times |
| 24 | `feat(render): progress reporting to job queue` | Stage: preparing → rendering |
| 25 | `perf(render): frame gen < 12 ms` | OffscreenCanvas, reuse contexts |
| 26 | `test(render): visual regression (pixelmatch)` | Golden frames per template |
| 27 | `fix(render): memory leak in browser pool` | Page recycle every 50 jobs |
| 28 | `doc(render): template authoring guide` | Markdown for designers |

### Phase 2: Presets & Preview (Commits 29–40)
| # | Commit | Scope |
|---|---|---|
| 29 | `feat(presets): preset registry + JSON Schema validation` | Load from disk/db |
| 30 | `feat(presets): GET /presets + /templates/{id}` | Endpoints |
| 31 | `feat(preview): low-res preview endpoint` | 480p VP9, 5 fps, streams |
| 32 | `feat(preview): template picker UI (web)` | Grid, live preview on hover |
| 33 | `feat(branding): schema-driven branding overrides` | JSON Schema → form |
| 34 | `feat(grid): festival-grid-v1 template` | 3×3/4×4, take thumbnails |
| 35 | `feat(grid): auto-select top takes query` | Score, date, per-song limit |
| 36 | `feat(schedule): BullMQ repeatable jobs` | Cron for daily highlights |
| 37 | `feat(admin): festival preset CRUD UI` | Modal editor, live preview |
| 38 | `feat(webhook): signed payload + retry` | HMAC, exponential backoff |
| 39 | `test(presets): contract test all templates` | Render each, verify output |
| 40 | `perf(preview): cache preview frames 5 min` | Redis key: `preview:{hash}` |

### Phase 3: Festival & Artist Features (Commits 41–56)
| # | Commit | Scope |
|---|---|---|
| 41 | `feat(festival): festival slug on job + branding` | Multi-tenant isolation |
| 42 | `feat(festival): approve queue API + UI` | Pending → approved/rejected |
| 43 | `feat(festival): batch artist spotlight job` | One job per artist, parallel |
| 44 | `feat(festival): export ZIP with naming convention` | Streaming zip, large files |
| 45 | `feat(artist): "React" button on song page` | Pre-fills template, take picker |
| 46 | `feat(artist): bulk thank-you video builder` | Multi-select → grid render |
| 47 | `feat(social): Jackpot video feed item type` | Epic 6 integration |
| 48 | `feat(social): auto-@mention on share` | Parse handles, link profiles |
| 49 | `feat(gamification): XP grants for render/share` | Epic 4 integration |
| 50 | `feat(gamification): Jackpot-specific badges` | Director, Promoter, Main Stage |
| 51 | `feat(analytics): render funnel events` | Started, completed, failed, shared |
| 52 | `feat(analytics): template popularity dashboard` | Epic 8 integration |
| 53 | `fix(festival): timezone handling in cron` | Festival local time |
| 54 | `fix(festival): approve queue race condition` | Optimistic locking |
| 55 | `perf(festival): batch job fan-out < 100 artists` | Chunked enqueue |
| 56 | `doc(festival): organizer runbook` | Preset setup, approve flow |

### Phase 4: Polish & Scale (Commits 57–80)
| # | Commit | Scope |
|---|---|---|
| 57 | `feat: custom template builder UI (drag-drop layers)` | Power users |
| 58 | `feat: 4K render option (3840×2160)` | Pro tier |
| 59 | `feat: H.265/HEVC encode option` | Smaller files |
| 60 | `feat: background music bed (royalty-free)` | Festival ambience |
| 61 | `feat: caption/subtitle burn-in (coach tips)` | Accessibility |
| 62 | `perf: GPU-accelerated FFmpeg (NVENC/VAAPI)` | 3× faster encode |
| 63 | `perf: canvas worker — WebGL renderer option` | 60 fps, effects |
| 64 | `scale: Kubernetes HPA for workers` | Queue depth → replicas |
| 65 | `scale: Redis Cluster for job queue` | HA, sharding |
| 66 | `scale: CDN signed URLs + edge cache` | Global delivery |
| 67 | `obs: structured logging (Serilog + OpenTelemetry)` | Traces, metrics |
| 68 | `obs: render duration histogram + SLO alert` | P95 < 60 s |
| 69 | `obs: dead letter queue for failed jobs` | Manual retry UI |
| 70 | `security: rate limit render endpoint` | 10/min/user, 100/min/festival |
| 71 | `security: validate template JSON (no code exec)` | Schema only |
| 72 | `security: signed asset URLs expire 24h` | No permanent links |
| 73 | `test: chaos — kill worker mid-render` | Job recovery |
| 74 | `test: load — 100 concurrent renders` | Queue stability |
| 75 | `fix: audio drift on long renders (>60s)` | Re-sync playhead |
| 76 | `fix: font loading in headless Chrome` | Preload fonts |
| 77 | `fix: transparent background option` | WebM alpha |
| 78 | `doc: API reference (Scalar/OpenAPI)` | Auto-generated |
| 79 | `doc: troubleshooting guide` | Common errors, fixes |
| 80 | `chore: release v1.0.0 — tag, changelog, deploy` | 🎉 |

---

## 10. Quick-Start Implementation Plan (What to Build First)

### Week 1: Minimal Viable Render (2 developers)
**Goal:** Song + take → 30 s MP4, no templates, no queue — just a script.

| Day | Task | Owner |
|---|---|---|
| 1 | Scaffold Node worker: `canvas-render.ts` using Playwright + shared `PianoRollCanvas` | FE |
| 2 | Draw static piano roll frame (target notes only) | FE |
| 3 | Animate playhead + played notes over time | FE |
| 4 | Capture 900 frames → PNG sequence | FE |
| 5 | FFmpeg encode PNG + audio → MP4 | BE |
| 6 | End-to-end test with `ode-to-joy` + coach take | Both |
| 7 | **Demo:** `node render.js --song ode-to-joy --take take-1 --out demo.mp4` | Both |

**Deliverable:** `render.js` CLI that works locally. No API, no queue.

### Week 2: API + Queue (2 developers)
| Day | Task | Owner |
|---|---|---|
| 1–2 | .NET Minimal API: `POST /render`, `GET /status`, job entity, Redis/BullMQ | BE |
| 3–4 | Worker host: generic `IHostedService` polling queue, runs `render.js` as child process | BE |
| 5 | Asset store: MinIO local, signed URLs for input/output | BE |
| 6 | Integration test: API → queue → worker → MP4 → URL | Both |
| 7 | **Demo:** `curl -X POST /api/jackpot/render ...` → poll → download MP4 | Both |

### Week 3: Templates + Presets (1 FE + 1 BE)
| Day | Task | Owner |
|---|---|---|
| 1–2 | `TemplateEngine` + `artist-react-v1` JSON definition | FE |
| 3 | Branding interpolation (`{{artistHandle}}`) | FE |
| 4 | `GET /presets`, `GET /templates/{id}` | BE |
| 5 | Preview endpoint (low-res VP9 stream) | BE |
| 6 | Template picker UI in coach result screen | FE |
| 7 | **Demo:** Pick template → preview → render → share | Both |

### Week 4: Festival + Gamification (1 FE + 1 BE)
| Day | Task | Owner |
|---|---|---|
| 1 | Festival preset: `festival-grid-v1` + cron job | BE |
| 2 | Approve queue API + minimal admin UI | BE/FE |
| 3 | XP grant webhook on render complete | BE |
| 4 | Badge definitions + feed item type | BE |
| 5 | Artist "React" button + bulk thank-you | FE |
| 6 | End-to-end festival dry run | Both |
| 7 | **Demo:** Festival daily highlight + artist react | Both |

### Week 5: Polish + Launch Prep
| Day | Task | Owner |
|---|---|---|
| 1–2 | Load test, fix bottlenecks | Both |
| 3 | Observability: logs, metrics, alerts | BE |
| 4 | Security: rate limits, signed URLs | BE |
| 5 | Docs: API reference, runbooks | Both |
| 6 | Staging deploy + UAT | Both |
| 7 | **Launch** 🚀 | Both |

---

## Appendix A: FFmpeg Command Reference

```bash
# Encode PNG sequence + audio → MP4 (production)
ffmpeg -y \
  -framerate 30 -i frames/frame_%05d.png \
  -i audio.wav \
  -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p \
  -c:a aac -b:a 128k \
  -movflags +faststart \
  -shortest \
  output.mp4

# Low-res preview (VP9, 5 fps, 480p)
ffmpeg -y \
  -framerate 5 -i frames/frame_%05d.png \
  -i audio.wav \
  -vf "scale=480:270" \
  -c:v libvpx-vp9 -b:v 500k -deadline realtime -cpu-used 8 \
  -c:a libopus -b:a 64k \
  -shortest \
  preview.webm

# 4K HEVC (optional)
ffmpeg -y \
  -framerate 30 -i frames/frame_%05d.png \
  -i audio.wav \
  -c:v libx265 -preset medium -crf 22 -pix_fmt yuv420p10le \
  -c:a aac -b:a 192k \
  -tag:v hvc1 \
  -movflags +faststart \
  output_4k.mp4
```

---

## Appendix B: Canvas Frame Budget

| Operation | Target | Notes |
|---|---|---|
| Clear + background | 0.5 ms | `fillRect` |
| Piano roll (88 lanes × 30 visible notes) | 4 ms | Batch `fillRect` per lane |
| Playhead line | 0.2 ms | Single `strokeRect` |
| Verdict badges (≤20 visible) | 3 ms | Sprite sheet, `drawImage` |
| Score HUD text | 1 ms | `fillText`, cached font |
| Lower third | 1 ms | 2 `fillText` + bg rect |
| Watermark | 0.5 ms | `drawImage` |
| **Total/frame** | **~10 ms** | **30 fps = 33 ms budget** |

---

## Appendix C: Template JSON Schema (branding overrides)

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "type": "object",
  "properties": {
    "artistHandle": { "type": "string", "pattern": "^@?[a-zA-Z0-9_]{1,30}$" },
    "fanHandle": { "type": "string", "pattern": "^@?[a-zA-Z0-9_]{1,30}$" },
    "festivalSlug": { "type": "string", "maxLength": 50 },
    "primaryColor": { "type": "string", "pattern": "^#[0-9a-fA-F]{6}$" },
    "logoUrl": { "type": "string", "format": "uri" },
    "backgroundImageUrl": { "type": "string", "format": "uri" },
    "customText": { "type": "string", "maxLength": 100 }
  },
  "additionalProperties": false
}
```

---

*End of Epic 10 Specification — Jackpot: Automated UGC for Artists*