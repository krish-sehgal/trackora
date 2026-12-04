from __future__ import annotations

import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from threading import Lock

import cv2
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .detector import DetectorError, get_detector
from .analysis import analyze_clip
from .store import create_report, init_db, list_reports

MAX_UPLOAD_BYTES = 100 * 1024 * 1024
_analysis_lock = Lock()
SUPPORTED_TYPES = {"video/mp4", "video/quicktime", "video/x-msvideo", "video/webm"}

app = FastAPI(title="Trackora Pothole Detection API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
_THUMBNAIL_DIR = _DATA_DIR / "thumbnails"
_THUMBNAIL_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=_THUMBNAIL_DIR), name="media")
init_db()


class BoundingBox(BaseModel):
    x: int
    y: int
    width: int
    height: int


class PotholeDetection(BaseModel):
    timestamp_seconds: float
    confidence: float = Field(ge=0, le=1)
    bounding_box: BoundingBox
    track_id: int | None = None


class DetectionResponse(BaseModel):
    id: int | None = None
    created_at: datetime | None = None
    report_created: bool = True
    duration_seconds: float
    frames_analyzed: int
    potholes_detected: int
    severity: str
    thumbnail_url: str | None = None
    detections: list[PotholeDetection]
    detector: str
    evidence_timestamp: float | None = None


class ReportSummary(BaseModel):
    id: int
    created_at: datetime
    latitude: float | None
    longitude: float | None
    duration_seconds: float
    frames_analyzed: int
    potholes_detected: int
    max_confidence: float
    severity: str
    thumbnail_url: str | None
    detections: list[PotholeDetection]
    detector: str | None = None
    evidence_timestamp: float | None = None


@app.get("/health")
def health() -> dict[str, str]:
    try:
        detector = get_detector()
    except DetectorError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"status": "ok", "detector": detector.identity}


def _save_upload(upload: UploadFile) -> Path:
    suffix = Path(upload.filename or "clip.mp4").suffix or ".mp4"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
        total = 0
        while chunk := upload.file.read(1024 * 1024):
            total += len(chunk)
            if total > MAX_UPLOAD_BYTES:
                temp_file.close()
                Path(temp_file.name).unlink(missing_ok=True)
                raise HTTPException(status_code=413, detail="Video must be 100 MB or smaller.")
            temp_file.write(chunk)
        return Path(temp_file.name)


@app.post("/api/v1/potholes/detect", response_model=DetectionResponse)
def detect_video(
    video: UploadFile = File(...),
    latitude: float | None = Form(None),
    longitude: float | None = Form(None),
) -> DetectionResponse:
    """Analyze a road-video clip of up to ten seconds for likely potholes."""
    if video.content_type not in SUPPORTED_TYPES:
        video.file.close()
        raise HTTPException(status_code=415, detail="Upload an MP4, MOV, AVI, or WebM video.")

    file_path: Path | None = None
    thumbnail_path: Path | None = None
    persisted = False
    if not _analysis_lock.acquire(blocking=False):
        video.file.close()
        raise HTTPException(status_code=503, detail="Another clip is being analyzed; retry shortly.")
    try:
        file_path = _save_upload(video)
        result = analyze_clip(file_path)
        duration, frames_analyzed = result.duration, result.frames

        detections = [
            PotholeDetection(
                timestamp_seconds=round(item.timestamp_seconds, 3),
                confidence=item.confidence,
                track_id=track.id,
                bounding_box=BoundingBox(
                    x=item.bbox[0], y=item.bbox[1], width=item.bbox[2], height=item.bbox[3]
                ),
            )
            for track in result.tracks for item in track.detections
        ]
        detections.sort(key=lambda item: (item.timestamp_seconds, item.track_id))
        max_confidence = result.confidence
        count = len(result.tracks)
        evidence_timestamp = round(result.evidence_timestamp, 3)

        if count == 0:
            return DetectionResponse(
                id=None,
                created_at=None,
                report_created=False,
                duration_seconds=round(duration, 3),
                frames_analyzed=frames_analyzed,
                potholes_detected=0,
                severity=result.severity,
                thumbnail_url=None,
                detections=[],
                detector=result.detector,
                evidence_timestamp=None,
            )

        thumbnail_url: str | None = None
        if result.evidence_frame is not None:
            thumbnail_name = f"{uuid.uuid4().hex}.jpg"
            thumbnail_path = _THUMBNAIL_DIR / thumbnail_name
            if not cv2.imwrite(str(thumbnail_path), result.evidence_frame):
                raise RuntimeError('Could not save evidence thumbnail')
            thumbnail_url = f"/media/{thumbnail_name}"

        report = create_report(
            duration_seconds=round(duration, 3),
            frames_analyzed=frames_analyzed,
            potholes_detected=count,
            max_confidence=round(max_confidence, 3),
            severity=result.severity,
            detections=[item.model_dump(mode="json") for item in detections],
            latitude=latitude,
            longitude=longitude,
            thumbnail_url=thumbnail_url,
            evidence_timestamp=evidence_timestamp,
            detector=result.detector,
        )
        persisted = True

        return DetectionResponse(
            id=report["id"],
            created_at=report["created_at"],
            report_created=True,
            duration_seconds=round(duration, 3),
            frames_analyzed=frames_analyzed,
            potholes_detected=count,
            severity=result.severity,
            thumbnail_url=thumbnail_url,
            detections=detections,
            detector=result.detector,
            evidence_timestamp=evidence_timestamp,
        )
    except DetectorError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        _analysis_lock.release()
        if thumbnail_path and not persisted:
            thumbnail_path.unlink(missing_ok=True)
        if file_path:
            file_path.unlink(missing_ok=True)
        video.file.close()


@app.get("/api/v1/reports", response_model=list[ReportSummary])
def reports(limit: int = 50) -> list[ReportSummary]:
    """Return the newest persisted reports for the dashboard."""
    return [ReportSummary(**row) for row in list_reports(limit=max(1, min(limit, 200)))]
