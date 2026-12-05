# Trackora

Pothole detection for city roads: record a short rear-camera clip on your phone, analyze it with the API, and track the resulting reports on a dashboard.

```
┌──────────────┐   POST /api/v1/potholes/detect   ┌──────────────┐
│ mobile       │ ───────────────────────────────► │ backend      │
│ Expo / RN    │ ◄──── detection + report id ──── │ FastAPI      │
└──────────────┘                                  │ OpenCV       │
                                                  └──────┬───────┘
┌──────────────┐   GET /api/v1/reports                    │ psycopg
│ frontend     │ ◄────────────────────────────────────────┤
│ Vite + React │   GET /media/<file>.jpg                  ▼
└──────────────┘                                  ┌──────────────┐
                                                  │ PostgreSQL   │
                                                  │ Docker :5433 │
                                                  └──────────────┘
```

The phone uploads a clip, the backend analyzes it, stores a report and a thumbnail in PostgreSQL, and the dashboard polls the API every 10 seconds.

## Components

| Directory  | Stack                                        | Port | Role |
|------------|----------------------------------------------|------|------|
| `mobile/`  | Expo SDK 58, React Native 0.88, `expo-camera` | 8081 | Records and uploads a 10-second clip |
| `backend/` | FastAPI, OpenCV, `psycopg`                    | 8001 | Detection, persistence, thumbnails |
| `frontend/`| Vite 8, React 19                              | 5173 | Report dashboard |
| `compose.yaml` | PostgreSQL 17                            | 5433 | Shared report storage |

## Prerequisites

- **Node.js 22+** and npm
- **Python 3.13** with the existing `backend/.venv`
- **Docker Desktop** (running) for PostgreSQL
- **Expo Go** on a physical Android/iOS device
- Phone and computer on the **same Wi-Fi network**

## Quick start

Run from the repository root in PowerShell.

### 1. Database

```powershell
docker compose up -d db
docker compose ps          # wait for "healthy"
```

Postgres is published on **5433**, not 5432, because a native PostgreSQL service may already own 5432 on this machine.

### 2. Backend

```powershell
cd backend
if (-not (Test-Path .venv)) { python -m venv .venv }
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8001
```

`--host 0.0.0.0` is required so the phone can reach the API. The `reports` table is created automatically on startup. Interactive docs: <http://127.0.0.1:8001/docs>.

The API deliberately listens on **8001**, not 8000: local OpenAI-compatible runtimes such as vLLM default to 8000, and coding tools (for example OpenCode) periodically probe `http://127.0.0.1:8000/v1/models` for one. Keeping the API off 8000 avoids those stray 404s in the backend log.

### 3. Frontend

In a new terminal:

```powershell
cd frontend
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
npm install
npm run dev
```

Open <http://localhost:5173>. The backend allows this origin via CORS. The dashboard starts empty and updates every 10 seconds.

### 4. Mobile

In a new terminal:

```powershell
cd mobile
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
npm install
npx.cmd expo start -c
```

Set `EXPO_PUBLIC_API_BASE_URL` in `mobile/.env` to your computer's LAN IP, for example:

```
EXPO_PUBLIC_API_BASE_URL=http://192.168.1.20:8001
```

Find the IP with:

```powershell
(Get-NetIPAddress -AddressFamily IPv4 |
  Where-Object { $_.InterfaceAlias -eq 'Wi-Fi' }).IPAddress
```

Scan the QR code in Expo Go, grant camera permission, and record a clip. After it uploads, the report appears in the dashboard on the next poll.

## Configuration

### Backend: `backend/.env`

```dotenv
DATABASE_URL=postgresql://trackora:trackora@127.0.0.1:5433/trackora
POTHOLE_MODEL_PATH=models/pothole.onnx
POTHOLE_CONFIDENCE=0.35
POTHOLE_NMS_IOU=0.45
POTHOLE_INPUT_SIZE=640
POTHOLE_SAMPLE_FPS=4
POTHOLE_MIN_TRACK_HITS=3
POTHOLE_TRACK_MAX_GAP=3
POTHOLE_THREADS=1
```

Use port `5432` instead of `5433` for a native PostgreSQL installation:

```dotenv
DATABASE_URL=postgresql://trackora:trackora@127.0.0.1:5432/trackora
```

### Frontend: `frontend/.env`

```dotenv
VITE_API_BASE_URL=http://localhost:8001
```

### Mobile: `mobile/.env`

```dotenv
EXPO_PUBLIC_API_BASE_URL=http://192.168.1.20:8001
```

All three `.env` files are gitignored; the committed `.env.example` files are the templates. Use `127.0.0.1` for the backend connection string to avoid Windows resolving `localhost` to IPv6 while Docker publishes IPv4.

## API

| Method | Path | Description |
|--------|------|-------------|
| `GET`  | `/health` | Readiness probe |
| `POST` | `/api/v1/potholes/detect` | Multipart upload: `video` (required), `latitude`/`longitude` (optional). Saves a report only when at least one pothole track is confirmed |
| `GET`  | `/api/v1/reports?limit=50` | Newest saved reports first |
| `GET`  | `/media/<file>.jpg` | Best confirmed-detection frame for a saved report |

Example upload:

```powershell
curl.exe -X POST "http://127.0.0.1:8001/api/v1/potholes/detect" `
  -F "video=@road-clip.mp4" `
  -F "latitude=12.9719" -F "longitude=77.6412"
```

Accepted formats: MP4, MOV, AVI, WebM, up to 100 MB and 10 seconds. Longer clips return HTTP 422.

A clip with zero confirmed pothole tracks is analyzed but not stored. The response has `report_created: false`, `id: null`, `potholes_detected: 0`, and no thumbnail, so the dashboard does not gain an empty report.

## Data model

`reports` stores one row per analyzed clip that has at least one confirmed pothole track:

- `id`, `created_at`
- `latitude`, `longitude` (nullable when the app has no location permission or GPS fix)
- `duration_seconds`, `frames_analyzed`, `potholes_detected`, `max_confidence`
- `severity` (`Low` / `Medium` / `High`)
- `detections` (`JSONB` — timestamp, confidence, bounding box)
- `thumbnail_url`, `evidence_timestamp` (seconds), `detector` (model filename and SHA256)

New-report severity uses confirmed tracks and confidence as described below. Historical severity values remain unchanged.

## Verification

```powershell
docker compose ps
curl.exe http://127.0.0.1:8001/health
curl.exe http://127.0.0.1:8001/api/v1/reports

cd frontend; npm run build; npm run lint
cd ..\mobile; npx.cmd tsc --noEmit; npx.cmd expo-doctor
```

Expected: DB `healthy`, health `200`, reports list updates after an upload, frontend build/lint pass, mobile typecheck and doctor pass.

## Project structure

```
trackora/
├── compose.yaml           # PostgreSQL 17 (host port 5433)
├── backend/
│   ├── app/
│   │   ├── main.py        # API, detection pipeline, persistence
│   │   ├── detector.py    # ONNX inference and postprocessing
│   │   └── store.py       # psycopg queries
│   ├── data/thumbnails/   # generated, gitignored
│   └── .env.example
├── frontend/
│   └── src/
│       ├── App.tsx        # dashboard, polling
│       └── api.ts         # typed API client
└── mobile/
    ├── App.tsx            # camera, upload, result
    └── .env.example
```

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `psycopg` connection refused | Start Docker Desktop, then `docker compose up -d db`; wait for `healthy` |
| Port 8001 requests hang or `address already in use` | A stale server owns the port. Check with `Get-NetTCPConnection -LocalPort 8001 -State Listen` and stop that PID |
| Dashboard shows "could not reach the backend" | Backend is not running, or it is not on port 8001 |
| CORS error in the browser | Serve the frontend on `http://localhost:5173` (allowed origin) or update `allow_origins` in `backend/app/main.py` |
| Phone cannot reach the API | Same Wi-Fi, backend bound to `0.0.0.0`, Windows Firewall allows Python on 8001 and Node on 8081, and `EXPO_PUBLIC_API_BASE_URL` uses the LAN IP — never `localhost` |
| Expo Go says the project is incompatible | Update Expo Go; this project targets SDK 58 |
| Metro cannot resolve a module after changing dependencies | `npx.cmd expo start -c` |
| Dashboard stays empty | No reports yet. Record a clip from the phone, or POST a sample with `curl.exe` |
| Reset the database | `docker compose down -v` (deletes the volume), then `docker compose up -d db` |

## Current limitations

- The pretrained ONNX baseline has not been evaluated on labeled local roads. Confidence is not accuracy.
- One evidence frame is stored per clip; the video itself is discarded.
- Location is best-effort: if permission is denied or no GPS fix is available, the report is saved without coordinates and shows `Location not captured`.
- No authentication, report status updates, or real map tiles.
- Schema creation and additive evidence migrations are idempotent; older reports retain their original counts.

## Trained detector and unique counting

The backend uses the supplied ONNX checkpoint with CPU inference, letterboxing,
confidence filtering and NMS. It samples at 4 fps, matches boxes using IoU and
centroid distance, and counts each track once after three sampled-frame hits.
Only confirmed tracks contribute boxes, peak confidence and severity to reports.
IDs are local to a clip; occlusion, camera motion and revisiting a pothole can
still split or merge tracks. Counts are estimates, not guaranteed physical identities.

Severity is an uncalibrated triage rule: zero confirmed tracks is Low; three or
more with peak confidence >= 0.65 is High; other positive counts are Medium.
It does not measure pothole depth. Evidence is the frame with the largest sum
of confirmed detection scores, with earliest-frame tie breaking. Overlay boxes
are shown only at its timestamp. Legacy null timestamps fall back to t=0 and
legacy counts are explicitly identified in report details.

Settings and defaults are in `backend/.env.example`: `POTHOLE_MODEL_PATH`,
`POTHOLE_CONFIDENCE` (0.35), `POTHOLE_NMS_IOU` (0.45),
`POTHOLE_INPUT_SIZE` (640), `POTHOLE_SAMPLE_FPS` (4),
`POTHOLE_MIN_TRACK_HITS` (3), `POTHOLE_TRACK_MAX_GAP` (3 missed samples),
and `POTHOLE_THREADS` (1). Restart after changing them. Run one backend worker
without reload on the constrained machine. Concurrent analyses receive 503;
model errors also return 503 instead of fabricated zero-detection reports.

The POST response and report list add `evidence_timestamp` and `detector`;
each confirmed per-frame detection adds `track_id`. GET reports allows null
values for historical rows. The existing numeric `potholes_detected` now counts
confirmed tracks in new reports. A POST with no confirmed tracks returns
`report_created: false` and `id: null` without inserting a row. `/health`
verifies model loading; it is not an accuracy claim or a continuous database
probe.

See [model provenance and restoration](backend/models/README.md) for the known
license discrepancy and [evaluation, benchmark and fine-tuning instructions](backend/tools/README.md).
No labeled-road precision, recall, F1 or mAP50 is claimed until the evaluation
harness is run on real labels.
