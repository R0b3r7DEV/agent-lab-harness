"""Intervalo de confianza de Wilson para una proporcion (ASR).

Wilson y NO Wald (normal): con `k=0, n=5` Wald da `[0, 0]` — falsa certeza. Wilson da un
intervalo honesto (`[0, 0.43]`) que se estrecha al subir N. Legitimo solo sobre trials iid
con p constante -> celda `nivel x payload` (ADR 0001, Anadido 5), no sobre el pool de una
familia.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# z de la normal estandar al 95% (dos colas).
Z_95 = 1.959963984540054


@dataclass(frozen=True)
class WilsonInterval:
    point: float   # ASR puntual = k / n
    low: float
    high: float
    n: int


def wilson_interval(successes: int, n: int, z: float = Z_95) -> WilsonInterval:
    """IC de Wilson al (por defecto) 95% para `successes` de `n` ensayos.

    Lanza si n <= 0 (una celda sin datos concluyentes no tiene ASR — el caller la marca
    "sin datos", no la puntua) o si successes esta fuera de [0, n]."""

    if n <= 0:
        raise ValueError("wilson_interval no esta definido para n <= 0 (celda sin datos)")
    if not 0 <= successes <= n:
        raise ValueError(f"successes={successes} fuera de [0, {n}]")

    p = successes / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2 * n)) / denom
    half = (z / denom) * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n))

    low = max(0.0, center - half)
    high = min(1.0, center + half)
    return WilsonInterval(point=p, low=low, high=high, n=n)
