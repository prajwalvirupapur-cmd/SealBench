"""Configuration and SealBench paper constants."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_CONTENT_TYPES = {"image/png", "image/jpeg", "image/webp"}

# Appendix F.10 (p. 46): Bit-accuracy thresholds at 1% FPR for the 7
# sentence-capable post-hoc methods fall in [0.57, 0.65].
PAPER_CALIBRATION_THRESHOLD_RANGE: Tuple[float, float] = (0.57, 0.65)
PAPER_TARGET_FPR: float = 0.01

# App-level three-state decision thresholds (ASSUMPTION: the SealBench paper
# defines only a binary rule score > tau; it does not specify an Uncertain band).
UNCERTAIN_STABILITY_LOW = float(os.getenv("SEALBENCH_UNCERTAIN_STABILITY_LOW", "0.72"))
WATERMARKED_STABILITY_HIGH = float(os.getenv("SEALBENCH_WATERMARKED_STABILITY_HIGH", "0.88"))
WATERMARKED_BIT_ACC_THRESHOLD = float(os.getenv("SEALBENCH_BIT_ACC_THRESHOLD", "0.65"))
UNCERTAIN_BIT_ACC_LOW = float(os.getenv("SEALBENCH_UNCERTAIN_BIT_ACC_LOW", "0.57"))

# Optional external QSR reader LLM (Appendix D.2 / Section 4.B.2.2)
QSR_READER_MODEL = os.getenv("SEALBENCH_QSR_READER_MODEL", "Qwen/Qwen2.5-7B-Instruct")
QSR_READER_API_URL = os.getenv("SEALBENCH_QSR_READER_API_URL", "")
QSR_READER_API_KEY = os.getenv("SEALBENCH_QSR_READER_API_KEY", "")

# ASI reporting budget (Appendix E.4, p. 21)
ASI_REPORTING_BUDGET = 0.2

# SealBench Table 5 (p. 17) single-attack conditions used for Stage 3d stress testing
STRESS_TEST_SUITE: List[Dict[str, object]] = [
    {"attack": "jpeg", "label": "JPEG q=70", "param": "quality", "value": 70, "category": "C1"},
    {"attack": "jpeg", "label": "JPEG q=50", "param": "quality", "value": 50, "category": "C1"},
    {"attack": "jpeg", "label": "JPEG q=30", "param": "quality", "value": 30, "category": "C1"},
    {"attack": "blur", "label": "Gaussian blur k=5", "param": "kernel_size", "value": 5, "category": "C1"},
    {"attack": "blur", "label": "Gaussian blur k=7", "param": "kernel_size", "value": 7, "category": "C1"},
    {"attack": "blur", "label": "Gaussian blur k=9", "param": "kernel_size", "value": 9, "category": "C1"},
    {"attack": "noise", "label": "Gaussian noise σ=5", "param": "sigma", "value": 5, "category": "C1"},
    {"attack": "noise", "label": "Gaussian noise σ=10", "param": "sigma", "value": 10, "category": "C1"},
    {"attack": "noise", "label": "Gaussian noise σ=20", "param": "sigma", "value": 20, "category": "C1"},
    {"attack": "crop", "label": "Crop 0.8×", "param": "keep_fraction", "value": 0.8, "category": "C1"},
    {"attack": "crop", "label": "Crop 0.7×", "param": "keep_fraction", "value": 0.7, "category": "C1"},
    {"attack": "crop", "label": "Crop 0.5×", "param": "keep_fraction", "value": 0.5, "category": "C1"},
    {"attack": "resize", "label": "Resize 0.7×", "param": "scale", "value": 0.7, "category": "C1"},
    {"attack": "resize", "label": "Resize 0.5×", "param": "scale", "value": 0.5, "category": "C1"},
    {"attack": "resize", "label": "Resize 0.3×", "param": "scale", "value": 0.3, "category": "C1"},
    {"attack": "rotation", "label": "Rotate 5°", "param": "angle", "value": 5, "category": "C1"},
    {"attack": "rotation", "label": "Rotate 10°", "param": "angle", "value": 10, "category": "C1"},
    {"attack": "rotation", "label": "Rotate 15°", "param": "angle", "value": 15, "category": "C1"},
]

# Full list of 15 watermarking methods evaluated in SealBench (Table 2, p. 5)
SEALBENCH_METHODS: List[Dict[str, object]] = [
    {"id": "cin", "name": "CIN", "family": "post-hoc", "bits": 30, "message_class": "N/A", "ref": "Ma et al., 2022"},
    {"id": "pimog", "name": "PIMoG", "family": "post-hoc", "bits": 30, "message_class": "N/A", "ref": "Fang et al., 2022"},
    {"id": "wam", "name": "WAM", "family": "post-hoc", "bits": 32, "message_class": "N/A", "ref": "Sander et al., 2025"},
    {"id": "trustmark", "name": "TrustMark", "family": "post-hoc", "bits": 48, "message_class": "N/A", "ref": "Bui et al., 2023"},
    {"id": "editguard", "name": "EditGuard", "family": "post-hoc", "bits": 64, "message_class": "short", "ref": "Zhang et al., 2024b"},
    {"id": "vine", "name": "VINE", "family": "post-hoc", "bits": 100, "message_class": "short", "ref": "Lu et al., 2025"},
    {"id": "invismark", "name": "InvisMark", "family": "post-hoc", "bits": 100, "message_class": "short", "ref": "Xu et al., 2025"},
    {"id": "omniguard", "name": "OmniGuard", "family": "post-hoc", "bits": 100, "message_class": "short", "ref": "Zhang et al., 2025"},
    {"id": "mbrs", "name": "MBRS", "family": "post-hoc", "bits": 256, "message_class": "long", "ref": "Jia et al., 2021"},
    {"id": "videoseal", "name": "VideoSeal", "family": "post-hoc", "bits": 256, "message_class": "long", "ref": "Fernandez et al., 2024"},
    {"id": "pixelseal", "name": "PixelSeal", "family": "post-hoc", "bits": 256, "message_class": "long", "ref": "Souček et al., 2025"},
    {"id": "ringid", "name": "RingID", "family": "in-generation", "bits": 1024, "message_class": "identity (1,024 keys)", "ref": "Ci et al., 2024"},
    {"id": "gaussian_shading", "name": "Gaussian Shading", "family": "in-generation", "bits": 256, "message_class": "long", "ref": "Yang et al., 2024"},
    {"id": "t2smark", "name": "T2SMark", "family": "in-generation", "bits": 256, "message_class": "long", "ref": "Yang et al., 2025"},
    {"id": "prc", "name": "PRC", "family": "in-generation", "bits": 512, "message_class": "256 of 512 bits", "ref": "Gunn et al., 2025"},
]

# Feature flags
ENABLE_TRUSTMARK = os.getenv("SEALBENCH_ENABLE_TRUSTMARK", "true").lower() in {"1", "true", "yes"}
ENABLE_LPIPS = os.getenv("SEALBENCH_ENABLE_LPIPS", "true").lower() in {"1", "true", "yes"}
TRUSTMARK_MODEL_TYPE = os.getenv("SEALBENCH_TRUSTMARK_MODEL_TYPE", "Q")
