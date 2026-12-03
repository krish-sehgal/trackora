# Evaluation and runtime verification

Run commands from `backend/` with its virtual environment activated.

```powershell
python -m unittest discover -s tests -v
python tools/benchmark.py data/your-10-second-road-clip.mp4 --runs 3
python tools/verify_api.py
```

`verify_api.py` requires the configured PostgreSQL server and the local
`data/sample-road.jpg` smoke fixture. It starts a temporary API process, uses a
unique disposable database schema, uploads synthetic blank and static-road
clips through HTTP, checks stored fields and legacy migrations, and removes
its own schema and thumbnails. It does not insert reports into the application's
normal schema. These are implementation checks, not an accuracy dataset.

## Labeled data

Create a manifest such as `data/validation/manifest.json`. Paths are relative to
the manifest. Labels use YOLO `class x_center y_center width height`, normalized
to image dimensions; only class `0` (pothole) is accepted. An empty existing label
file explicitly labels a negative frame. Missing files fail rather than silently
becoming negative examples.

```json
{
  "split": "validation",
  "frames": [
    {"image": "images/road-001.jpg", "labels": "labels/road-001.txt"},
    {"image": "images/empty-001.jpg", "labels": "labels/empty-001.txt"}
  ],
  "clips": [
    {"video": "clips/road.mp4", "has_potholes": true},
    {"video": "clips/empty.mp4", "has_potholes": false}
  ]
}
```

Label the entire clip before declaring it negative. Frames and clips can be
evaluated independently. For clip metrics, use videos of at most ten seconds.
Split by original recording/road segment, not neighboring frames, to avoid
train/validation/test leakage.

```powershell
python tools/evaluate.py data/validation/manifest.json --tune --output data/validation-results.json
# Choose settings on validation results, then freeze them before testing:
$env:POTHOLE_CONFIDENCE = '0.35'
$env:POTHOLE_MIN_TRACK_HITS = '3'
python tools/evaluate.py data/test/manifest.json --output data/test-results.json
```

`--tune` sweeps confidence 0.25/0.35/0.5 and minimum hits 2/3, rejects test
manifests, and never silently changes production configuration. Its defaults
are candidates, not tuned or validated values. Select using recall and precision
alongside clip false positives and false High severity; never select settings
using test results. Put `"split": "test"` in the held-out manifest.

Frame metrics: confidence-ranked, one-to-one IoU >= 0.5 matching; precision,
recall and F1 at the selected confidence; single-class mAP50 using a 101-point
interpolated precision envelope, with a fixed 0.001 candidate confidence floor.
This definition is recorded in the output; it may differ slightly from another
framework's AP integration convention. Empty denominators produce JSON null.
Clip metrics use the same sampling/tracker as production, including minimum
hits, and report positive-clip detection rate, negative-clip false positive rate,
mean/max false tracks per negative clip, and negative clips assigned High.
All results include model hash, manifest hash and configuration.

Initial acceptance targets (not achieved accuracy claims): recall >= 0.8,
precision >= 0.7, at most one false track in each negative clip, and zero High
severity reports on negative clips. Positive-clip detection rate means any
confirmed track was found in a positive clip; frame IoU metrics determine
whether localization was correct. Unique-count accuracy on positive clips
requires additional object identity labels and is not inferred from this rate.

## Measured smoke benchmark (2026-12-03)

Verification completed: nine Python regression tests passed, frontend build and
lint passed, and the disposable-schema live HTTP check passed uploads,
persistence, JPEG retrieval, legacy compatibility and repeated migrations.
The synthetic blank one-second clip returned zero tracks and Low; the static
road one-second clip returned two tracks and Medium. These checks do not
establish performance on real negative road clips.

On this machine, ONNX Runtime 1.32.0, one inference thread, input 640, 4 fps:
model load 1.86 seconds; processing 19.70 seconds for a 10-second 1280x960
MJPEG clip containing 200 repetitions of the supplied road image. The pipeline
analyzed 40 frames and estimated two confirmed tracks. This includes video
decoding, inference, tracking and evidence selection, but excludes HTTP upload,
database persistence and JPEG saving. The synthetic repeated-image clip is
not evidence of road accuracy or moving-camera performance. A separate single
image smoke test took 0.50 seconds after a 2.14-second load.

Benchmark real clips on the target machine with browsers closed and the backend
without `--reload`, using one worker. A 30-second clip processing budget remains
a target. If real clips exceed it, reduce `POTHOLE_SAMPLE_FPS` and rerun both
benchmark and evaluation; reduced sampling changes tracking recall. Reducing
input size requires a compatible model export, since the supplied model is
fixed at 640. Process one clip at a time to bound memory; the API returns 503
for concurrent analyses instead of queuing decoded frames.

## Fine-tuning later

Collect 15-20 representative road clips including at least five negative clips;
label in CVAT or Roboflow. Hold out entire clips/locations before selecting
frames. Train YOLOv8n or YOLO11n at 640 in Colab or Kaggle, keeping the local
4 GB / two-core machine for inference. Export the best validation checkpoint
to a supported ONNX layout, preserve source/license/training configuration,
swap `POTHOLE_MODEL_PATH`, and rerun the frozen test evaluation before claiming
improvement. No fine-tuning or accuracy measurement has been performed here.
