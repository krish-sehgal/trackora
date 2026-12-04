# Trackora dashboard

Vite + React dashboard for the Trackora pothole API. Reports are fetched from the backend every 10 seconds and shown on the map, table, and detail view.

See the [root README](../README.md) for the full stack, quick start, and troubleshooting.

## Run

1. Copy `.env.example` to `.env` and point it at the API:

   ```powershell
   if (-not (Test-Path .env)) { Copy-Item .env.example .env }
   ```

   `frontend/.env` key-value setting:

   ```dotenv
   VITE_API_BASE_URL=http://localhost:8001
   ```

2. Start the backend (see `../backend/README.md`), then:

   ```powershell
   npm install
   npm run dev
   ```

   Open `http://localhost:5173`. The backend allows that origin via CORS.
