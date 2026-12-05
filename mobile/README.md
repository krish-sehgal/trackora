# Trackora mobile

Expo React Native app that records a 10-second rear-camera road clip, uploads it to the Trackora API, and displays the detection result. Reports with at least one confirmed pothole appear on the web dashboard; clips with no detections are analyzed but not saved.

See the [root README](../README.md) for the full stack, API, and database setup.

## Prerequisites

- Backend running on your computer (`../backend/README.md`) with PostgreSQL up (`docker compose up -d db` from the repo root).
- **Expo Go** on a physical Android or iOS device.
- Phone and computer on the **same Wi-Fi network**.
- Camera recording requires a device; it is not available in a desktop browser.

## Connect to the backend

1. Copy `.env.example` to `.env`.
2. Set `EXPO_PUBLIC_API_BASE_URL` to a reachable backend URL. A physical phone must use your computer's LAN IP, not `localhost`:

   ```
   EXPO_PUBLIC_API_BASE_URL=http://192.168.1.20:8001
   ```

   Find the IP with:

   ```powershell
   (Get-NetIPAddress -AddressFamily IPv4 |
     Where-Object { $_.InterfaceAlias -eq 'Wi-Fi' }).IPAddress
   ```

3. Start the backend bound to all interfaces:

   ```powershell
   cd ..\backend
   .\.venv\Scripts\Activate.ps1
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8001
   ```

## Run

```powershell
cd mobile
npm.cmd install
npx.cmd expo start -c
```

Scan the QR code in Expo Go (`exp://<your-lan-ip>:8081`). The `-c` flag clears Metro's cache, which is useful after dependency changes.

## What happens when you record

1. The app requests camera permission and opens the rear camera.
2. The first time you tap **Start recording**, it asks for location permission. Denying is allowed: the clip still records and uploads without coordinates.
3. Tapping **Start recording** captures a 10-second clip while the current GPS position is read in parallel.
4. The clip and, when available, `latitude`/`longitude` are uploaded to `POST /api/v1/potholes/detect`.
5. The result (pothole count and frames analyzed) appears on the phone.
6. The backend stores the report and a thumbnail, so it shows up on the dashboard within 10 seconds.

A clip with no confirmed potholes is analyzed but not saved.

### Current limitations

- Location is best-effort. If permission is denied, location services are off, or no fix arrives within 5 seconds, the report is saved without coordinates and the dashboard shows `Location not captured`.
- Only the first frame is kept as evidence; the video is discarded after analysis.
- The detector is a pretrained ONNX model; it has not been evaluated on labeled local roads.

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| "Backend URL missing" alert | `mobile/.env` has no `EXPO_PUBLIC_API_BASE_URL`; create it and restart Expo |
| "Network request failed" | Phone and PC on the same Wi-Fi, backend started with `--host 0.0.0.0`, firewall allows Node/Python, and the URL uses the LAN IP |
| Expo Go says the project is incompatible | Update Expo Go from the store; the project targets SDK 58 |
| Cannot resolve a module after changing packages | `npx.cmd expo start -c` |
| QR loads but the bundle fails | Run `npx.cmd expo-doctor` and `npx.cmd tsc --noEmit` in `mobile/` |
