"""FastAPI server for SEALBENCH watermark detector & decoder."""

from __future__ import annotations

import io
import json
import logging
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from PIL import Image, ImageOps

from sealbench.config import (
    ALLOWED_CONTENT_TYPES,
    ALLOWED_EXTENSIONS,
    MAX_UPLOAD_BYTES,
    PAPER_CALIBRATION_THRESHOLD_RANGE,
    PAPER_TARGET_FPR,
    STRESS_TEST_SUITE,
)
from sealbench.pipeline import SealBenchPipeline, generate_markdown_report

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("sealbench.api")

app = FastAPI(
    title="SEALBENCH API",
    description=(
        "Chat-style image watermark detector, decoder, and forensic analyzer based on the "
        "SealBench evaluation protocol (LPIPS-AlexNet ASI, QSR, Table 5 stress suite). "
        "Uploaded images are deleted immediately after processing."
    ),
    version="1.0.0",
)

allowed_origins = os.getenv(
    "SEALBENCH_CORS_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000,https://prajwalvirupapur-cmd.github.io",
).split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in allowed_origins if o.strip()],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

pipeline = SealBenchPipeline()


def _validate_image_magic(data: bytes) -> Optional[str]:
    """Validate PNG, JPEG, or WEBP magic bytes regardless of client Content-Type."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None


async def _read_and_validate_upload(upload: UploadFile, field_name: str = "image") -> tuple[bytes, str, str]:
    filename = upload.filename or f"{field_name}.png"
    ext = Path(filename).suffix.lower()
    if ext and ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file extension '{ext}'. Allowed: PNG, JPG, WEBP.",
        )
    if upload.content_type and upload.content_type.lower() not in ALLOWED_CONTENT_TYPES | {"application/octet-stream"}:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported content type '{upload.content_type}'. Allowed: PNG, JPG, WEBP.",
        )

    # Read up to MAX_UPLOAD_BYTES + 1 to enforce 10 MB cap cleanly
    data = await upload.read(MAX_UPLOAD_BYTES + 1)
    if not data:
        raise HTTPException(status_code=400, detail=f"Uploaded file '{field_name}' is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds maximum allowed size of {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
        )

    magic_ext = _validate_image_magic(data)
    if magic_ext is None:
        raise HTTPException(
            status_code=400,
            detail="File content does not match PNG, JPEG, or WEBP format.",
        )

    # Verify Pillow can actually decode the image
    try:
        with Image.open(io.BytesIO(data)) as test_img:
            test_img.verify()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Corrupted or unreadable image file: {exc}")

    return data, filename, magic_ext


def _parse_qa_json(qa_json: Optional[str]) -> Optional[List[Dict[str, str]]]:
    if not qa_json or not qa_json.strip():
        return None
    try:
        parsed = json.loads(qa_json)
        if not isinstance(parsed, list):
            raise ValueError("qa_json must be a JSON array of {question, answer} objects.")
        cleaned = []
        for item in parsed:
            if isinstance(item, dict) and item.get("question") and item.get("answer"):
                cleaned.append({"question": str(item["question"]), "answer": str(item["answer"])})
        return cleaned or None
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid qa_json: {exc}")


@app.get("/health")
def health() -> Dict[str, Any]:
    """Report service health, compute device, Demo mode status, and connected decoders."""
    import torch

    reg = pipeline.registry.summary()
    return {
        "status": "ok",
        "device": "cuda" if torch.cuda.is_available() else "cpu",
        "gpu_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        "lpips_available": pipeline.asi.lpips_available,
        "demo_mode": reg["demo_mode"],
        "demo_reason": reg["demo_reason"],
        "connected_sealbench_count": reg["connected_sealbench_count"],
        "total_sealbench_methods": reg["total_sealbench_methods"],
        "public_decoders": reg["public_decoders"],
    }


@app.get("/methods")
def list_methods() -> Dict[str, Any]:
    """List the 15 SealBench methods, public fallback decoders, and Table 5 stress conditions."""
    reg = pipeline.registry.summary()
    return {
        **reg,
        "target_fpr": PAPER_TARGET_FPR,
        "calibration_threshold_range": list(PAPER_CALIBRATION_THRESHOLD_RANGE),
        "stress_test_conditions": STRESS_TEST_SUITE,
    }


@app.post("/analyze")
async def analyze_image(
    image: UploadFile = File(..., description="PNG, JPG, or WEBP image (max 10 MB)"),
    reference_image: Optional[UploadFile] = File(None, description="Optional unattacked reference image for ASI"),
    expected_message: Optional[str] = Form(None, description="Optional expected message for Benchmark Check mode"),
    qa_json: Optional[str] = Form(None, description="Optional JSON list of {question, answer} for QSR"),
    run_stress_on_detected: bool = Form(False, description="Run Stage 3 forensics even if Stage 1 detects a watermark"),
) -> JSONResponse:
    """Analyze an uploaded image through Stage 1 (Detection), Stage 2 (Decoding), and Stage 3 (Fallback).

    Uploaded images are staged in an ephemeral temp file only if needed and always deleted before returning.
    """
    raw_bytes, filename, file_ext = await _read_and_validate_upload(image, "image")
    ref_bytes: Optional[bytes] = None
    if reference_image is not None and reference_image.filename:
        ref_bytes, _, _ = await _read_and_validate_upload(reference_image, "reference_image")

    qa_pairs = _parse_qa_json(qa_json)
    expected_clean = expected_message.strip() if expected_message and expected_message.strip() else None

    tmp_path: Optional[str] = None
    try:
        # Write transiently to enforce explicit post-processing deletion audit trail
        fd, tmp_path = tempfile.mkstemp(prefix="sealbench_", suffix=file_ext)
        with os.fdopen(fd, "wb") as f:
            f.write(raw_bytes)
        with open(tmp_path, "rb") as f:
            ephemeral_bytes = f.read()

        result = pipeline.analyze(
            raw_bytes=ephemeral_bytes,
            filename=filename,
            file_ext=file_ext,
            reference_bytes=ref_bytes,
            expected_message=expected_clean,
            qa_pairs=qa_pairs,
            run_stress_on_detected=run_stress_on_detected,
        )
        return JSONResponse(content=result)
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                logger.warning("Failed to remove temp file %s", tmp_path)


@app.post("/analyze/stream")
async def analyze_image_stream(
    image: UploadFile = File(..., description="PNG, JPG, or WEBP image (max 10 MB)"),
    reference_image: Optional[UploadFile] = File(None),
    expected_message: Optional[str] = Form(None),
    qa_json: Optional[str] = Form(None),
    run_stress_on_detected: bool = Form(False),
) -> StreamingResponse:
    """Same as /analyze, streaming NDJSON progress events (preprocessing -> detection -> decoding -> further_analysis -> complete)."""
    raw_bytes, filename, file_ext = await _read_and_validate_upload(image, "image")
    ref_bytes: Optional[bytes] = None
    if reference_image is not None and reference_image.filename:
        ref_bytes, _, _ = await _read_and_validate_upload(reference_image, "reference_image")

    qa_pairs = _parse_qa_json(qa_json)
    expected_clean = expected_message.strip() if expected_message and expected_message.strip() else None

    def event_generator():
        import queue

        q: "queue.Queue[Optional[Dict[str, Any]]]" = queue.Queue()
        tmp_path: Optional[str] = None

        def worker():
            nonlocal tmp_path
            try:
                fd, tmp_path = tempfile.mkstemp(prefix="sealbench_", suffix=file_ext)
                with os.fdopen(fd, "wb") as f:
                    f.write(raw_bytes)
                with open(tmp_path, "rb") as f:
                    ephemeral_bytes = f.read()

                def cb(step: str, message: str, extra: Dict[str, Any]):
                    q.put({"type": "progress", "step": step, "message": message, **extra})

                pipeline.analyze(
                    raw_bytes=ephemeral_bytes,
                    filename=filename,
                    file_ext=file_ext,
                    reference_bytes=ref_bytes,
                    expected_message=expected_clean,
                    qa_pairs=qa_pairs,
                    run_stress_on_detected=run_stress_on_detected,
                    progress_cb=cb,
                )
            except Exception as exc:
                logger.exception("Streaming analysis error")
                q.put({"type": "error", "message": str(exc)})
            finally:
                if tmp_path and os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass
                q.put(None)

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        while True:
            item = q.get()
            if item is None:
                break
            yield json.dumps(item) + "\n"

    return StreamingResponse(event_generator(), media_type="application/x-ndjson")


@app.post("/report/markdown")
async def export_markdown(payload: Dict[str, Any]) -> PlainTextResponse:
    """Convert an analysis JSON object into a downloadable Markdown report."""
    md = generate_markdown_report(payload)
    analysis_id = str(payload.get("analysis_id", "report"))[:8]
    return PlainTextResponse(
        content=md,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="sealbench-report-{analysis_id}.md"'},
    )


@app.post("/demo/watermark")
async def generate_demo_watermarked(
    image: UploadFile = File(...),
    method: str = Form("dwtDct", description="dwtDct, dwtDctSvd, or trustmark"),
    message: str = Form("sealbench"),
) -> StreamingResponse:
    """Test helper: embed a real watermark into an uploaded image and return PNG bytes."""
    raw_bytes, _, _ = await _read_and_validate_upload(image, "image")
    pil_img = ImageOps.exif_transpose(Image.open(io.BytesIO(raw_bytes))).convert("RGB")
    method_l = method.lower()
    try:
        if method_l == "trustmark":
            out_img = pipeline.registry.trustmark.encode_demo(pil_img, message)
        elif method_l == "dwtdct":
            out_img = pipeline.registry.dwt_dct.encode_demo(pil_img, message)
        elif method_l == "dwtdctsvd":
            out_img = pipeline.registry.dwt_dct_svd.encode_demo(pil_img, message)
        else:
            raise HTTPException(status_code=400, detail=f"Unsupported demo method '{method}'.")
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Watermark generator failed: {exc}")

    buf = io.BytesIO()
    out_img.save(buf, format="PNG")
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="image/png",
        headers={"Content-Disposition": f'attachment; filename="watermarked-{method_l}.png"'},
    )
