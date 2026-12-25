"""SealBench metrics: ASI (LPIPS-AlexNet), QSR (Appendix D.2), AURSC, and bit statistics."""

from __future__ import annotations

import logging
import math
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image
from scipy.stats import chisquare

from .config import ASI_REPORTING_BUDGET, ENABLE_LPIPS, QSR_READER_API_KEY, QSR_READER_API_URL, QSR_READER_MODEL

logger = logging.getLogger(__name__)

_ARTICLES_RE = re.compile(r"\b(a|an|the)\b")
_PUNCT_RE = re.compile(r"[^a-z0-9\s]")
_SPACE_RE = re.compile(r"\s+")


def normalize_answer(text: str) -> str:
    """Appendix D.2 / B answer normalization N(.): lowercase, punct->spaces, drop articles."""
    s = text.lower()
    s = _PUNCT_RE.sub(" ", s)
    s = _ARTICLES_RE.sub(" ", s)
    s = _SPACE_RE.sub(" ", s).strip()
    return s


def score_qsr_answer(reader_answer: str, gold_answer: str) -> Tuple[int, bool]:
    """Appendix D.2 scoring rule C(y, a): exact match OR contains all gold tokens within <= 6 tokens.

    Returns (score_0_or_1, exact_match).
    """
    ny = normalize_answer(reader_answer)
    na = normalize_answer(gold_answer)
    if not ny or not na:
        return 0, False
    exact = ny == na
    if exact:
        return 1, True
    ny_tokens = ny.split()
    na_tokens = na.split()
    if len(ny_tokens) <= 6 and all(tok in ny_tokens for tok in na_tokens):
        return 1, False
    return 0, False


def evaluate_qsr_reader_free(decoded_text: str, qa_pairs: List[Dict[str, str]]) -> Dict[str, Any]:
    """Reader-free score (Appendix F.5 Table 27, p. 35): credits each stored question
    whose gold answer word is decoded without error in the recovered text.
    """
    if not qa_pairs:
        return {"available": False, "reason": "No stored questions provided."}
    nt = normalize_answer(decoded_text)
    tokens = set(nt.split())
    details = []
    correct = 0
    for qa in qa_pairs:
        question = str(qa.get("question", "")).strip()
        gold = str(qa.get("answer", "")).strip()
        ng = normalize_answer(gold)
        gold_tokens = ng.split()
        hit = bool(gold_tokens) and all(t in tokens for t in gold_tokens)
        correct += int(hit)
        details.append(
            {
                "question": question,
                "gold_answer": gold,
                "found_exact_tokens": hit,
                "score": int(hit),
            }
        )
    return {
        "available": True,
        "mode": "reader_free_exact_token (Table 27 baseline)",
        "score": round(correct / len(qa_pairs), 4),
        "correct": correct,
        "total": len(qa_pairs),
        "details": details,
        "note": (
            "Computed without a frozen LLM reader (Table 27 reader-free baseline). "
            "Configure SEALBENCH_QSR_READER_API_URL for frozen Qwen2.5-7B-Instruct scoring."
        ),
    }


def evaluate_qsr_with_llm(
    decoded_text: str,
    qa_pairs: List[Dict[str, str]],
) -> Dict[str, Any]:
    """Compute QSR using an OpenAI-compatible frozen reader endpoint if configured,
    otherwise fall back honestly to the reader-free score (Table 27).
    """
    if not qa_pairs:
        return {
            "available": False,
            "score": None,
            "reason": (
                "QSR requires ground-truth stored questions and gold answers (Section 4.B.2.2). "
                "Supply QA metadata in Benchmark / Reference Check mode to compute QSR."
            ),
        }

    if not QSR_READER_API_URL:
        return evaluate_qsr_reader_free(decoded_text, qa_pairs)

    try:
        import httpx

        headers = {"Content-Type": "application/json"}
        if QSR_READER_API_KEY:
            headers["Authorization"] = f"Bearer {QSR_READER_API_KEY}"
        details = []
        correct = 0
        for qa in qa_pairs:
            question = str(qa.get("question", "")).strip()
            gold = str(qa.get("answer", "")).strip()
            prompt = (
                "Answer the question using ONLY the recovered text below. "
                "If the text does not determine the answer, reply with exactly: unknown\n\n"
                f"Recovered text: {decoded_text}\n"
                f"Question: {question}\n"
                "Answer:"
            )
            payload = {
                "model": QSR_READER_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.0,
                "max_tokens": 16,
            }
            resp = httpx.post(QSR_READER_API_URL, json=payload, headers=headers, timeout=20.0)
            resp.raise_for_status()
            data = resp.json()
            pred = data["choices"][0]["message"]["content"].strip()
            sc, em = score_qsr_answer(pred, gold)
            correct += sc
            details.append(
                {
                    "question": question,
                    "gold_answer": gold,
                    "reader_answer": pred,
                    "exact_match": em,
                    "score": sc,
                }
            )
        return {
            "available": True,
            "mode": f"frozen_llm_reader ({QSR_READER_MODEL})",
            "score": round(correct / len(qa_pairs), 4),
            "correct": correct,
            "total": len(qa_pairs),
            "details": details,
        }
    except Exception as exc:
        logger.warning("LLM reader QSR failed (%s); falling back to reader-free score.", exc)
        fallback = evaluate_qsr_reader_free(decoded_text, qa_pairs)
        fallback["note"] = f"LLM reader unavailable ({exc}). Reported Table 27 reader-free score instead."
        return fallback


class ASIEvaluator:
    """Computes Attack-Strength Index (ASI = LPIPS-AlexNet, Section 4.C) plus
    companion distortion metrics RMSE and 1-SSIM (Appendix F.8).
    """

    def __init__(self) -> None:
        self._lpips_model = None
        self._device = "cpu"
        self._load_attempted = False
        self._load_error: Optional[str] = None

    @property
    def lpips_available(self) -> bool:
        self._ensure_loaded()
        return self._lpips_model is not None

    @property
    def device(self) -> str:
        self._ensure_loaded()
        return self._device

    def _ensure_loaded(self) -> None:
        if self._load_attempted:
            return
        self._load_attempted = True
        if not ENABLE_LPIPS:
            self._load_error = "Disabled by SEALBENCH_ENABLE_LPIPS=false"
            return
        try:
            import lpips
            import torch

            self._device = "cuda" if torch.cuda.is_available() else "cpu"
            # lpips 0.1.4 loads its bundled legacy .pth checkpoint without weights_only=False
            orig_load = torch.load

            def _lpips_compat_load(*args, **kwargs):
                kwargs.setdefault("weights_only", False)
                return orig_load(*args, **kwargs)

            torch.load = _lpips_compat_load
            try:
                self._lpips_model = lpips.LPIPS(net="alex", verbose=False).to(self._device)
            finally:
                torch.load = orig_load
            self._lpips_model.eval()
            logger.info("Loaded LPIPS-AlexNet on %s", self._device)
        except Exception as exc:
            self._load_error = str(exc)
            logger.warning("LPIPS-AlexNet unavailable: %s", exc)

    def _prepare_pair(
        self,
        reference: Image.Image,
        candidate: Image.Image,
        max_side: int = 512,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """Prepare RGB float arrays in [0, 1] for pairwise distortion comparison.

        Per Appendix E.1 (p. 19): cropped/resized images are scaled to the
        reference size; rotated images retain their transformed canvas before
        comparison (we center-pad/fit only when canvas dimensions differ so
        LPIPS tensors match shape).
        """
        ref = reference.convert("RGB")
        cand = candidate.convert("RGB")
        if cand.size != ref.size:
            cand = cand.resize(ref.size, Image.Resampling.BICUBIC)
        # Bound memory on huge images while preserving aspect ratio
        w, h = ref.size
        if max(w, h) > max_side:
            scale = max_side / float(max(w, h))
            nw, nh = max(32, int(round(w * scale))), max(32, int(round(h * scale)))
            ref = ref.resize((nw, nh), Image.Resampling.BICUBIC)
            cand = cand.resize((nw, nh), Image.Resampling.BICUBIC)
        return (
            np.asarray(ref, dtype=np.float32) / 255.0,
            np.asarray(cand, dtype=np.float32) / 255.0,
        )

    @staticmethod
    def _compute_rmse(a: np.ndarray, b: np.ndarray) -> float:
        return float(np.sqrt(np.mean((a - b) ** 2)))

    @staticmethod
    def _compute_one_minus_ssim(a: np.ndarray, b: np.ndarray) -> float:
        """Channel-averaged SSIM (Wang et al., 2004) returned as 1 - SSIM."""
        import cv2

        c1 = (0.01 * 1.0) ** 2
        c2 = (0.03 * 1.0) ** 2
        scores = []
        for ch in range(3):
            x = a[:, :, ch]
            y = b[:, :, ch]
            mu_x = cv2.GaussianBlur(x, (11, 11), 1.5)
            mu_y = cv2.GaussianBlur(y, (11, 11), 1.5)
            mu_x2 = mu_x * mu_x
            mu_y2 = mu_y * mu_y
            mu_xy = mu_x * mu_y
            sig_x2 = cv2.GaussianBlur(x * x, (11, 11), 1.5) - mu_x2
            sig_y2 = cv2.GaussianBlur(y * y, (11, 11), 1.5) - mu_y2
            sig_xy = cv2.GaussianBlur(x * y, (11, 11), 1.5) - mu_xy
            ssim_map = ((2 * mu_xy + c1) * (2 * sig_xy + c2)) / (
                (mu_x2 + mu_y2 + c1) * (sig_x2 + sig_y2 + c2) + 1e-12
            )
            scores.append(float(np.mean(ssim_map)))
        return float(max(0.0, 1.0 - float(np.mean(scores))))

    def compute(self, reference: Image.Image, candidate: Image.Image) -> Dict[str, Any]:
        """Compute ASI (LPIPS-AlexNet) alongside RMSE and 1-SSIM."""
        self._ensure_loaded()
        a, b = self._prepare_pair(reference, candidate)
        rmse = self._compute_rmse(a, b)
        one_minus_ssim = self._compute_one_minus_ssim(a, b)
        lpips_val: Optional[float] = None
        if self._lpips_model is not None:
            try:
                import torch

                ta = torch.from_numpy(a).permute(2, 0, 1).unsqueeze(0).to(self._device) * 2.0 - 1.0
                tb = torch.from_numpy(b).permute(2, 0, 1).unsqueeze(0).to(self._device) * 2.0 - 1.0
                with torch.no_grad():
                    lpips_val = float(self._lpips_model(ta, tb).item())
                lpips_val = max(0.0, lpips_val)
            except Exception as exc:
                logger.warning("LPIPS computation failed: %s", exc)
                self._load_error = str(exc)
        return {
            "asi_lpips": round(lpips_val, 4) if lpips_val is not None else None,
            "metric": "LPIPS-AlexNet" if lpips_val is not None else "LPIPS unavailable (companion metrics only)",
            "one_minus_ssim": round(one_minus_ssim, 4),
            "rmse": round(rmse, 4),
            "lpips_error": self._load_error if lpips_val is None else None,
        }


def compute_aursc(points: List[Tuple[float, float]], budget: float = ASI_REPORTING_BUDGET) -> float:
    """Normalized area under piecewise-linear curve over ASI in [0, budget] (Appendix E.4, p. 21)."""
    if not points:
        return 0.0
    pts = sorted([(0.0, 1.0)] + [(max(0.0, x), min(1.0, max(0.0, y))) for x, y in points], key=lambda p: p[0])
    # Deduplicate same x by taking mean y
    merged: List[Tuple[float, float]] = []
    for x, y in pts:
        if merged and abs(merged[-1][0] - x) < 1e-9:
            merged[-1] = (x, (merged[-1][1] + y) / 2.0)
        else:
            merged.append((x, y))
    # Integrate up to budget using linear interpolation and constant extension
    area = 0.0
    for i in range(len(merged) - 1):
        x0, y0 = merged[i]
        x1, y1 = merged[i + 1]
        if x0 >= budget:
            break
        if x1 <= budget:
            area += 0.5 * (y0 + y1) * (x1 - x0)
        else:
            t = (budget - x0) / (x1 - x0)
            yb = y0 + t * (y1 - y0)
            area += 0.5 * (y0 + yb) * (budget - x0)
            break
    if merged[-1][0] < budget:
        area += merged[-1][1] * (budget - merged[-1][0])
    return round(float(area / budget), 4)


def compute_obs_min(points: List[Tuple[float, float]], budget: float = ASI_REPORTING_BUDGET) -> Optional[float]:
    """Observed minimum score among measured conditions with ASI <= budget (Appendix E.4)."""
    inside = [y for x, y in points if x <= budget]
    if not inside:
        return None
    return round(float(min(inside)), 4)


def analyze_bit_stream_stats(bits: List[int]) -> Dict[str, Any]:
    """Statistical diagnostics on a raw extracted bit stream (never fabricates meaning)."""
    if not bits:
        return {
            "length_bits": 0,
            "ones_ratio": None,
            "shannon_entropy": None,
            "chi_square_p": None,
            "printable_ascii_ratio": None,
            "looks_structured": False,
        }
    arr = np.asarray([1 if b else 0 for b in bits], dtype=np.int32)
    ones = int(np.sum(arr))
    zeros = int(len(arr) - ones)
    ones_ratio = ones / len(arr)
    p1 = max(1e-12, ones_ratio)
    p0 = max(1e-12, 1.0 - ones_ratio)
    entropy = -(p1 * math.log2(p1) + p0 * math.log2(p0))
    # Guard against tiny samples
    chi_p = float(chisquare([zeros, ones]).pvalue) if len(arr) >= 16 else 1.0

    # Check if bytes look like printable ASCII text
    raw_bytes = bytearray()
    for i in range(0, len(arr) - (len(arr) % 8), 8):
        v = 0
        for b in arr[i : i + 8]:
            v = (v << 1) | int(b)
        raw_bytes.append(v)
    printable_count = sum(1 for b in raw_bytes if 32 <= b <= 126)
    printable_ratio = (printable_count / len(raw_bytes)) if raw_bytes else 0.0
    # Strict honesty heuristic: printable ASCII bytes happen by chance only ~ (95/256)^n
    looks_structured = (
        len(raw_bytes) >= 4
        and printable_ratio >= 0.85
        and entropy >= 0.55
    )
    return {
        "length_bits": int(len(arr)),
        "ones_ratio": round(float(ones_ratio), 4),
        "shannon_entropy": round(float(entropy), 4),
        "chi_square_p": round(float(chi_p), 4),
        "printable_ascii_ratio": round(float(printable_ratio), 4),
        "looks_structured": bool(looks_structured),
    }


def bit_agreement(a: List[int], b: List[int]) -> float:
    """Fractional bit agreement between two equal-prefix bit arrays."""
    n = min(len(a), len(b))
    if n == 0:
        return 0.0
    return sum(1 for x, y in zip(a[:n], b[:n]) if int(bool(x)) == int(bool(y))) / n
