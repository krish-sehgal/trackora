# Trackora backend

FastAPI endpoint for detecting likely potholes in road-video clips no longer than 10 seconds. Detections are stored in PostgreSQL and served to the dashboard.

See the [root README](../README.md) for the full stack, quick start, and troubleshooting.

## Setup

1. Start PostgreSQL (Docker, published on host port 5433 because a native server may already own 5432):

   ```powershell
   cd ..
   docker compose up -d db
   docker compose ps
   ```

2. Create `backend/.env` from `.env.example` if it does not exist:

   ```powershell
   if (-not (Test-Path .env)) { Copy-Item .env.example .env }
   ```

   `backend/.env` key-value settings:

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

   For a native PostgreSQL installation without Docker, change the database port:

   ```dotenv
   DATABASE_URL=postgresql://trackora:trackora@127.0.0.1:5432/trackora
   ```

3. Install dependencies and run:

   ```powershell
   cd backend
   if (-not (Test-Path .venv)) { python -m venv .venv }
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload
   ```

   Bind to `0.0.0.0` so a physical phone on the LAN can reach the API. Open `http://127.0.0.1:8001/docs` for the interactive API documentation.

   The `reports` table is created automatically on startup. Stop the database with `docker compose down`; add `-v` to delete its data.

## Tests

```powershell
python -m pip install pytest
python -m pytest tests/test_pipeline.py -q
```

## Endpoints

- `GET /health` — readiness probe.
- `POST /api/v1/potholes/detect` — multipart upload of a `video` file, plus optional `latitude` and `longitude` form fields. Saves a report and returns the detection result.
- `GET /api/v1/reports?limit=50` — newest reports first, for the dashboard.
- `GET /media/<file>.jpg` — best confirmed-detection evidence frame, or first-frame fallback.

## Request

```powershell
curl.exe -X POST "http://127.0.0.1:8001/api/v1/potholes/detect" -F "video=@road-clip.mp4"
```

The service accepts MP4, MOV, AVI, and WebM files up to 100 MB. Videos longer than 10 seconds are rejected with HTTP 422. The detector uses the supplied ONNX checkpoint and counts confirmed tracks. Local-road accuracy has not yet been measured. See [evaluation and benchmarking](tools/README.md) and [model provenance](models/README.md).
