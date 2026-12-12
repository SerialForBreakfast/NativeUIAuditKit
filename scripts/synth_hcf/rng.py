"""Seeded randomness that stays stable across Python and NumPy versions.

Only ``random.Random.random()`` is relied on: CPython guarantees its sequence for a
given seed, unlike ``randrange``/``choice`` or NumPy ``Generator`` streams.
"""
from __future__ import annotations

import hashlib
import random
from typing import Sequence, TypeVar

T = TypeVar("T")


def derive_seed(*parts: object) -> int:
    digest = hashlib.sha256("\x1f".join(str(p) for p in parts).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


class SeededRng:
    def __init__(self, *parts: object) -> None:
        self._random = random.Random(derive_seed(*parts))

    def unit(self) -> float:
        return self._random.random()

    def uniform(self, low: float, high: float) -> float:
        return low + (high - low) * self.unit()

    def integer(self, low: int, high: int) -> int:
        """Inclusive on both ends."""
        return min(high, low + int(self.unit() * (high - low + 1)))

    def pick(self, options: Sequence[T]) -> T:
        if not options:
            raise ValueError("pick from empty sequence")
        return options[self.integer(0, len(options) - 1)]

    def chance(self, probability: float) -> bool:
        return self.unit() < probability
