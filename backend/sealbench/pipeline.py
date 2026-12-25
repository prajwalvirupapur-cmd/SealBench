"""End-to-end SealBench analysis pipeline (Preprocessing -> Detection -> Decoding -> Further Analysis)."""

from __future__ import annotations

import hashlib
import io
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from PIL import Image, ImageOps

from .codec import complete_message_recovery, encode_message
from .config import (
    PAPER_CALIBRATION_THRESHOLD_RANGE,
    PAPER_TARGET_FPR,
    UNCERTAIN_BIT_ACC_LOW,
    UNCERTAIN_STABILITY_LOW,
    WATERMARKED_BIT_ACC_THRESHOLD,
    WATERMARKED_STABILITY_HIGH,
)
from .decoders import DecoderRegistry, DecoderResult
from .forensics import inspect_frequency_spectrum, inspect_lsb_planes, run_stress_tests
from .metadata import inspect_all_metadata
from .metrics import ASIEvaluator, evaluate_qsr_with_llm

ProgressCallback = Optional[Callable[[str, str, Dict[str, Any]], None]]


def _emit(cb: ProgressCallback, step: str, message: str, extra: Optional[Dict[str, Any]] = None) -> None:
    if cb is not None:
        cb(step, message, extra or {})


class SealBenchPipeline:
    """Orchestrates Stage 1 (Detection), Stage 2 (Decoding), and Stage 3 (Fallback Forensics)."""

    def __init__(self) -> None:
        self.registry = DecoderRegistry()
        self.asi = ASIEvaluator()

    def analyze(
        self,
        raw_bytes: bytes,
        filename: str,
        file_ext: str,
        reference_bytes: Optional[bytes] = None,
        expected_message: Optional[str] = None,
        qa_pairs: Optional[List[Dict[str, str]]] = None,
        run_stress_on_detected: bool = False,
        progress_cb: ProgressCallback = None,
    ) -> Dict[str, Any]:
        started_at = time.perf_counter()
        analysis_id = str(uuid.uuid4())
        sha256_hash = hashlib.sha256(raw_bytes).hexdigest()

        # ── Step 1: Preprocessing ──────────────────────────────────────────
        _emit(progress_cb, "preprocessing", "Validating image headers, EXIF orientation, and color channels…")
        pil_raw = Image.open(io.BytesIO(raw_bytes))
        original_format = pil_raw.format or file_ext.lstrip(".").upper()
        original_mode = pil_raw.mode
        exif_info_dict = dict(pil_raw.info) if hasattr(pil_raw, "info") else {}

        # Preserve raw exif object for metadata inspection before transposing/converting
        pil_for_meta = pil_raw.copy()
        pil_for_meta.info = exif_info_dict
        pil_rgb = ImageOps.exif_transpose(pil_raw).convert("RGB")
        width, height = pil_rgb.size

        ref_rgb: Optional[Image.Image] = None
        if reference_bytes:
            ref_raw = Image.open(io.BytesIO(reference_bytes))
            ref_rgb = ImageOps.exif_transpose(ref_raw).convert("RGB")

        image_summary = {
            "filename": filename,
            "format": original_format,
            "mode": original_mode,
            "width": width,
            "height": height,
            "size_bytes": len(raw_bytes),
            "sha256": sha256_hash,
            "has_reference_image": ref_rgb is not None,
            "has_expected_message": bool(expected_message),
            "has_qa_pairs": bool(qa_pairs),
        }
        _emit(
            progress_cb,
            "preprocessing",
            f"Prepared {width}×{height} {original_format} image ({len(raw_bytes) / 1024:.1f} KB).",
            {"image": image_summary},
        )

        # ── Step 2: Stage 1 — Detection ────────────────────────────────────
        reg_summary = self.registry.summary()
        _emit(
            progress_cb,
            "detection",
            "Running connected SealBench/public watermark detectors (TrustMark & DWT-DCT)…",
        )

        tm_res: DecoderResult = self.registry.trustmark.decode(pil_rgb, expected_text=expected_message)
        dwt_res: DecoderResult = self.registry.dwt_dct.decode(pil_rgb, expected_text=expected_message)
        dwt_svd_res: DecoderResult = self.registry.dwt_dct_svd.decode(pil_rgb, expected_text=expected_message)

        all_decoder_results = [tm_res, dwt_res, dwt_svd_res]
        baseline_map: Dict[str, Dict[str, Any]] = {}
        for r in all_decoder_results:
            d = r.to_dict()
            d["_raw_bits"] = r.raw_bits
            baseline_map[r.decoder_id] = d

        # Determine Stage 1 verdict using transparent, honest rules
        verdict = "Not detected by SealBench"
        verdict_code = "not_detected"
        primary_decoder: Optional[DecoderResult] = None
        verdict_reasons: List[str] = []

        if tm_res.detected and tm_res.status == "decoded":
            verdict = "Watermarked"
            verdict_code = "watermarked"
            primary_decoder = tm_res
            verdict_reasons.append(
                f"TrustMark (a SealBench post-hoc method) verified an embedded watermark payload."
            )
        elif expected_message and (
            (dwt_res.bit_accuracy_vs_expected or 0.0) >= WATERMARKED_BIT_ACC_THRESHOLD
            or (dwt_svd_res.bit_accuracy_vs_expected or 0.0) >= WATERMARKED_BIT_ACC_THRESHOLD
        ):
            best = max(
                [dwt_res, dwt_svd_res],
                key=lambda r: r.bit_accuracy_vs_expected or 0.0,
            )
            verdict = "Watermarked"
            verdict_code = "watermarked"
            primary_decoder = best
            verdict_reasons.append(
                f"{best.name} matched the supplied expected message with bit accuracy "
                f"{best.bit_accuracy_vs_expected:.3f} (≥ {WATERMARKED_BIT_ACC_THRESHOLD:.2f}, "
                f"upper bound of paper's 1% FPR range {PAPER_CALIBRATION_THRESHOLD_RANGE[0]}–{PAPER_CALIBRATION_THRESHOLD_RANGE[1]})."
            )
        elif expected_message and (
            (dwt_res.bit_accuracy_vs_expected or 0.0) >= UNCERTAIN_BIT_ACC_LOW
            or (dwt_svd_res.bit_accuracy_vs_expected or 0.0) >= UNCERTAIN_BIT_ACC_LOW
        ):
            best = max(
                [dwt_res, dwt_svd_res],
                key=lambda r: r.bit_accuracy_vs_expected or 0.0,
            )
            verdict = "Uncertain"
            verdict_code = "uncertain"
            primary_decoder = best
            verdict_reasons.append(
                f"{best.name} scored {best.bit_accuracy_vs_expected:.3f} against the expected message, "
                f"falling inside the borderline band [{UNCERTAIN_BIT_ACC_LOW:.2f}, {WATERMARKED_BIT_ACC_THRESHOLD:.2f})."
            )
        elif dwt_res.status == "clue_only" or dwt_svd_res.status == "clue_only":
            clue_dec = dwt_res if dwt_res.status == "clue_only" else dwt_svd_res
            verdict = "Uncertain"
            verdict_code = "uncertain"
            primary_decoder = clue_dec
            verdict_reasons.append(
                f"{clue_dec.name} blind extraction returned structured printable ASCII bytes, "
                "which is treated as an unverified clue pending stress-test stability."
            )
        else:
            checked_names = [r.name for r in all_decoder_results if r.available]
            unavailable_names = [r.name for r in all_decoder_results if not r.available]
            if checked_names:
                verdict_reasons.append(
                    f"Connected decoders ({', '.join(checked_names)}) found no verified watermark signal."
                )
            if unavailable_names:
                verdict_reasons.append(
                    f"Unavailable decoders skipped: {', '.join(unavailable_names)}."
                )
            verdict_reasons.append(
                "14 other SealBench benchmark methods (weights/keys/codebooks) are not connected, "
                "so this result does NOT prove that no watermark exists."
            )

        _emit(
            progress_cb,
            "detection",
            f"Stage 1 verdict: {verdict}.",
            {"verdict": verdict, "verdict_code": verdict_code},
        )

        # ── Step 3: Stage 2 — Decoding & Metrics ───────────────────────────
        _emit(progress_cb, "decoding", "Extracting payload, bit-level reliability, and SealBench metrics (ASI, QSR)…")

        # ASI (Section 4.C): requires an unattacked reference image
        asi_result: Dict[str, Any]
        if ref_rgb is not None:
            asi_result = {
                "available": True,
                **self.asi.compute(ref_rgb, pil_rgb),
                "note": "Computed between uploaded image and supplied unattacked reference image.",
            }
        else:
            asi_result = {
                "available": False,
                "asi_lpips": None,
                "one_minus_ssim": None,
                "rmse": None,
                "reason": (
                    "Single-image upload has no unattacked reference image. "
                    "ASI (LPIPS-AlexNet) is computed per attack in Stage 3d stress testing, "
                    "or supply a reference image in Reference Check mode."
                ),
            }

        # Stage 2 decoding payload block
        decoding_block: Dict[str, Any]
        if verdict_code == "watermarked" and primary_decoder is not None:
            decoded_text = primary_decoder.decoded_text
            # Complete message recovery requires ground-truth message
            exact_rec: Optional[bool] = None
            if expected_message and decoded_text is not None:
                exact_rec = complete_message_recovery(decoded_text, expected_message)
            # QSR (Appendix D.2): requires stored questions + gold answers
            qsr_result = evaluate_qsr_with_llm(decoded_text or "", qa_pairs or [])

            # Bit-level reliability summary
            bits_list = primary_decoder.raw_bits
            bit_cells = [
                {
                    "index": idx,
                    "bit": int(bool(b)),
                    "status": "verified_bch" if primary_decoder.decoder_id == "trustmark" else "extracted",
                }
                for idx, b in enumerate(bits_list[:256])
            ]
            decoding_block = {
                "performed": True,
                "decoder_id": primary_decoder.decoder_id,
                "decoder_name": primary_decoder.name,
                "decoded_message": decoded_text,
                "is_clue_only": primary_decoder.is_clue_only,
                "confidence": primary_decoder.confidence,
                "confidence_note": (
                    "TrustMark returns BCH-verified boolean presence rather than a calibrated probability."
                    if primary_decoder.decoder_id == "trustmark"
                    else "Fractional bit agreement against supplied expected message."
                ),
                "bit_accuracy": primary_decoder.bit_accuracy_vs_expected,
                "bit_accuracy_note": (
                    "True bit accuracy requires a known ground-truth message or identity codebook."
                    if primary_decoder.bit_accuracy_vs_expected is None
                    else "Computed directly against supplied expected message."
                ),
                "complete_message_recovery": exact_rec,
                "asi": asi_result,
                "qsr": qsr_result,
                "bit_count": len(bits_list),
                "bit_reliability_grid": bit_cells,
                "notes": primary_decoder.notes,
            }
        else:
            qsr_result = evaluate_qsr_with_llm("", qa_pairs or [])
            decoding_block = {
                "performed": False,
                "reason": (
                    "Stage 2 message decoding is skipped when Stage 1 does not return 'Watermarked'."
                    if verdict_code == "not_detected"
                    else "Signal is Uncertain — see Stage 3 unverified clues and stress-test stability below."
                ),
                "candidate_clue": (
                    {
                        "decoder_name": primary_decoder.name,
                        "text_clue": primary_decoder.decoded_text,
                        "label": "unverified_clue_not_decoded_content",
                        "notes": primary_decoder.notes,
                    }
                    if primary_decoder is not None and primary_decoder.decoded_text
                    else None
                ),
                "asi": asi_result,
                "qsr": qsr_result,
            }

        # ── Step 4: Stage 3 — Fallback Analysis ────────────────────────────
        run_fallback = (verdict_code != "watermarked") or run_stress_on_detected
        fallback_block: Dict[str, Any]
        if run_fallback:
            _emit(
                progress_cb,
                "further_analysis",
                "Inspecting EXIF/XMP/C2PA metadata, LSB bit-planes, and 2D FFT spectrum…",
            )
            metadata_res = inspect_all_metadata(pil_for_meta, raw_bytes, file_ext)
            lsb_res = inspect_lsb_planes(pil_rgb)
            fft_res = inspect_frequency_spectrum(pil_rgb)

            _emit(
                progress_cb,
                "further_analysis",
                "Running 18 SealBench Table 5 stress tests with LPIPS-AlexNet ASI…",
            )
            connected_list = self.registry.connected_decoders()
            stress_res = run_stress_tests(
                pil_rgb,
                connected_list,
                baseline_map,
                self.asi,
                expected_text=expected_message,
            )

            # Honesty refinement: if metadata has strong C2PA/AI provenance clues and verdict was Not detected,
            # surface it clearly as a clue while keeping pixel-level verdict honest (do NOT upgrade to Watermarked!).
            if verdict_code == "not_detected" and metadata_res.get("c2pa", {}).get("present"):
                verdict_reasons.append(
                    "Note: C2PA Content Credentials were found in file metadata (provenance clue only, "
                    "not a pixel-level watermark detected by SealBench)."
                )

            # If blind DWT-DCT was "Uncertain" only due to printable ASCII, check stress stability
            if verdict_code == "uncertain" and primary_decoder is not None and primary_decoder.is_clue_only:
                stab_entry = next(
                    (s for s in stress_res["summary_by_decoder"] if s["decoder_id"] == primary_decoder.decoder_id),
                    None,
                )
                if stab_entry and (stab_entry["mean_bit_stability"] or 0.0) >= WATERMARKED_STABILITY_HIGH:
                    verdict_reasons.append(
                        f"Stress test check: {primary_decoder.name} bits stayed "
                        f"{stab_entry['mean_bit_stability'] * 100:.1f}% stable across attacks — "
                        "still labelled Uncertain because no cryptographic checksum or codebook is available."
                    )
                elif stab_entry and (stab_entry["mean_bit_stability"] or 0.0) < UNCERTAIN_STABILITY_LOW:
                    verdict_reasons.append(
                        f"Stress test check: {primary_decoder.name} bits dropped to "
                        f"{(stab_entry['mean_bit_stability'] or 0.0) * 100:.1f}% stability under attack, "
                        "suggesting the printable ASCII string may be coincidental."
                    )

            fallback_block = {
                "executed": True,
                "public_decoders": [r.to_dict() for r in all_decoder_results],
                "metadata": metadata_res,
                "lsb": lsb_res,
                "fft": fft_res,
                "stress_tests": stress_res,
                "honesty_note": (
                    "Stage 3 checks (metadata, LSB planes, FFT spectrum, and blind public extractors) "
                    "provide forensic clues only. Unknown watermarking schemes may carry unrecoverable payloads."
                ),
            }
        else:
            # Still inspect metadata concisely so users get full provenance context
            metadata_res = inspect_all_metadata(pil_for_meta, raw_bytes, file_ext)
            fallback_block = {
                "executed": False,
                "reason": "Skipped full fallback forensics because Stage 1 returned 'Watermarked'.",
                "public_decoders": [r.to_dict() for r in all_decoder_results],
                "metadata": metadata_res,
                "lsb": None,
                "fft": None,
                "stress_tests": None,
            }

        # Clean summary of what was checked & found nothing (honesty rule)
        found_nothing_methods = [
            r.name for r in all_decoder_results if r.available and not r.detected
        ]
        not_connected_methods = [
            m["name"] for m in reg_summary["sealbench_methods"] if not m["connected"]
        ]

        elapsed_ms = int((time.perf_counter() - started_at) * 1000)

        result = {
            "analysis_id": analysis_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "processing_time_ms": elapsed_ms,
            "privacy": {
                "uploaded_image_deleted": True,
                "note": "Uploaded image bytes were processed transiently and discarded immediately after analysis.",
            },
            "demo_mode": reg_summary["demo_mode"],
            "demo_reason": reg_summary["demo_reason"],
            "image": image_summary,
            "stage1_detection": {
                "verdict": verdict,
                "verdict_code": verdict_code,
                "reasons": verdict_reasons,
                "calibration_info": {
                    "target_fpr": PAPER_TARGET_FPR,
                    "paper_threshold_range": list(PAPER_CALIBRATION_THRESHOLD_RANGE),
                    "app_uncertain_band": [UNCERTAIN_BIT_ACC_LOW, WATERMARKED_BIT_ACC_THRESHOLD],
                    "note": (
                        "SealBench calibrates per-method thresholds τ at 1% FPR on pooled unwatermarked "
                        "and attacked-unwatermarked negatives (binary rule: score > τ). The PDF reports "
                        "the 7 sentence-capable post-hoc thresholds lie in [0.57, 0.65]. The 'Uncertain' "
                        "band is an app-level convention because the paper does not define a 3-class threshold."
                    ),
                },
                "methods_checked": [r.to_dict() for r in all_decoder_results],
                "methods_found_nothing": found_nothing_methods,
                "methods_not_connected": not_connected_methods,
                "connected_sealbench_count": reg_summary["connected_sealbench_count"],
                "total_sealbench_methods": reg_summary["total_sealbench_methods"],
            },
            "stage2_decoding": decoding_block,
            "stage3_fallback": fallback_block,
            "protocol_assumptions": [
                "Only publicly installable decoders (TrustMark if downloaded, invisible-watermark DWT-DCT / DWT-DCT-SVD) are active; the other 14 SealBench methods require unreleased private weights, keys, or identity codebooks.",
                "Single-image uploads lack an unattacked reference image, so single-image ASI is N/A unless supplied. Stage 3d computes real LPIPS-AlexNet ASI for every stress-tested copy against the uploaded image.",
                "QSR requires ground-truth stored questions, gold answers, and a frozen LLM reader (primary: Qwen2.5-7B-Instruct). Without QA metadata, QSR is honestly reported as N/A.",
                "5-bit/char alphabet ordering assumed as `a–z .,'-?` (indices 0–31); exact table order was not printed in the PDF.",
                "Decision verdict 'Uncertain' is an app-level state; the paper defines binary accept/reject (score > τ at 1% FPR).",
            ],
        }

        _emit(progress_cb, "complete", f"Analysis complete in {elapsed_ms} ms.", {"result": result})
        return result


def generate_markdown_report(result: Dict[str, Any]) -> str:
    """Generate a clean, honest Markdown report from an analysis JSON result."""
    img = result.get("image", {})
    s1 = result.get("stage1_detection", {})
    s2 = result.get("stage2_decoding", {})
    s3 = result.get("stage3_fallback", {})
    meta = s3.get("metadata") or {}
    stress = s3.get("stress_tests") or {}

    lines = [
        f"# SEALBENCH Analysis Report",
        "",
        f"- **Analysis ID:** `{result.get('analysis_id', 'n/a')}`",
        f"- **Timestamp (UTC):** {result.get('timestamp', 'n/a')}",
        f"- **Processing Time:** {result.get('processing_time_ms', 0)} ms",
        f"- **Demo Mode:** {'Yes — ' + result.get('demo_reason', '') if result.get('demo_mode') else 'No'}",
        f"- **Privacy:** Uploaded image deleted after processing.",
        "",
        "## Input Image",
        f"- **Filename:** `{img.get('filename', 'unknown')}`",
        f"- **Format / Mode:** {img.get('format')} / {img.get('mode')}",
        f"- **Dimensions:** {img.get('width')} × {img.get('height')} px",
        f"- **Size:** {(img.get('size_bytes', 0) / 1024):.1f} KB",
        f"- **SHA-256:** `{img.get('sha256', '')}`",
        "",
        "## Stage 1 — Detection Verdict",
        f"### Verdict: **{s1.get('verdict', 'Unknown')}**",
        "",
    ]
    for r in s1.get("reasons", []):
        lines.append(f"- {r}")

    if s1.get("methods_found_nothing"):
        lines.append(f"- **Methods that found nothing:** {', '.join(s1['methods_found_nothing'])}")
    lines.append(
        f"- **Not connected (no weights/keys/codebooks):** {len(s1.get('methods_not_connected', []))} / "
        f"{s1.get('total_sealbench_methods', 15)} SealBench methods"
    )
    lines.append("")

    lines.append("## Stage 2 — Decoding & Metrics")
    if s2.get("performed"):
        lines.extend([
            f"- **Decoder:** {s2.get('decoder_name')}",
            f"- **Decoded Message:** `{s2.get('decoded_message')}`",
            f"- **Confidence:** {s2.get('confidence') if s2.get('confidence') is not None else 'N/A (boolean BCH verified)'}",
            f"- **Bit Accuracy:** {s2.get('bit_accuracy') if s2.get('bit_accuracy') is not None else 'N/A (no ground truth)'}",
            f"- **ASI (vs. unattacked reference):** {s2.get('asi', {}).get('asi_lpips') if s2.get('asi', {}).get('available') else 'N/A (requires reference image)'}",
            f"- **QSR:** {s2.get('qsr', {}).get('score') if s2.get('qsr', {}).get('available') else 'N/A (requires stored QA metadata)'}",
        ])
    else:
        lines.append(f"- {s2.get('reason', 'Skipped.')}")
        clue = s2.get("candidate_clue")
        if clue:
            lines.append(f"- **Unverified clue (NOT decoded content):** `{clue.get('text_clue')}` ({clue.get('decoder_name')})")
    lines.append("")

    lines.append("## Stage 3 — Metadata & Forensics (Clues Only)")
    lines.append(f"- **C2PA present:** {'Yes (metadata clue)' if meta.get('c2pa', {}).get('present') else 'No manifest/markers detected'}")
    lines.append(f"- **EXIF/text clues:** {', '.join(meta.get('exif', {}).get('clues', [])) or 'None flagged'}")
    lines.append(f"- **XMP clues:** {', '.join(meta.get('xmp', {}).get('clues', [])) or 'None flagged'}")
    lines.append("")

    if s3.get("lsb"):
        lines.append("### LSB Plane Statistics (Clue Only)")
        for c in s3["lsb"].get("clues", []):
            lines.append(f"- {c}")
        lines.append("")

    if s3.get("fft"):
        lines.append("### 2D FFT Frequency Spectrum (Clue Only)")
        for c in s3["fft"].get("clues", []):
            lines.append(f"- {c}")
        lines.append("")

    if stress and stress.get("conditions"):
        lines.append("### Stress-Test Stability (SealBench Table 5)")
        lines.append(f"- **Distortion Metric:** {stress.get('asi_metric')}")
        for sig in stress.get("stable_signals", []):
            lines.append(f"- {sig}")
        lines.append("")
        lines.append("| Attack | ASI (LPIPS) | 1-SSIM | RMSE | Decoder Summary |")
        lines.append("| --- | ---: | ---: | ---: | --- |")
        for cond in stress["conditions"]:
            asi_str = f"{cond['asi_lpips']:.4f}" if cond.get("asi_lpips") is not None else "N/A"
            dec_parts = []
            for did, dinfo in cond.get("decoders", {}).items():
                stab = dinfo.get("bit_stability_vs_original")
                stab_str = f" (stab {stab*100:.0f}%)" if stab is not None else ""
                dec_parts.append(f"{did}: {'HIT' if dinfo['detected'] else 'miss'}{stab_str}")
            lines.append(
                f"| {cond['label']} | {asi_str} | {cond['one_minus_ssim']:.4f} | {cond['rmse']:.4f} | {'; '.join(dec_parts)} |"
            )
        lines.append("")

    lines.append("## Honesty Disclaimer & Assumptions")
    lines.append("- Never interpret a non-detection as proof that no watermark exists.")
    for a in result.get("protocol_assumptions", []):
        lines.append(f"- {a}")
    lines.append("")
    return "\n".join(lines)
