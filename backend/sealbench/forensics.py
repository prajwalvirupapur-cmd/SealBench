"""Stage 3 forensics: LSB plane inspection, 2D FFT frequency spectrum, and Table 5 stress-testing."""

from __future__ import annotations

import base64
import io
import math
from typing import Any, Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageFilter
from scipy.stats import chisquare

from .config import STRESS_TEST_SUITE
from .decoders import BaseDecoder
from .metrics import ASIEvaluator, bit_agreement, compute_aursc, compute_obs_min


def _arr_to_png_data_url(arr: np.ndarray) -> str:
    """Convert uint8 grayscale or RGB numpy array to a compact base64 PNG data URL."""
    img = Image.fromarray(arr.astype(np.uint8))
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def _apply_plasma_colormap(norm_0_1: np.ndarray) -> np.ndarray:
    """Map [0, 1] float array to RGB uint8 using OpenCV TURBO colormap."""
    u8 = np.clip(norm_0_1 * 255.0, 0, 255).astype(np.uint8)
    bgr = cv2.applyColorMap(u8, cv2.COLORMAP_TURBO)
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)


def inspect_lsb_planes(pil_img: Image.Image, max_preview_side: int = 512) -> Dict[str, Any]:
    """Extract LSB bit-planes (bits 0–2) and statistical randomness clues."""
    rgb = np.asarray(pil_img.convert("RGB"), dtype=np.uint8)

    def _resize_for_preview(arr: np.ndarray) -> np.ndarray:
        h, w = arr.shape[:2]
        if max(h, w) <= max_preview_side:
            return arr
        scale = max_preview_side / float(max(h, w))
        nw, nh = max(32, int(round(w * scale))), max(32, int(round(h * scale)))
        return cv2.resize(arr, (nw, nh), interpolation=cv2.INTER_NEAREST)

    # Bit 0 planes (compute stats at full native resolution)
    bit0_rgb = (rgb & 1) * 255
    bit0_r = bit0_rgb[:, :, 0]
    bit0_g = bit0_rgb[:, :, 1]
    bit0_b = bit0_rgb[:, :, 2]
    bit1_rgb = ((rgb >> 1) & 1) * 255
    bit2_rgb = ((rgb >> 2) & 1) * 255

    flat0 = (rgb & 1).ravel()
    ones = int(np.sum(flat0))
    total = int(flat0.size)
    zeros = total - ones
    ones_ratio = ones / total if total else 0.5
    p1 = max(1e-12, ones_ratio)
    p0 = max(1e-12, 1.0 - ones_ratio)
    entropy = -(p1 * math.log2(p1) + p0 * math.log2(p0))

    # Pairs-of-Values (PoV) chi-square test across grayscale values (simple stego clue)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    hist = np.bincount(gray.ravel(), minlength=256).astype(np.float64)
    even = hist[0::2]
    odd = hist[1::2]
    pair_sum = even + odd
    valid = pair_sum >= 10
    if int(np.sum(valid)) >= 16:
        expected = pair_sum[valid] / 2.0
        obs = even[valid]
        # High p-value indicates unusually equalized even/odd pairs (possible LSB replacement)
        stat = float(np.sum(((obs - expected) ** 2) / (expected + 1e-12)))
        pov_norm = stat / float(np.sum(valid))
    else:
        pov_norm = 0.0

    # Per-channel LSB balance
    ch_stats = {}
    for idx, ch_name in enumerate(("red", "green", "blue")):
        bits = (rgb[:, :, idx] & 1).ravel()
        ratio = float(np.mean(bits))
        ch_stats[ch_name] = round(ratio, 4)

    clues: List[str] = []
    if abs(ones_ratio - 0.5) < 0.0015 and entropy > 0.99999:
        clues.append(
            "LSB bit-0 balance is extraordinarily close to 50/50 (uniformly distributed). "
            "Could reflect dense LSB embedding, sensor noise, or random dithering (clue only)."
        )
    if 0.0 < pov_norm < 1.2:
        clues.append(
            f"Even/odd pixel histogram pairs are closely balanced (normalized χ²={pov_norm:.2f}), "
            "which can occur with LSB replacement or noisy textures (clue only)."
        )
    if not clues:
        clues.append(
            "No strong statistical LSB anomaly flagged; note that modern robust watermarks "
            "(frequency/neural) rarely leave obvious LSB artifacts."
        )

    return {
        "images": {
            "bit0_rgb": _arr_to_png_data_url(_resize_for_preview(bit0_rgb)),
            "bit0_r": _arr_to_png_data_url(_resize_for_preview(bit0_r)),
            "bit0_g": _arr_to_png_data_url(_resize_for_preview(bit0_g)),
            "bit0_b": _arr_to_png_data_url(_resize_for_preview(bit0_b)),
            "bit1_rgb": _arr_to_png_data_url(_resize_for_preview(bit1_rgb)),
            "bit2_rgb": _arr_to_png_data_url(_resize_for_preview(bit2_rgb)),
        },
        "stats": {
            "bit0_ones_ratio": round(float(ones_ratio), 5),
            "bit0_entropy": round(float(entropy), 6),
            "pov_chi2_per_bin": round(float(pov_norm), 3),
            "channel_ones_ratio": ch_stats,
        },
        "clues": clues,
        "label": "visual_clue_only",
    }


def inspect_frequency_spectrum(pil_img: Image.Image, size: int = 512) -> Dict[str, Any]:
    """Compute 2D FFT log-magnitude spectrum and azimuthal power profile."""
    gray = np.asarray(pil_img.convert("L"), dtype=np.float32)
    h, w = gray.shape
    if max(h, w) > size:
        scale = size / float(max(h, w))
        nw, nh = max(64, int(round(w * scale))), max(64, int(round(h * scale)))
        gray = cv2.resize(gray, (nw, nh), interpolation=cv2.INTER_AREA)

    # Apply Hann window to reduce border spectral leakage
    wy = np.hanning(gray.shape[0])[:, None]
    wx = np.hanning(gray.shape[1])[None, :]
    windowed = (gray - float(np.mean(gray))) * (wy * wx)

    fft = np.fft.fftshift(np.fft.fft2(windowed))
    mag = np.log1p(np.abs(fft))
    mag_min, mag_max = float(np.min(mag)), float(np.max(mag))
    norm = (mag - mag_min) / (mag_max - mag_min + 1e-12)

    spectrum_rgb = _apply_plasma_colormap(norm)

    # Azimuthally averaged radial energy profile
    cy, cx = mag.shape[0] // 2, mag.shape[1] // 2
    yy, xx = np.indices(mag.shape)
    rr = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2)
    max_r = min(cy, cx)
    bins = np.linspace(0, max_r, 32)
    radial_profile: List[Dict[str, float]] = []
    for i in range(len(bins) - 1):
        mask = (rr >= bins[i]) & (rr < bins[i + 1])
        if np.any(mask):
            radial_profile.append(
                {
                    "radius_norm": round(float(((bins[i] + bins[i + 1]) / 2.0) / max_r), 3),
                    "mean_log_mag": round(float(np.mean(mag[mask])), 3),
                }
            )

    # High-frequency spike check (ignore center DC region and exact cardinal axes)
    outer_mask = rr > (0.18 * max_r)
    axis_mask = (np.abs(yy - cy) > 2) & (np.abs(xx - cx) > 2)
    inspect_mask = outer_mask & axis_mask
    vals = mag[inspect_mask]
    median_val = float(np.median(vals)) if vals.size else 0.0
    mad_val = float(np.median(np.abs(vals - median_val))) + 1e-6
    z_scores = (mag - median_val) / (1.4826 * mad_val)
    spike_count = int(np.sum((z_scores > 6.0) & inspect_mask))
    peak_z = float(np.max(z_scores[inspect_mask])) if np.any(inspect_mask) else 0.0

    # High-freq vs mid-freq ratio
    mid_mask = (rr >= 0.2 * max_r) & (rr < 0.5 * max_r)
    hi_mask = rr >= 0.65 * max_r
    mid_energy = float(np.mean(mag[mid_mask])) if np.any(mid_mask) else 0.0
    hi_energy = float(np.mean(mag[hi_mask])) if np.any(hi_mask) else 0.0
    hi_to_mid = hi_energy / (mid_energy + 1e-6)

    clues: List[str] = []
    if spike_count >= 4:
        clues.append(
            f"Detected {spike_count} isolated high-frequency spectral spikes (max z={peak_z:.1f}). "
            "Could indicate periodic resampling, JPEG block grid, diffusion artifacts, or a frequency-domain mark (clue only)."
        )
    else:
        clues.append(
            "Frequency spectrum shows smooth natural falloff without strong isolated off-axis spikes "
            "(clue only; does not rule out spread-spectrum or neural watermarks)."
        )

    return {
        "image": _arr_to_png_data_url(spectrum_rgb),
        "radial_profile": radial_profile,
        "stats": {
            "off_axis_spike_count": spike_count,
            "peak_z_score": round(peak_z, 2),
            "high_to_mid_freq_ratio": round(hi_to_mid, 3),
        },
        "clues": clues,
        "label": "visual_clue_only",
    }


def apply_attack(pil_img: Image.Image, spec: Dict[str, Any]) -> Image.Image:
    """Apply a single SealBench Table 5 attack condition."""
    img = pil_img.convert("RGB")
    w, h = img.size
    attack = spec["attack"]
    val = spec["value"]

    if attack == "jpeg":
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=int(val))
        buf.seek(0)
        return Image.open(buf).convert("RGB")

    if attack == "blur":
        k = int(val)
        # Convert kernel size k to approximate Gaussian sigma used by OpenCV
        arr = np.asarray(img, dtype=np.uint8)
        blurred = cv2.GaussianBlur(arr, (k, k), 0)
        return Image.fromarray(blurred)

    if attack == "noise":
        sigma = float(val)
        rng = np.random.default_rng(42)  # Deterministic seed for reproducible stress testing
        arr = np.asarray(img, dtype=np.float32)
        noisy = arr + rng.normal(0.0, sigma, size=arr.shape).astype(np.float32)
        return Image.fromarray(np.clip(noisy, 0, 255).astype(np.uint8))

    if attack == "crop":
        frac = float(val)
        cw = max(64, int(round(w * frac)))
        ch = max(64, int(round(h * frac)))
        left = (w - cw) // 2
        top = (h - ch) // 2
        cropped = img.crop((left, top, left + cw, top + ch))
        # Per Appendix E.1 (p. 19): cropped image scaled back to reference size for ASI
        return cropped.resize((w, h), Image.Resampling.BICUBIC)

    if attack == "resize":
        scale = float(val)
        nw = max(64, int(round(w * scale)))
        nh = max(64, int(round(h * scale)))
        down = img.resize((nw, nh), Image.Resampling.BICUBIC)
        return down.resize((w, h), Image.Resampling.BICUBIC)

    if attack == "rotation":
        angle = float(val)
        # Per Appendix E.1 (p. 19): rotated image retains transformed canvas (expand=True)
        return img.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=(0, 0, 0))

    return img


def run_stress_tests(
    pil_img: Image.Image,
    decoders: List[BaseDecoder],
    baseline_results: Dict[str, Dict[str, Any]],
    asi_eval: ASIEvaluator,
    expected_text: Optional[str] = None,
) -> Dict[str, Any]:
    """Run SealBench Table 5 stress tests, compute real ASI (LPIPS-AlexNet) for each
    copy against the uploaded image, and re-run connected decoders to assess stability.
    """
    conditions: List[Dict[str, Any]] = []
    decoder_retention_points: Dict[str, List[Tuple[float, float]]] = {d.decoder_id: [] for d in decoders}
    decoder_bit_stabilities: Dict[str, List[float]] = {d.decoder_id: [] for d in decoders}
    decoder_detect_counts: Dict[str, int] = {d.decoder_id: 0 for d in decoders}

    # Pre-fetch baseline raw bits
    baseline_bits: Dict[str, List[int]] = {
        did: list(res.get("_raw_bits", [])) for did, res in baseline_results.items()
    }

    for spec in STRESS_TEST_SUITE:
        attacked = apply_attack(pil_img, spec)
        distortion = asi_eval.compute(pil_img, attacked)
        asi_x = distortion["asi_lpips"] if distortion["asi_lpips"] is not None else distortion["rmse"]

        per_decoder: Dict[str, Any] = {}
        for dec in decoders:
            res = dec.decode(attacked, expected_text=expected_text)
            base_bits = baseline_bits.get(dec.decoder_id, [])
            stability: Optional[float] = None
            if base_bits and res.raw_bits:
                stability = round(bit_agreement(base_bits, res.raw_bits), 4)
                decoder_bit_stabilities[dec.decoder_id].append(stability)
                decoder_retention_points[dec.decoder_id].append((asi_x, stability))
            else:
                decoder_retention_points[dec.decoder_id].append((asi_x, 1.0 if res.detected else 0.0))

            if res.detected:
                decoder_detect_counts[dec.decoder_id] += 1

            per_decoder[dec.decoder_id] = {
                "detected": res.detected,
                "status": res.status,
                "decoded_text": res.decoded_text,
                "bit_stability_vs_original": stability,
                "bit_accuracy_vs_expected": res.bit_accuracy_vs_expected,
            }

        conditions.append(
            {
                "attack": spec["attack"],
                "label": spec["label"],
                "category": spec["category"],
                "param": spec["param"],
                "value": spec["value"],
                "asi_lpips": distortion["asi_lpips"],
                "one_minus_ssim": distortion["one_minus_ssim"],
                "rmse": distortion["rmse"],
                "metric_used": distortion["metric"],
                "decoders": per_decoder,
            }
        )

    summary_by_decoder: List[Dict[str, Any]] = []
    stable_signals: List[str] = []
    for dec in decoders:
        stabs = decoder_bit_stabilities[dec.decoder_id]
        mean_stab = round(float(np.mean(stabs)), 4) if stabs else None
        pts = decoder_retention_points[dec.decoder_id]
        aursc = compute_aursc(pts)
        obs_min = compute_obs_min(pts)
        det_count = decoder_detect_counts[dec.decoder_id]
        total_cond = len(STRESS_TEST_SUITE)
        summary_by_decoder.append(
            {
                "decoder_id": dec.decoder_id,
                "name": dec.name,
                "detected_conditions": det_count,
                "total_conditions": total_cond,
                "retention_rate": round(det_count / total_cond, 4) if total_cond else 0.0,
                "mean_bit_stability": mean_stab,
                "stability_aursc_0_2": aursc,
                "obs_min_0_2": obs_min,
            }
        )
        if det_count >= max(2, total_cond // 4):
            stable_signals.append(
                f"{dec.name}: remained detected in {det_count}/{total_cond} stressed copies."
            )
        elif mean_stab is not None and mean_stab >= 0.78:
            stable_signals.append(
                f"{dec.name}: extracted bit pattern stayed {mean_stab * 100:.1f}% consistent across attacks "
                "(stability clue — may reflect image-content correlation or a blind watermark)."
            )

    if not stable_signals:
        stable_signals.append(
            "No connected decoder maintained a verified detection or highly stable payload across the 18 Table 5 stress conditions."
        )

    return {
        "protocol": "SealBench Table 5 single perturbations (18 conditions, C1)",
        "asi_metric": "LPIPS-AlexNet" if asi_eval.lpips_available else "RMSE fallback (LPIPS unavailable)",
        "conditions": conditions,
        "summary_by_decoder": summary_by_decoder,
        "stable_signals": stable_signals,
    }
