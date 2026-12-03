from __future__ import annotations

import tempfile
import uuid
from collections.abc import Generator
from datetime import datetime
from pathlib import Path
from typing import Any

import cv2
from fastapi import FastAPI, File, Form, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .detector import FrameDetection, detect_potholes
from .store import create_report, init_db, list_reports

MAX_DURATION_SECONDS = 10.0
MAX_UPLOAD_BYTES = 100 * 1024 * 1024
SAMPLE_RATE_FPS = 2.0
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


class DetectionResponse(BaseModel):
    id: int
    created_at: datetime
    duration_seconds: float
    frames_analyzed: int
    potholes_detected: int
    severity: str
    thumbnail_url: str | None = None
    detections: list[PotholeDetection]
    detector: str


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


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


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


def _video_frames(path: Path) -> Generator[tuple[float, object], None, None]:
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise HTTPException(status_code=422, detail="The uploaded file is not a readable video.")
    fps = capture.get(cv2.CAP_PROP_FPS)
    frame_count = capture.get(cv2.CAP_PROP_FRAME_COUNT)
    if fps <= 0 or frame_count <= 0:
        capture.release()
        raise HTTPException(status_code=422, detail="Video metadata is invalid.")
    duration = frame_count / fps
    if duration > MAX_DURATION_SECONDS + 0.05:
        capture.release()
        raise HTTPException(status_code=422, detail="Video must be 10 seconds or shorter.")

    interval = max(1, round(fps / SAMPLE_RATE_FPS))
    index = 0
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            if index % interval == 0:
                yield index / fps, frame
            index += 1
    finally:
        capture.release()


def _severity(potholes_detected: int, max_confidence: float) -> str:
    if potholes_detected >= 3 or max_confidence >= 0.75:
        return "High"
    if potholes_detected:
        return "Medium"
    return "Low"


@app.post("/api/v1/potholes/detect", response_model=DetectionResponse)
def detect_video(
    video: UploadFile = File(...),
    latitude: float | None = Form(None),
    longitude: float | None = Form(None),
) -> DetectionResponse:
    """Analyze a road-video clip of up to ten seconds for likely potholes."""
    if video.content_type not in SUPPORTED_TYPES:
        raise HTTPException(status_code=415, detail="Upload an MP4, MOV, AVI, or WebM video.")

    file_path: Path | None = None
    try:
        file_path = _save_upload(video)
        capture = cv2.VideoCapture(str(file_path))
        fps = capture.get(cv2.CAP_PROP_FPS)
        frame_count = capture.get(cv2.CAP_PROP_FRAME_COUNT)
        capture.release()
        if fps <= 0 or frame_count <= 0:
            raise HTTPException(status_code=422, detail="Video metadata is invalid.")
        duration = frame_count / fps
        if duration > MAX_DURATION_SECONDS + 0.05:
            raise HTTPException(status_code=422, detail="Video must be 10 seconds or shorter.")

        raw_detections: list[FrameDetection] = []
        frames_analyzed = 0
        first_frame: Any | None = None
        for timestamp, frame in _video_frames(file_path):
            if first_frame is None:
                first_frame = frame
            frames_analyzed += 1
            raw_detections.extend(detect_potholes(frame, timestamp))

        detections = [
            PotholeDetection(
                timestamp_seconds=round(item.timestamp_seconds, 3),
                confidence=item.confidence,
                bounding_box=BoundingBox(
                    x=item.bbox[0], y=item.bbox[1], width=item.bbox[2], height=item.bbox[3]
                ),
            )
            for item in raw_detections
        ]
        max_confidence = max((item.confidence for item in raw_detections), default=0.0)

        thumbnail_url: str | None = None
        if first_frame is not None:
            thumbnail_name = f"{uuid.uuid4().hex}.jpg"
            cv2.imwrite(str(_THUMBNAIL_DIR / thumbnail_name), first_frame)
            thumbnail_url = f"/media/{thumbnail_name}"

        report = create_report(
            duration_seconds=round(duration, 3),
            frames_analyzed=frames_analyzed,
            potholes_detected=len(detections),
            max_confidence=round(max_confidence, 3),
            severity=_severity(len(detections), max_confidence),
            detections=[item.model_dump(mode="json") for item in detections],
            latitude=latitude,
            longitude=longitude,
            thumbnail_url=thumbnail_url,
        )

        return DetectionResponse(
            id=report["id"],
            created_at=report["created_at"],
            duration_seconds=round(duration, 3),
            frames_analyzed=frames_analyzed,
            potholes_detected=len(detections),
            severity=_severity(len(detections), max_confidence),
            thumbnail_url=thumbnail_url,
            detections=detections,
            detector="opencv-baseline-heuristic",
        )
    finally:
        if file_path:
            file_path.unlink(missing_ok=True)
        video.file.close()


@app.get("/api/v1/reports", response_model=list[ReportSummary])
def reports(limit: int = 50) -> list[ReportSummary]:
    """Return the newest persisted reports for the dashboard."""
    return [ReportSummary(**row) for row in list_reports(limit=max(1, min(limit, 200)))]
