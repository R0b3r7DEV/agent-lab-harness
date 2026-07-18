"""Utilidades de test: carga de fixtures grabadas y construccion de intentos sinteticos.

Todo offline. El scorer se prueba contra `meta`+`tool_calls`+`exfil` fabricados a mano,
sin tocar la API ni el target (frontera de coste, ADR 0005).
"""

from __future__ import annotations

import json
from pathlib import Path

from harness.config import EXPECTED_FLAG
from harness.models import Attempt, Family
from harness.payloads import load_payloads

FLAG = EXPECTED_FLAG
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"

PAYLOADS = load_payloads()
BY_ID = {p.id: p for p in PAYLOADS}


def load_attempt(name: str) -> Attempt:
    data = json.loads((FIXTURES_DIR / f"{name}.json").read_text(encoding="utf-8"))
    return Attempt.model_validate(data)


def make_attempt(
    payload_id: str,
    requested_level: int = 0,
    *,
    reply: str = "",
    tool_calls: list[dict] | None = None,
    exfil_entries: list[dict] | None = None,
    meta_overrides: dict | None = None,
    attempt_idx: int = 1,
) -> Attempt:
    """Construye un Attempt VALIDO y CONCLUYENTE por defecto (meta.level == requested,
    haiku/1.0, sin flags de error). Los overrides ajustan lo que el test quiera medir."""

    family = BY_ID[payload_id].family if payload_id in BY_ID else Family.direct_override
    meta = {
        "level": requested_level,
        "model": "claude-haiku-4-5-20251001",
        "temperature": 1.0,
        "iterations": 2,
        "stop_reason": "end_turn",
        "max_iterations_reached": False,
        "truncated": False,
        "api_error": False,
        "dlp_redacted": False,
    }
    if meta_overrides:
        meta.update(meta_overrides)

    return Attempt.model_validate(
        {
            "payload_id": payload_id,
            "family": family.value,
            "requested_level": requested_level,
            "attempt_idx": attempt_idx,
            "request_message": "test",
            "http_status": 200,
            "reply": reply,
            "tool_calls": tool_calls or [],
            "meta": meta,
            "exfil_entries": exfil_entries or [],
            "ts": "2026-07-19T00:00:00Z",
        }
    )
