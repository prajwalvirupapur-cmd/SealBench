"""Pluggable SealBench decoder registry and public watermark decoders (TrustMark, invisible-watermark DWT-DCT)."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image

from .codec import bit_accuracy, bytes_to_bits, encode_message
from .config import ENABLE_TRUSTMARK, SEALBENCH_METHODS, TRUSTMARK_MODEL_TYPE
from .metrics import analyze_bit_stream_stats

logger = logging.getLogger(__name__)


@dataclass
class DecoderResult:
    decoder_id: str
    name: str
    family: str
    available: bool
    detected: bool
    status: str  # "decoded" | "clue_only" | "not_detected" | "unavailable" | "error"
    confidence: Optional[float] = None
    decoded_text: Optional[str] = None
    raw_bits: List[int] = field(default_factory=list)
    bit_reliability: Optional[float] = None
    bit_accuracy_vs_expected: Optional[float] = None
    notes: str = ""
    is_clue_only: bool = False
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "decoder_id": self.decoder_id,
            "name": self.name,
            "family": self.family,
            "available": self.available,
            "detected": self.detected,
            "status": self.status,
            "confidence": self.confidence,
            "decoded_text": self.decoded_text,
            "bit_length": len(self.raw_bits),
            "raw_bits_preview": "".join(str(int(bool(b))) for b in self.raw_bits[:128]),
            "bit_reliability": self.bit_reliability,
            "bit_accuracy_vs_expected": self.bit_accuracy_vs_expected,
            "notes": self.notes,
            "is_clue_only": self.is_clue_only,
            "extra": self.extra,
        }


class BaseDecoder(ABC):
    decoder_id: str
    name: str
    family: str

    @abstractmethod
    def is_available(self) -> bool:
        ...

    @abstractmethod
    def status_message(self) -> str:
        ...

    @abstractmethod
    def decode(
        self,
        pil_img: Image.Image,
        expected_text: Optional[str] = None,
    ) -> DecoderResult:
        ...


class TrustMarkDecoderAdapter(BaseDecoder):
    """Adapter for TrustMark (Bui et al., 2023) — one of the 11 SealBench post-hoc methods."""

    decoder_id = "trustmark"
    name = "TrustMark"
    family = "post-hoc (SealBench method)"

    def __init__(self, model_type: str = TRUSTMARK_MODEL_TYPE) -> None:
        self._model_type = model_type
        self._tm = None
        self._attempted = False
        self._error: Optional[str] = None

    def _ensure_loaded(self) -> None:
        if self._attempted:
            return
        self._attempted = True
        if not ENABLE_TRUSTMARK:
            self._error = "Disabled via SEALBENCH_ENABLE_TRUSTMARK=false."
            return
        try:
            import torch
            from trustmark import TrustMark  # type: ignore

            device = "cuda" if torch.cuda.is_available() else "cpu"
            tm = TrustMark(verbose=False, model_type=self._model_type, device=device)
            # trustmark silently leaves decoder=None when weight download fails (e.g., offline)
            if getattr(tm, "decoder", None) is None:
                self._tm = None
                self._error = (
                    f"TrustMark ({self._model_type}) weights could not be loaded "
                    "(download failed or offline). Run online once to cache weights."
                )
                logger.warning(self._error)
                return
            self._tm = tm
            logger.info("Loaded TrustMark (%s) on %s", self._model_type, device)
        except Exception as exc:
            self._error = str(exc)
            logger.warning("TrustMark unavailable: %s", exc)

    def is_available(self) -> bool:
        self._ensure_loaded()
        return self._tm is not None

    def status_message(self) -> str:
        self._ensure_loaded()
        if self._tm is not None:
            return f"Connected (TrustMark variant {self._model_type})"
        return f"Unavailable: {self._error or 'not loaded'}"

    def encode_demo(self, pil_img: Image.Image, secret: str) -> Image.Image:
        """Embed a TrustMark watermark (used only by /demo/watermark test helper)."""
        self._ensure_loaded()
        if self._tm is None:
            raise RuntimeError(self.status_message())
        return self._tm.encode(pil_img.convert("RGB"), secret)

    def decode(
        self,
        pil_img: Image.Image,
        expected_text: Optional[str] = None,
    ) -> DecoderResult:
        self._ensure_loaded()
        if self._tm is None:
            return DecoderResult(
                decoder_id=self.decoder_id,
                name=self.name,
                family=self.family,
                available=False,
                detected=False,
                status="unavailable",
                notes=self.status_message(),
            )
        try:
            rgb = pil_img.convert("RGB")
            secret, present, schema = self._tm.decode(rgb)
            present_bool = bool(present)
            decoded_str = str(secret) if (present_bool and secret) else None
            bits: List[int] = []
            if decoded_str:
                bits = bytes_to_bits(decoded_str.encode("utf-8", errors="ignore"))

            bit_acc_exp: Optional[float] = None
            if expected_text and decoded_str:
                # Compare normalized ASCII bytes when user supplies expected message
                exp_bits = bytes_to_bits(expected_text.encode("utf-8", errors="ignore"))
                bit_acc_exp = round(bit_accuracy(bits, exp_bits), 4)

            if present_bool and decoded_str:
                return DecoderResult(
                    decoder_id=self.decoder_id,
                    name=self.name,
                    family=self.family,
                    available=True,
                    detected=True,
                    status="decoded",
                    confidence=None,  # TrustMark API returns boolean presence (BCH verified), not a calibrated probability
                    decoded_text=decoded_str,
                    raw_bits=bits,
                    bit_reliability=None,
                    bit_accuracy_vs_expected=bit_acc_exp,
                    notes=(
                        f"TrustMark ({self._model_type}) verified a watermark payload "
                        f"(schema: {schema}). Note: SealBench private 100-identity codebook is not loaded."
                    ),
                    extra={"schema": schema, "model_type": self._model_type},
                )
            return DecoderResult(
                decoder_id=self.decoder_id,
                name=self.name,
                family=self.family,
                available=True,
                detected=False,
                status="not_detected",
                notes=f"TrustMark ({self._model_type}) found no watermark payload.",
                extra={"schema": schema, "model_type": self._model_type},
            )
        except Exception as exc:
            logger.exception("TrustMark decode error")
            return DecoderResult(
                decoder_id=self.decoder_id,
                name=self.name,
                family=self.family,
                available=True,
                detected=False,
                status="error",
                notes=f"TrustMark error: {exc}",
            )


class InvisibleWatermarkAdapter(BaseDecoder):
    """Adapter for invisible-watermark (DWT-DCT / DWT-DCT-SVD) public decoder.

    Honesty note: DWT-DCT is a blind length-agnostic extractor that outputs bits
    for ANY image (noise on clean images). We NEVER treat arbitrary random bytes
    as a decoded watermark message.
    """

    def __init__(self, method: str = "dwtDct", default_bit_length: int = 64) -> None:
        self.method = method
        self.decoder_id = f"imwatermark_{method.lower()}"
        self.name = f"invisible-watermark ({method.upper()})"
        self.family = "public fallback decoder"
        self._default_bit_length = default_bit_length
        self._available: Optional[bool] = None
        self._error: Optional[str] = None

    def _check(self) -> bool:
        if self._available is not None:
            return self._available
        try:
            from imwatermark import WatermarkDecoder  # type: ignore  # noqa: F401

            self._available = True
        except Exception as exc:
            self._available = False
            self._error = str(exc)
        return self._available

    def is_available(self) -> bool:
        return self._check()

    def status_message(self) -> str:
        if self._check():
            return f"Connected (imwatermark {self.method})"
        return f"Unavailable: {self._error or 'imwatermark not installed'}"

    def encode_demo(self, pil_img: Image.Image, text: str) -> Image.Image:
        """Embed a UTF-8 message using invisible-watermark (test helper only)."""
        if not self._check():
            raise RuntimeError(self.status_message())
        from imwatermark import WatermarkEncoder  # type: ignore

        bgr = cv2.cvtColor(np.asarray(pil_img.convert("RGB")), cv2.COLOR_RGB2BGR)
        payload = text.encode("utf-8")
        encoder = WatermarkEncoder()
        encoder.set_watermark("bytes", payload)
        encoded_bgr = encoder.encode(bgr, self.method)
        encoded_rgb = cv2.cvtColor(encoded_bgr, cv2.COLOR_BGR2RGB)
        return Image.fromarray(encoded_rgb)

    def _extract_bits(self, pil_img: Image.Image, bit_length: int) -> List[int]:
        from imwatermark import WatermarkDecoder  # type: ignore

        bgr = cv2.cvtColor(np.asarray(pil_img.convert("RGB")), cv2.COLOR_RGB2BGR)
        # Ensure minimum dimensions required by DWT-DCT (at least 64x64)
        h, w = bgr.shape[:2]
        if h < 64 or w < 64:
            return []
        decoder = WatermarkDecoder("bytes", bit_length)
        raw_bytes = decoder.decode(bgr, self.method)
        return bytes_to_bits(bytes(raw_bytes))

    def _decode_utf8_preview(self, bits: List[int]) -> str:
        out = bytearray()
        for i in range(0, len(bits) - (len(bits) % 8), 8):
            v = 0
            for b in bits[i : i + 8]:
                v = (v << 1) | int(bool(b))
            out.append(v)
        try:
            return out.decode("utf-8")
        except Exception:
            return "".join(chr(b) if 32 <= b <= 126 else "·" for b in out)

    def decode(
        self,
        pil_img: Image.Image,
        expected_text: Optional[str] = None,
    ) -> DecoderResult:
        if not self._check():
            return DecoderResult(
                decoder_id=self.decoder_id,
                name=self.name,
                family=self.family,
                available=False,
                detected=False,
                status="unavailable",
                notes=self.status_message(),
            )
        try:
            # If user provided expected message (Benchmark / Reference Check mode),
            # extract exact payload length and compute honest bit accuracy.
            if expected_text:
                exp_bytes = expected_text.encode("utf-8")
                bit_len = len(exp_bytes) * 8
                bits = self._extract_bits(pil_img, bit_len)
                if not bits:
                    return DecoderResult(
                        decoder_id=self.decoder_id,
                        name=self.name,
                        family=self.family,
                        available=True,
                        detected=False,
                        status="not_detected",
                        notes="Image too small for DWT-DCT extraction (min 64×64).",
                    )
                exp_bits = bytes_to_bits(exp_bytes)
                acc = round(bit_accuracy(bits, exp_bits), 4)
                preview = self._decode_utf8_preview(bits)
                stats = analyze_bit_stream_stats(bits)
                detected = acc >= 0.85
                return DecoderResult(
                    decoder_id=self.decoder_id,
                    name=self.name,
                    family=self.family,
                    available=True,
                    detected=detected,
                    status="decoded" if detected else "not_detected",
                    confidence=acc,
                    decoded_text=preview if detected else None,
                    raw_bits=bits,
                    bit_accuracy_vs_expected=acc,
                    notes=(
                        f"Compared extracted {bit_len} bits against expected reference message "
                        f"(bit accuracy {acc:.3f})."
                    ),
                    extra={"stats": stats, "raw_preview": preview, "expected_length_bits": bit_len},
                )

            # Blind mode (no expected message): check fixed-length extraction honestly
            bits = self._extract_bits(pil_img, self._default_bit_length)
            if not bits:
                return DecoderResult(
                    decoder_id=self.decoder_id,
                    name=self.name,
                    family=self.family,
                    available=True,
                    detected=False,
                    status="not_detected",
                    notes="Image too small for DWT-DCT extraction (min 64×64).",
                )

            stats = analyze_bit_stream_stats(bits)
            preview = self._decode_utf8_preview(bits)

            # Check for pure printable ASCII payload (rare by chance: (95/256)^8 ≈ 0.00037)
            if stats["looks_structured"]:
                return DecoderResult(
                    decoder_id=self.decoder_id,
                    name=self.name,
                    family=self.family,
                    available=True,
                    detected=True,
                    status="clue_only",
                    confidence=None,
                    decoded_text=preview,
                    raw_bits=bits,
                    is_clue_only=True,
                    notes=(
                        "Blind DWT-DCT extraction produced printable ASCII characters, which is unlikely "
                        "by pure chance. Because DWT-DCT carries no built-in checksum, verify stability "
                        "across stress tests below before treating this as decoded content."
                    ),
                    extra={"stats": stats, "raw_preview": preview},
                )

            return DecoderResult(
                decoder_id=self.decoder_id,
                name=self.name,
                family=self.family,
                available=True,
                detected=False,
                status="not_detected",
                raw_bits=bits,
                is_clue_only=True,
                notes=(
                    "Blind DWT-DCT always outputs raw bits for any image. Extracted bits resemble "
                    "unstructured noise (printable ASCII ratio: "
                    f"{stats['printable_ascii_ratio']:.2f}, entropy: {stats['shannon_entropy']:.2f}). "
                    "Not treated as a watermark message."
                ),
                extra={"stats": stats, "raw_preview": preview},
            )
        except Exception as exc:
            logger.warning("imwatermark (%s) error: %s", self.method, exc)
            return DecoderResult(
                decoder_id=self.decoder_id,
                name=self.name,
                family=self.family,
                available=True,
                detected=False,
                status="error",
                notes=f"Decoder error ({self.method}): {exc}",
            )


class DecoderRegistry:
    """Manages SealBench method adapters and public fallback decoders."""

    def __init__(self) -> None:
        self.trustmark = TrustMarkDecoderAdapter()
        self.dwt_dct = InvisibleWatermarkAdapter(method="dwtDct", default_bit_length=64)
        self.dwt_dct_svd = InvisibleWatermarkAdapter(method="dwtDctSvd", default_bit_length=64)

    def connected_decoders(self) -> List[BaseDecoder]:
        return [d for d in (self.trustmark, self.dwt_dct, self.dwt_dct_svd) if d.is_available()]

    def all_public_decoders(self) -> List[BaseDecoder]:
        return [self.trustmark, self.dwt_dct, self.dwt_dct_svd]

    def summary(self) -> Dict[str, Any]:
        trustmark_ok = self.trustmark.is_available()
        methods_status = []
        for m in SEALBENCH_METHODS:
            connected = m["id"] == "trustmark" and trustmark_ok
            methods_status.append(
                {
                    **m,
                    "connected": connected,
                    "status": (
                        "connected (public weights)"
                        if connected
                        else "not connected (weights/keys/codebook not provided)"
                    ),
                }
            )
        public_status = [
            {
                "id": d.decoder_id,
                "name": d.name,
                "available": d.is_available(),
                "status": d.status_message(),
            }
            for d in self.all_public_decoders()
        ]
        # Demo mode is True whenever full SealBench private weights/codebooks aren't loaded
        return {
            "demo_mode": True,
            "demo_reason": (
                "Full SealBench benchmark weights, private method keys, and 100-identity codebooks "
                "are not connected. Running connected public decoders only (TrustMark if downloaded, "
                "plus invisible-watermark DWT-DCT / DWT-DCT-SVD)."
            ),
            "connected_sealbench_count": sum(1 for m in methods_status if m["connected"]),
            "total_sealbench_methods": len(methods_status),
            "sealbench_methods": methods_status,
            "public_decoders": public_status,
        }
