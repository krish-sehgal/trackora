"""Measure the actual pipeline without DB writes. Use real clips for deployment decisions."""
import argparse
import json
from pathlib import Path
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.analysis import analyze_clip, sample_rate
from app.detector import get_detector

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('video', type=Path)
parser.add_argument('--runs', type=int, default=1)
args = parser.parse_args()
if args.runs < 1:
    parser.error('--runs must be positive')
start = time.perf_counter()
detector = get_detector()
load_seconds = time.perf_counter() - start
runs = []
for _ in range(args.runs):
    start = time.perf_counter()
    result = analyze_clip(args.video)
    runs.append(dict(seconds=time.perf_counter() - start, frames=result.frames,
                     duration=result.duration, unique_tracks=len(result.tracks)))
print(json.dumps(dict(video=str(args.video), detector=detector.identity,
                      sample_fps=sample_rate(), input_size=detector.size,
                      model_load_seconds=load_seconds, runs=runs), indent=2))
