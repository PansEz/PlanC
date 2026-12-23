"""Loads the InsightFace model on the best hardware available."""
from __future__ import annotations

import os

# TensorRT reads these when onnxruntime is imported; other providers ignore them.
os.environ.setdefault("ORT_TENSORRT_FP16_ENABLE", "1")
os.environ.setdefault("ORT_TENSORRT_ENGINE_CACHE_ENABLE", "1")

import onnxruntime as ort
from insightface.app import FaceAnalysis

from . import config

PREFERRED_PROVIDERS = (
    "TensorrtExecutionProvider", "CUDAExecutionProvider", "CPUExecutionProvider",
)


def load_detector() -> FaceAnalysis:
    """The model files are downloaded to ``models/`` the first time this runs."""
    available = ort.get_available_providers()
    providers = [name for name in PREFERRED_PROVIDERS if name in available]
    print(f"[INFO] Loading InsightFace {config.MODEL_NAME} on {providers[0]}")
    detector = FaceAnalysis(
        name=config.MODEL_NAME,
        root=str(config.MODEL_ROOT),
        providers=providers,
        allowed_modules=["detection", "genderage"],
    )
    on_gpu = providers[0] != "CPUExecutionProvider"
    detector.prepare(ctx_id=0 if on_gpu else -1, det_size=config.DETECTION_SIZE)
    return detector
