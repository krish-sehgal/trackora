"""Clip-local IoU/centroid association; counts are estimates."""
from dataclasses import dataclass, field
import math
import os
from .detector import FrameDetection

def box_iou(a, b):
    x, y = max(a[0], b[0]), max(a[1], b[1])
    right, bottom = min(a[0] + a[2], b[0] + b[2]), min(a[1] + a[3], b[1] + b[3])
    intersection = max(0, right - x) * max(0, bottom - y)
    union = a[2] * a[3] + b[2] * b[3] - intersection
    return intersection / union if union else 0.0

@dataclass
class Track:
    id: int
    last_frame: int
    detections: list[FrameDetection] = field(default_factory=list)

class PotholeTracker:
    def __init__(self, min_hits=None):
        self.min_hits = int(os.getenv("POTHOLE_MIN_TRACK_HITS", "3")) if min_hits is None else min_hits
        self.max_gap = int(os.getenv("POTHOLE_TRACK_MAX_GAP", "3"))
        if self.min_hits < 2 or self.max_gap < 0:
            raise ValueError("Track hits must be >= 2 and max gap >= 0")
        self.tracks: list[Track] = []
        self.frame_index = -1

    def update(self, detections):
        self.frame_index += 1
        pairs = []
        for track in self.tracks:
            if self.frame_index - track.last_frame > self.max_gap + 1:
                continue
            a = track.detections[-1].bbox
            for index, detection in enumerate(detections):
                b = detection.bbox
                overlap = box_iou(a, b)
                distance = math.hypot(a[0] + a[2] / 2 - b[0] - b[2] / 2, a[1] + a[3] / 2 - b[1] - b[3] / 2)
                size = max(math.hypot(a[2], a[3]), math.hypot(b[2], b[3]), 1)
                area_ratio = b[2] * b[3] / max(a[2] * a[3], 1)
                if overlap >= 0.2 or (distance / size <= 0.5 and 0.4 <= area_ratio <= 2.5):
                    pairs.append((overlap - distance / size * 0.1, track.id, index))
        used_tracks, used_boxes = set(), set()
        for _, track_id, index in sorted(pairs, reverse=True):
            if track_id in used_tracks or index in used_boxes:
                continue
            track = self.tracks[track_id - 1]
            track.detections.append(detections[index])
            track.last_frame = self.frame_index
            used_tracks.add(track_id)
            used_boxes.add(index)
        for index, detection in enumerate(detections):
            if index not in used_boxes:
                self.tracks.append(Track(len(self.tracks) + 1, self.frame_index, [detection]))

    @property
    def confirmed(self):
        return [track for track in self.tracks if len(track.detections) >= self.min_hits]

def severity(count: int, confidence: float) -> str:
    # Uncalibrated triage rule, not a physical depth/size measurement.
    if count >= 3 and confidence >= 0.65:
        return "High"
    return "Medium" if count else "Low"
