# Runtime model staging

Do not commit InsightFace model files here. The Windows release script accepts an external
`buffalo_l` directory, validates it, and stages it under the ignored `build/` directory before
Tauri creates the installer.

Required files: `1k3d68.onnx`, `2d106det.onnx`, `det_10g.onnx`, `genderage.onnx`, and
`w600k_r50.onnx`.
