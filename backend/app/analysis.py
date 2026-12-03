"""Shared video pipeline for the API, evaluation and benchmarking."""
import math
import os
from dataclasses import dataclass
import cv2
from .detector import DetectorError, get_detector
from .tracking import PotholeTracker, severity


def sample_rate():
    value = float(os.getenv('POTHOLE_SAMPLE_FPS', '4'))
    if not math.isfinite(value) or not 0 < value <= 30:
        raise ValueError('POTHOLE_SAMPLE_FPS must be in (0, 30]')
    return value


def video_frames(path):
    capture = cv2.VideoCapture(str(path))
    try:
        fps = capture.get(cv2.CAP_PROP_FPS)
        count = capture.get(cv2.CAP_PROP_FRAME_COUNT)
        if not capture.isOpened() or not math.isfinite(fps) or fps <= 0 or not math.isfinite(count) or count <= 0:
            raise ValueError('Video is unreadable or has invalid metadata')
        if count / fps > 10.05:
            raise ValueError('Video must be 10 seconds or shorter')
        rate = sample_rate()
        next_sample = 0.0
        for index in range(int(count)):
            ok, frame = capture.read()
            if not ok:
                raise ValueError('Video could not be fully decoded')
            timestamp = index / fps
            if timestamp + 1e-9 >= next_sample:
                yield index, timestamp, frame, count / fps
                next_sample = (math.floor(timestamp * rate + 1e-9) + 1) / rate
    finally:
        capture.release()


@dataclass
class ClipAnalysis:
    duration: float
    frames: int
    tracks: list
    evidence_timestamp: float
    evidence_frame: object
    detector: str

    @property
    def confidence(self):
        return max((d.confidence for t in self.tracks for d in t.detections), default=0.0)

    @property
    def severity(self):
        return severity(len(self.tracks), self.confidence)


def analyze_clip(path):
    detector = get_detector()
    try:
        tracker = PotholeTracker()
        sample_rate()
    except ValueError as exc:
        raise DetectorError(f'Invalid analysis configuration: {exc}') from exc
    frames = 0
    timestamps = {}
    for index, timestamp, frame, duration in video_frames(path):
        frames += 1
        timestamps[timestamp] = index
        tracker.update(detector.detect(frame, timestamp))
    if not frames:
        raise ValueError('Video has no readable frames')
    # Score only confirmed evidence; transient false alarms cannot select it.
    scores = {}
    for track in tracker.confirmed:
        for detection in track.detections:
            scores[detection.timestamp_seconds] = scores.get(detection.timestamp_seconds, 0) + detection.confidence
    timestamp = max(scores, key=lambda t: (scores[t], -t)) if scores else 0.0
    target = timestamps[timestamp]
    capture = cv2.VideoCapture(str(path))
    try:
        # Sequential decode preserves exact correspondence even with inaccurate seeking.
        for _ in range(target + 1):
            ok, evidence = capture.read()
            if not ok:
                raise ValueError('Could not decode evidence frame')
    finally:
        capture.release()
    return ClipAnalysis(duration, frames, tracker.confirmed, timestamp, evidence, detector.identity)
