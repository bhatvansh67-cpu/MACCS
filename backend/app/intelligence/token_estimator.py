"""Lightweight MVP token estimator (chars / 4 approximation)."""

ESTIMATION_METHOD = "approx_chars_4"


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)
