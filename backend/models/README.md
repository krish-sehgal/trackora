# Pothole checkpoint

The supplied `pothole.onnx` is 4,971,700 bytes. SHA256:

```
4B1A73A0EAD1D08EB41BBA6DD84D74E79DFD1BAC2B41BA443B02C9E9F43588DD
```

Inspected with ONNX Runtime 1.32.0: float32 input `images` with shape
`[1,3,640,640]`, float32 output `output0` with shape `[1,300,6]`.
Output rows are end-to-end `x1,y1,x2,y2,confidence,class_id` in input pixels.
The embedded class map is `{0: 'pothole'}`. Metadata describes a YOLO26n
export with internal half precision and fixed spatial dimensions.

The download URL was not included in the handoff. Provenance is therefore
incomplete. The handoff described MIT licensing, but the checkpoint's embedded
`license` field says `AGPL-3.0 License (https://ultralytics.com/license)`.
This repository does not relabel the checkpoint as MIT. Preserve the source
model card and applicable license when provenance is supplied.

To restore this exact artifact once its source URL is known, from `backend/`:

```powershell
$modelDownloadUrl = Read-Host 'Verified checkpoint download URL'
Invoke-WebRequest -Uri $modelDownloadUrl -OutFile models/pothole.onnx
Get-FileHash models/pothole.onnx -Algorithm SHA256
```

Compare the hash above before use. Do not substitute an arbitrary model from a
similarly named repository. To use a fine-tuned checkpoint, set
`POTHOLE_MODEL_PATH` (relative paths resolve from `backend/`) and restart the
backend. Reports record the full model SHA256. Supported replacements have one
class named `pothole`, normalized RGB NCHW input and either `[1,5,N]` raw YOLO
center/size predictions or `[1,N,6]` end-to-end corner predictions.
Other layouts fail explicitly. Fixed-size exports must match
`POTHOLE_INPUT_SIZE`; use a new export to reduce size. No PyTorch or Ultralytics
training dependency is needed on this machine.
