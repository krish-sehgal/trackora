import importlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import cv2
import numpy as np

from app.detector import DetectorError, FrameDetection, decode
from app.tracking import PotholeTracker, severity
from app.analysis import analyze_clip
from tools.evaluate import metrics, read_labels, score


def detection(t=0, x=20, confidence=0.9):
    return FrameDetection(t, confidence, (x, 20, 20, 20))


class PipelineTests(unittest.TestCase):
    def test_decode_letterbox_nms_clipping(self):
        output = np.array([[[20, 180, 100, 260, .9, 0], [21, 181, 101, 261, .8, 0],
                            [-10, 150, 10, 170, .7, 0], [0, 0, 640, 640, .2, 0]]])
        result = decode(output, .35, .45, (320, 160), (2, 2), (0, 160), 1.5)
        self.assertEqual([d.bbox for d in result], [(10, 10, 40, 40), (0, 0, 5, 5)])
        self.assertEqual(result[0].timestamp_seconds, 1.5)

    def test_raw_yolo_and_empty(self):
        output = np.array([[[60], [220], [80], [80], [.9]]])
        self.assertEqual(decode(output, .35, .45, (320, 160), (2, 2), (0, 160), 0)[0].bbox, (10, 10, 40, 40))
        self.assertEqual(decode(np.zeros((1, 300, 6)), .35, .45, (640, 640), (1, 1), (0, 0), 0), [])
        with self.assertRaises(ValueError):
            decode(np.zeros((1, 84, 8400)), .35, .45, (640, 640), (1, 1), (0, 0), 0)

    def test_tracking_repeated_motion_distinct_and_transient(self):
        tracker = PotholeTracker(3)
        tracker.update([detection(x=20), detection(x=200), detection(x=400)])
        tracker.update([detection(.25, 25), detection(.25, 202)])
        self.assertEqual(len(tracker.confirmed), 0)
        tracker.update([detection(.5, 30), detection(.5, 204)])
        self.assertEqual([t.id for t in tracker.confirmed], [1, 2])
        self.assertEqual(severity(0, .99), 'Low')
        self.assertEqual(severity(1, .99), 'Medium')
        self.assertEqual(severity(3, .7), 'High')

    def test_one_to_one_and_expiry(self):
        tracker = PotholeTracker(2)
        tracker.update([detection()])
        tracker.update([detection(.25), detection(.25, 21)])
        self.assertEqual(len(tracker.confirmed), 1)
        for _ in range(tracker.max_gap + 1):
            tracker.update([])
        tracker.update([detection(2)])
        self.assertEqual(len(tracker.tracks), 3)

    def test_metrics_duplicates_misses_and_negatives(self):
        truth = {'a': [(0, 0, 10, 10), (20, 20, 10, 10)], 'negative': []}
        rows = [('a', .9, (0, 0, 10, 10)), ('a', .8, (0, 0, 10, 10)), ('negative', .7, (0, 0, 10, 10))]
        result = metrics(rows, truth, .35)
        self.assertAlmostEqual(result['precision'], 1 / 3)
        self.assertEqual(result['recall'], .5)
        self.assertAlmostEqual(result['f1'], .4)
        self.assertAlmostEqual(result['mAP50'], 51 / 101)
        self.assertEqual(metrics([], truth, .35)['mAP50'], 0)
        self.assertIsNone(metrics([], {'negative': []}, .35)['recall'])
        self.assertEqual(metrics([rows[0]], {'a': [truth['a'][0]]}, .35)['mAP50'], 1)

    def test_missing_labels_are_not_negatives(self):
        with self.assertRaises(FileNotFoundError):
            read_labels(Path('does-not-exist.txt'), 100, 100)

    def test_negative_clip_metrics_and_min_hits(self):
        frames = [[detection(t, x) for x in (0, 100, 200)] for t in (0, .25, .5)]
        data = ([], {}, [({'video': 'negative.avi', 'has_potholes': False}, frames, 1.0)])
        result = score(data, .35, 3)
        self.assertEqual(result['false_tracks_per_negative_clip'], 3)
        self.assertEqual(result['false_high_negative_clips'], 1)
        self.assertIsNone(result['clip_detection_rate'])
        self.assertEqual(score(data, .95, 3)['false_high_negative_clips'], 0)

    def test_test_split_cannot_be_tuned(self):
        import json
        import subprocess
        import sys
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'manifest.json'
            path.write_text(json.dumps({'split': 'test'}))
            result = subprocess.run([sys.executable, 'tools/evaluate.py', str(path), '--tune'], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Tuning is allowed only on validation data', result.stderr)

    def test_evidence_and_api_persistence(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'clip.avi'
            writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*'MJPG'), 4, (64, 64))
            self.assertTrue(writer.isOpened())
            for brightness in (0, 40, 80, 120):
                writer.write(np.full((64, 64, 3), brightness, np.uint8))
            writer.release()

            class FakeDetector:
                identity = 'test-model'
                def detect(self, frame, t):
                    return [] if t == 0 else [detection(t, confidence=.6 + t / 3)]

            with patch('app.analysis.get_detector', return_value=FakeDetector()), patch.dict('os.environ', {'POTHOLE_SAMPLE_FPS': '4', 'POTHOLE_MIN_TRACK_HITS': '3'}):
                result = analyze_clip(path)
            self.assertEqual(result.frames, 4)
            self.assertEqual(len(result.tracks), 1)
            self.assertEqual(result.evidence_timestamp, .75)
            self.assertAlmostEqual(float(np.mean(result.evidence_frame)), 120, delta=3)
            with patch('app.store.init_db'):
                main = importlib.import_module('app.main')
            from fastapi import UploadFile
            from starlette.datastructures import Headers
            from datetime import datetime, timezone
            with patch.object(main, 'analyze_clip', return_value=result), patch.object(main, '_THUMBNAIL_DIR', Path(folder)), patch.object(main, 'create_report', return_value={'id': 1, 'created_at': datetime.now(timezone.utc)}) as create:
                with path.open('rb') as stream:
                    report = main.detect_video(UploadFile(stream, filename='clip.avi', headers=Headers({'content-type': 'video/x-msvideo'})), None, None)
                self.assertEqual(report.potholes_detected, 1)
                self.assertEqual(report.evidence_timestamp, .75)
                self.assertEqual({d.track_id for d in report.detections}, {1})
                self.assertEqual(create.call_args.kwargs['detector'], 'test-model')
                self.assertTrue(list(Path(folder).glob('*.jpg')))
            legacy = main.PotholeDetection(timestamp_seconds=0, confidence=.5, bounding_box=main.BoundingBox(x=1, y=2, width=3, height=4))
            self.assertIsNone(legacy.track_id)
            from fastapi import HTTPException
            with patch.object(main, 'analyze_clip', side_effect=DetectorError('Model unavailable')), patch.object(main, 'create_report') as create:
                with path.open('rb') as stream:
                    with self.assertRaises(HTTPException) as error:
                        main.detect_video(UploadFile(stream, filename='clip.avi', headers=Headers({'content-type': 'video/x-msvideo'})), None, None)
                self.assertEqual(error.exception.status_code, 503)
                create.assert_not_called()
                self.assertFalse(main._analysis_lock.locked())


if __name__ == '__main__':
    unittest.main()
