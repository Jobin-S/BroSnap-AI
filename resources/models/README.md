# Runtime model policy

Do not commit InsightFace model files here. Release builds do not bundle `.onnx` files. BroSnap
downloads `buffalo_l.zip` from the official InsightFace GitHub release when the runtime model is
missing:

```text
https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip
```

Required files: `1k3d68.onnx`, `2d106det.onnx`, `det_10g.onnx`, `genderage.onnx`, and
`w600k_r50.onnx`.
