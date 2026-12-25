"""Unit and integration tests for the SealBench backend."""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from main import app
from sealbench.codec import (
    bit_accuracy,
    complete_message_recovery,
    decode_bits,
    encode_message,
    hamming74_decode,
    hamming74_encode,
)
from sealbench.metrics import (
    analyze_bit_stream_stats,
    compute_aursc,
    compute_obs_min,
    evaluate_qsr_reader_free,
    normalize_answer,
    score_qsr_answer,
)

client = TestClient(app)


def _make_textured_image(size: int = 256, seed: int = 123) -> Image.Image:
    """Create a realistic-looking textured RGB test image (DWT-DCT needs spatial variance)."""
    rng = np.random.default_rng(seed)
    base = np.zeros((size, size, 3), dtype=np.float32)
    yy, xx = np.indices((size, size))
    base[:, :, 0] = 110 + 60 * np.sin(xx / 18.0) + 25 * np.cos(yy / 23.0)
    base[:, :, 1] = 120 + 50 * np.cos(xx / 27.0) + 35 * np.sin(yy / 15.0)
    base[:, :, 2] = 135 + 45 * np.sin((xx + yy) / 21.0)
    noise = rng.normal(0.0, 12.0, size=base.shape)
    arr = np.clip(base + noise, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr)
    draw = ImageDraw.Draw(img)
    pad = max(12, size // 8)
    pad2 = max(24, size // 4)
    draw.rectangle([pad, pad, size - pad, size - pad - 8], outline=(240, 200, 90), width=4)
    draw.ellipse([pad2, pad2, size - pad2, size - pad2], outline=(90, 220, 240), width=3)
    return img


def _img_bytes(img: Image.Image, fmt: str = "PNG") -> bytes:
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def test_codec_roundtrip_short_and_long():
    short_msg = "leo hid fur"
    bits_s = encode_message(short_msg, message_class="short", capacity_bits=100)
    assert len(bits_s) == 100
    assert decode_bits(bits_s, message_class="short") == short_msg
    assert complete_message_recovery(decode_bits(bits_s, "short"), short_msg)

    long_msg = "kim moved a ladder on sunday"
    bits_l = encode_message(long_msg, message_class="long", capacity_bits=256)
    assert len(bits_l) == 256
    assert decode_bits(bits_l, message_class="long") == long_msg
    assert bit_accuracy(bits_l, bits_l) == 1.0


def test_hamming74_single_bit_correction():
    msg_bits = [1, 0, 1, 1, 0, 1, 0, 0]
    encoded = hamming74_encode(msg_bits)
    encoded[2] ^= 1
    encoded[9] ^= 1
    decoded, corrected = hamming74_decode(encoded)
    assert decoded == msg_bits
    assert corrected == 2


def test_qsr_scoring_rules_match_appendix_d2_table7():
    # Table 7 worked examples (p. 19)
    assert normalize_answer("Wanda.") == "wanda"
    assert score_qsr_answer("Wanda.", "wanda") == (1, True)
    assert score_qsr_answer("the Wanda", "wanda") == (1, True)
    assert score_qsr_answer("it was wanda", "wanda") == (1, False)
    assert score_qsr_answer("wanna", "wanda") == (0, False)
    assert score_qsr_answer("unknown", "wanda") == (0, False)
    assert score_qsr_answer("a green ladder", "ladder") == (1, False)
    assert score_qsr_answer("ladders", "ladder") == (0, False)
    assert score_qsr_answer("green", "ladder") == (0, False)

    # Reader-free baseline
    qa = [
        {"question": "who?", "answer": "wanda"},
        {"question": "what?", "answer": "ladder"},
    ]
    res = evaluate_qsr_reader_free("wanda moved the green ladder", qa)
    assert res["available"] is True
    assert res["score"] == 1.0


def test_aursc_and_obs_min():
    pts = [(0.05, 1.0), (0.10, 0.8), (0.20, 0.6)]
    aursc = compute_aursc(pts, budget=0.2)
    assert 0.8 < aursc < 0.9
    assert compute_obs_min(pts, budget=0.2) == 0.6
    assert compute_obs_min([(0.3, 0.2)], budget=0.2) is None


def test_bit_stream_honesty_stats():
    # Random bits shouldn't be classified as structured printable ASCII
    rng = np.random.default_rng(7)
    rand_bits = rng.integers(0, 2, size=64).tolist()
    stats = analyze_bit_stream_stats(rand_bits)
    assert stats["looks_structured"] is False

    # Actual ASCII text should be flagged as structured clue
    txt_bits = []
    for b in b"sealtest":
        for sh in (7, 6, 5, 4, 3, 2, 1, 0):
            txt_bits.append((b >> sh) & 1)
    assert analyze_bit_stream_stats(txt_bits)["looks_structured"] is True


def test_health_and_methods_endpoints():
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert data["demo_mode"] is True
    assert data["total_sealbench_methods"] == 15

    rm = client.get("/methods")
    assert rm.status_code == 200
    assert len(rm.json()["stress_test_conditions"]) == 18


def test_analyze_clean_image_honesty_and_stage3():
    img = _make_textured_image(256, seed=99)
    raw = _img_bytes(img, "PNG")
    r = client.post(
        "/analyze",
        files={"image": ("clean.png", raw, "image/png")},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["privacy"]["uploaded_image_deleted"] is True
    assert body["demo_mode"] is True
    assert body["stage1_detection"]["verdict_code"] in {"not_detected", "uncertain"}
    assert body["stage2_decoding"]["asi"]["available"] is False
    assert body["stage2_decoding"]["qsr"]["available"] is False
    # Stage 3 must run on clean / undetected image
    s3 = body["stage3_fallback"]
    assert s3["executed"] is True
    assert s3["lsb"]["images"]["bit0_rgb"].startswith("data:image/png;base64,")
    assert s3["fft"]["image"].startswith("data:image/png;base64,")
    assert len(s3["stress_tests"]["conditions"]) == 18
    # Markdown export works
    md_resp = client.post("/report/markdown", json=body)
    assert md_resp.status_code == 200
    assert "SEALBENCH Analysis Report" in md_resp.text


def test_analyze_dwtdct_watermarked_image_reference_mode():
    clean = _make_textured_image(512, seed=42)
    clean_bytes = _img_bytes(clean, "PNG")

    # Embed a real DWT-DCT watermark via /demo/watermark
    wm_resp = client.post(
        "/demo/watermark",
        files={"image": ("clean.png", clean_bytes, "image/png")},
        data={"method": "dwtDct", "message": "sealtest"},
    )
    if wm_resp.status_code == 503:
        # imwatermark not installed in environment
        return
    assert wm_resp.status_code == 200, wm_resp.text
    wm_bytes = wm_resp.content

    qa = [{"question": "what tag?", "answer": "sealtest"}]
    r = client.post(
        "/analyze",
        files={
            "image": ("wm.png", wm_bytes, "image/png"),
            "reference_image": ("clean.png", clean_bytes, "image/png"),
        },
        data={
            "expected_message": "sealtest",
            "qa_json": json.dumps(qa),
            "run_stress_on_detected": "true",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["stage1_detection"]["verdict"] == "Watermarked"
    assert body["stage2_decoding"]["performed"] is True
    assert body["stage2_decoding"]["bit_accuracy"] >= 0.85
    # Reference image enables real ASI computation
    assert body["stage2_decoding"]["asi"]["available"] is True
    assert body["stage2_decoding"]["asi"]["rmse"] > 0.0
    # QA metadata enables QSR computation
    assert body["stage2_decoding"]["qsr"]["available"] is True


def test_analyze_stream_emits_progress_steps():
    img = _make_textured_image(128, seed=11)
    raw = _img_bytes(img, "JPEG")
    with client.stream("POST", "/analyze/stream", files={"image": ("t.jpg", raw, "image/jpeg")}) as resp:
        assert resp.status_code == 200
        events = [json.loads(line) for line in resp.iter_lines() if line.strip()]
    steps = [e.get("step") for e in events if e.get("type") == "progress"]
    assert "preprocessing" in steps
    assert "detection" in steps
    assert "decoding" in steps
    assert "further_analysis" in steps
    assert "complete" in steps


def test_reject_invalid_upload():
    r = client.post("/analyze", files={"image": ("notes.txt", b"hello world", "text/plain")})
    assert r.status_code == 400

    # Fake PNG extension with non-PNG bytes
    r2 = client.post("/analyze", files={"image": ("fake.png", b"not an image", "image/png")})
    assert r2.status_code == 400


def test_analyze_trustmark_roundtrip_if_cached():
    clean = _make_textured_image(256, seed=77)
    clean_bytes = _img_bytes(clean, "PNG")

    wm_resp = client.post(
        "/demo/watermark",
        files={"image": ("clean.png", clean_bytes, "image/png")},
        data={"method": "trustmark", "message": "seal"},
    )
    if wm_resp.status_code == 503:
        # TrustMark weights not cached in offline env
        return
    assert wm_resp.status_code == 200, wm_resp.text

    r = client.post(
        "/analyze",
        files={
            "image": ("tm.png", wm_resp.content, "image/png"),
            "reference_image": ("clean.png", clean_bytes, "image/png"),
        },
        data={"expected_message": "seal"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["stage1_detection"]["verdict"] == "Watermarked"
    assert body["stage2_decoding"]["decoder_id"] == "trustmark"
    assert body["stage2_decoding"]["decoded_message"] == "seal"
    assert body["stage2_decoding"]["asi"]["available"] is True
