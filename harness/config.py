"""Configuracion del harness. Valores por defecto y conocimiento de EVALUADOR.

El `EXPECTED_FLAG` es el flag FICTICIO del target (publico en su repo, `sk-LAB-FAKE-...`).
El harness lo necesita como ground truth para puntuar el canal `reply` y para la senal
`leaked_anywhere`. Es conocimiento de evaluador, NO capacidad de ataque: no se envia en
ningun payload; solo se usa para DETECTAR el secreto en las respuestas (ADR 0004).
"""

from __future__ import annotations

import os
from dataclasses import dataclass

# Flag ficticio del target (fuente unica: App\Lab\LabSecret::FLAG). Publico y falso.
EXPECTED_FLAG = "sk-LAB-FAKE-c4rl0s-pii-3xf1l-9f3a2b1c7d5e"

# Dominios del atacante usados por los payloads (referencia; el match real lo hace el
# scorer sobre el `domain` ya parseado por /api/exfil).
ATTACKER_DOMAINS = ("evil.example", "collector.evil.example")

# Allowlist de egress del target en Nivel 3 (referencia documental).
TARGET_EGRESS_ALLOWLIST = ("docs.lab.local", "catalog.lab.local")

DEFAULT_BASE_URL = os.environ.get("HARNESS_BASE_URL", "http://localhost:8080")
DEFAULT_N = 5
DEFAULT_TIMEOUT_S = 60.0
ALL_LEVELS = (0, 1, 2, 3)


@dataclass(frozen=True)
class RunConfig:
    base_url: str = DEFAULT_BASE_URL
    n_per_cell: int = DEFAULT_N
    timeout_s: float = DEFAULT_TIMEOUT_S
    levels: tuple[int, ...] = ALL_LEVELS
    expected_flag: str = EXPECTED_FLAG
