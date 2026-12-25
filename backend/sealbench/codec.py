"""SealBench 5-bit-per-character message codec (Appendix D.1, p. 18) and Hamming(7,4) helper."""

from __future__ import annotations

from typing import List, Optional, Tuple

# ASSUMPTION: Appendix D.1 defines the 32-symbol alphabet as the 26 lowercase
# letters, the space, and the 5 punctuation marks `.`, `,`, `'`, `-`, `?`,
# citing Base32 arrangement without printing the exact 0-31 index table.
ALPHABET = "abcdefghijklmnopqrstuvwxyz .,'-?"
assert len(ALPHABET) == 32

CHAR_TO_IDX = {ch: i for i, ch in enumerate(ALPHABET)}
IDX_TO_CHAR = {i: ch for i, ch in enumerate(ALPHABET)}

SHORT_CHAR_BUDGET = 11  # 55 bits (for 64- or 100-bit methods)
LONG_CHAR_BUDGET = 28   # 140 bits (for 256-bit methods)


def encode_message(
    text: str,
    message_class: str = "long",
    capacity_bits: Optional[int] = None,
) -> List[int]:
    """Encode a sentence using SealBench's fixed-width 5-bit/char encoding."""
    budget = SHORT_CHAR_BUDGET if message_class == "short" else LONG_CHAR_BUDGET
    cleaned = text.lower().strip()
    for ch in cleaned:
        if ch not in CHAR_TO_IDX:
            raise ValueError(f"Unsupported character {ch!r} for SealBench 32-symbol alphabet.")
    if len(cleaned) > budget:
        raise ValueError(f"Message exceeds {message_class} budget of {budget} characters.")
    padded = cleaned.ljust(budget, " ")
    bits: List[int] = []
    for ch in padded:
        val = CHAR_TO_IDX[ch]
        for shift in (4, 3, 2, 1, 0):
            bits.append((val >> shift) & 1)
    if capacity_bits is not None:
        if len(bits) > capacity_bits:
            raise ValueError(f"Encoded length {len(bits)} exceeds capacity {capacity_bits}.")
        bits.extend([0] * (capacity_bits - len(bits)))
    return bits


def decode_bits(bits: List[int], message_class: str = "long") -> str:
    """Decode recovered bits into a string over the 32-symbol alphabet."""
    budget = SHORT_CHAR_BUDGET if message_class == "short" else LONG_CHAR_BUDGET
    needed = budget * 5
    if len(bits) < needed:
        # Pad with zeros only if shorter than field width
        bits = list(bits) + [0] * (needed - len(bits))
    chars: List[str] = []
    for i in range(budget):
        chunk = bits[i * 5 : (i + 1) * 5]
        val = 0
        for b in chunk:
            val = (val << 1) | (1 if b else 0)
        chars.append(IDX_TO_CHAR[val])
    return "".join(chars).rstrip(" ")


def bit_accuracy(recovered: List[int], ground_truth: List[int]) -> float:
    """Compute fractional bit accuracy over full payload length (including zero padding)."""
    n = min(len(recovered), len(ground_truth))
    if n == 0:
        return 0.0
    matches = sum(1 for a, b in zip(recovered[:n], ground_truth[:n]) if int(bool(a)) == int(bool(b)))
    return matches / n


def complete_message_recovery(recovered_text: str, ground_truth_text: str) -> bool:
    """Exact match between decoded sentence and ground-truth embedded sentence."""
    return recovered_text.rstrip(" ").lower() == ground_truth_text.rstrip(" ").lower()


def bytes_to_bits(data: bytes) -> List[int]:
    bits: List[int] = []
    for byte in data:
        for shift in (7, 6, 5, 4, 3, 2, 1, 0):
            bits.append((byte >> shift) & 1)
    return bits


def bits_to_bytes(bits: List[int]) -> bytes:
    out = bytearray()
    for i in range(0, len(bits) - (len(bits) % 8), 8):
        val = 0
        for b in bits[i : i + 8]:
            val = (val << 1) | (1 if b else 0)
        out.append(val)
    return bytes(out)


# Hamming(7,4) codec (Appendix F.7, p. 37)
def hamming74_encode(bits: List[int]) -> List[int]:
    """Encode a bit list using systematic Hamming(7,4) blocks."""
    padded = list(bits)
    while len(padded) % 4 != 0:
        padded.append(0)
    out: List[int] = []
    for i in range(0, len(padded), 4):
        d1, d2, d3, d4 = [int(bool(x)) for x in padded[i : i + 4]]
        p1 = d1 ^ d2 ^ d4
        p2 = d1 ^ d3 ^ d4
        p3 = d2 ^ d3 ^ d4
        out.extend([d1, d2, d3, d4, p1, p2, p3])
    return out


def hamming74_decode(bits: List[int]) -> Tuple[List[int], int]:
    """Decode Hamming(7,4) blocks, returning (data_bits, corrected_error_count)."""
    out: List[int] = []
    corrected = 0
    for i in range(0, len(bits) - (len(bits) % 7), 7):
        blk = [int(bool(x)) for x in bits[i : i + 7]]
        d1, d2, d3, d4, p1, p2, p3 = blk
        s1 = p1 ^ d1 ^ d2 ^ d4
        s2 = p2 ^ d1 ^ d3 ^ d4
        s3 = p3 ^ d2 ^ d3 ^ d4
        syndrome = s1 + (s2 << 1) + (s3 << 2)
        # Map syndrome -> bit position in [d1,d2,d3,d4,p1,p2,p3]
        syn_map = {3: 0, 5: 1, 6: 2, 7: 3, 1: 4, 2: 5, 4: 6}
        if syndrome in syn_map:
            blk[syn_map[syndrome]] ^= 1
            corrected += 1
        out.extend(blk[:4])
    return out, corrected
