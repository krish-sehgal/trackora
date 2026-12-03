"""Evaluate labeled frames and clips; missing labels are errors, never negatives."""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cv2
import numpy as np
from app.analysis import sample_rate, video_frames
from app.detector import get_detector
from app.tracking import PotholeTracker, box_iou, severity


def read_labels(path, width, height):
    boxes = []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        values = [float(v) for v in line.split()]
        if len(values) != 5 or values[0] != 0 or not all(math.isfinite(v) for v in values):
            raise ValueError(f'Invalid single-class YOLO label: {path}')
        _, x, y, w, h = values
        if not (0 <= x <= 1 and 0 <= y <= 1 and 0 < w <= 1 and 0 < h <= 1):
            raise ValueError(f'Invalid normalized box: {path}')
        boxes.append(((x - w / 2) * width, (y - h / 2) * height, w * width, h * height))
    return boxes


def metrics(predictions, labels, threshold):
    """Global confidence ranking, per-image one-to-one matching, 101-point AP50."""
    ranked = sorted(predictions, key=lambda row: row[1], reverse=True)
    matched = {key: set() for key in labels}
    hits = []
    for key, score, box in ranked:
        available = [(box_iou(box, truth), i) for i, truth in enumerate(labels[key]) if i not in matched[key]]
        overlap, index = max(available, default=(0, -1))
        hit = overlap >= 0.5
        if hit:
            matched[key].add(index)
        hits.append(int(hit))
    total = sum(len(boxes) for boxes in labels.values())
    selected = [hit for hit, row in zip(hits, ranked) if row[1] >= threshold]
    tp, fp = sum(selected), len(selected) - sum(selected)
    precision = tp / len(selected) if selected else None
    recall = tp / total if total else None
    f1 = 2 * tp / (2 * tp + fp + total - tp) if total or selected else None
    ap = None
    if total:
        cumulative = np.cumsum(hits)
        recalls = cumulative / total
        precisions = cumulative / np.arange(1, len(hits) + 1)
        ap = float(np.mean([max(precisions[recalls >= r], default=0.0) for r in np.linspace(0, 1, 101)]))
    return dict(precision=precision, recall=recall, f1=f1, mAP50=ap, true_positives=tp,
                false_positives=fp, false_negatives=total - tp, labeled_objects=total)


def prepare(manifest, root, detector):
    predictions, labels, clips = [], {}, []
    for row in manifest.get('frames', []):
        key = row['image']
        if key in labels:
            raise ValueError(f'Duplicate image: {key}')
        image = cv2.imread(str(root / key))
        if image is None:
            raise ValueError(f'Unreadable image: {key}')
        labels[key] = read_labels(root / row['labels'], image.shape[1], image.shape[0])
        for detection in detector.detect(image, 0, confidence=0.001):
            predictions.append((key, detection.confidence, detection.bbox))
    seen = set()
    for row in manifest.get('clips', []):
        if type(row.get('has_potholes')) is not bool or row['video'] in seen:
            raise ValueError('Clips need unique paths and explicit boolean has_potholes labels')
        seen.add(row['video'])
        frames = []
        started = time.perf_counter()
        for _, timestamp, frame, _ in video_frames(root / row['video']):
            frames.append(detector.detect(frame, timestamp, confidence=0.001))
        if not frames:
            raise ValueError('Empty clip')
        clips.append((row, frames, time.perf_counter() - started))
    if not labels and not clips:
        raise ValueError('Manifest must contain labeled frames or clips')
    return predictions, labels, clips


def score(prepared, confidence, min_hits):
    predictions, labels, clips = prepared
    frame_metrics = metrics(predictions, labels, confidence)
    results = []
    for row, frames, seconds in clips:
        tracker = PotholeTracker(min_hits)
        for detections in frames:
            tracker.update([d for d in detections if d.confidence >= confidence])
        count = len(tracker.confirmed)
        peak = max((d.confidence for t in tracker.confirmed for d in t.detections), default=0)
        results.append(dict(video=row['video'], has_potholes=row['has_potholes'],
                            unique_tracks=count, severity=severity(count, peak), inference_decode_seconds=seconds))
    positive = [r for r in results if r['has_potholes']]
    negative = [r for r in results if not r['has_potholes']]
    return dict(confidence=confidence, min_track_hits=min_hits, frames=frame_metrics,
                clip_detection_rate=sum(r['unique_tracks'] > 0 for r in positive) / len(positive) if positive else None,
                negative_clip_false_positive_rate=sum(r['unique_tracks'] > 0 for r in negative) / len(negative) if negative else None,
                false_tracks_per_negative_clip=sum(r['unique_tracks'] for r in negative) / len(negative) if negative else None,
                max_false_tracks_on_negative_clip=max((r['unique_tracks'] for r in negative), default=None),
                false_high_negative_clips=sum(r['severity'] == 'High' for r in negative) if negative else None,
                clips=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--tune', action='store_true', help='Validation only: confidence 0.25/0.35/0.5, hits 2/3')
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text())
    if manifest.get('split') not in ('validation', 'test'):
        parser.error('Manifest split must be validation or test')
    if args.tune and manifest['split'] != 'validation':
        parser.error('Tuning is allowed only on validation data')
    detector = get_detector()
    prepared = prepare(manifest, args.manifest.parent, detector)
    if args.tune and (not prepared[1] or not any(labels for labels in prepared[1].values()) or not prepared[2]):
        parser.error('Tuning requires positive labeled frames and labeled clips')
    settings = [(c, h) for c in (0.25, 0.35, 0.5) for h in (2, 3)] if args.tune else [(detector.confidence, PotholeTracker().min_hits)]
    results = [score(prepared, c, h) for c, h in settings]
    output = dict(split=manifest['split'], detector=detector.identity, input_size=detector.size,
                  sample_fps=sample_rate(), nms_iou=detector.iou,
                  track_max_gap=PotholeTracker().max_gap,
                  manifest_sha256=hashlib.sha256(args.manifest.read_bytes()).hexdigest(),
                  ap_confidence_floor=0.001, ap_method='single-class 101-point interpolated AP at IoU 0.5',
                  results=results)
    # Sweep results are explicit; no silent application of tuned settings.
    encoded = json.dumps(output, indent=2, allow_nan=False)
    if args.output:
        args.output.write_text(encoded + '\n')
    print(encoded)


if __name__ == '__main__':
    main()
