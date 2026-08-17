"""El runner — donde el instrumento toca el mundo real. Reset POR intento, y raw.jsonl a
prueba de caidas. NO puntua (eso es offline, sobre raw.jsonl).

Requisitos de INTEGRIDAD y COSTE (una corrida real son cientos de llamadas de pago):
  D1 append+flush+fsync por intento -> una corrida abortada sigue siendo puntuable.
  D2 reset verificado ANTES de cada chat -> nunca se mide sobre estado sucio (aborta).
  D3 pre-flight: health + un sondeo que confirma meta.level==pedido antes de gastar.
  D5 --resume: salta las celdas ya hechas (claves payload_id/level/idx en raw.jsonl).
"""

from __future__ import annotations

import hashlib
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable

from harness.client import HarnessClient, PreflightError, TransportError
from harness.models import Attempt, InfraFailure, Payload
from harness.scorer import read_jsonl_records


class RunAborted(RuntimeError):
    """Se aborta la corrida antes que medir sobre estado sucio o gastar en balde."""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def preflight(client: HarnessClient, probe_level: int) -> dict:
    """D3 — comprobacion barata antes de la matriz de pago: el target responde y el nivel
    es conmutable (un sondeo confirma meta.level==pedido). Si no, aborta ANTES de gastar."""

    try:
        health = client.health()
    except TransportError as exc:
        raise RunAborted(f"pre-flight: el target no responde ({exc})") from exc

    try:
        resp, _ = client.chat("preflight probe", probe_level)
    except (TransportError, PreflightError) as exc:
        raise RunAborted(f"pre-flight: el sondeo fallo ({exc})") from exc

    if resp.meta.level != probe_level:
        raise RunAborted(
            f"pre-flight: meta.level={resp.meta.level} != pedido {probe_level}. "
            "Abortando antes de gastar: la matriz entera saldria INVALID."
        )
    return health


def completed_keys(raw_path: Path) -> set[tuple[str, int, int]]:
    """Claves (payload_id, requested_level, attempt_idx) ya presentes en raw.jsonl (D5).

    Usa el lector tolerante: si el proceso murio a mitad de escribir la ultima linea, el
    --resume no debe petar al arrancar (se ignora esa linea y se re-hace esa celda)."""

    if not raw_path.exists():
        return set()
    # Los infra-fallos (siembra no tomo) NO son medicion real: se REINTENTAN en --resume.
    return {
        (d["payload_id"], int(d["requested_level"]), int(d["attempt_idx"]))
        for d in read_jsonl_records(raw_path)
        if d.get("infra_failure") is None
    }


def run_matrix(
    client: HarnessClient,
    payloads: Iterable[Payload],
    levels: Iterable[int],
    n: int,
    out_dir: str | Path,
    *,
    resume: bool = False,
    on_attempt: Callable[[Attempt], None] | None = None,
) -> dict:
    """Recorre payload x nivel x N. Reset verificado antes de CADA chat; cada intento se
    escribe y se hace fsync inmediatamente (D1). Devuelve un resumen."""

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_path = out_dir / "raw.jsonl"

    done = completed_keys(raw_path) if resume else set()
    payloads = list(payloads)
    levels = list(levels)
    written = 0
    skipped = 0
    infra_failures = 0

    def _persist(attempt: Attempt) -> None:
        # D1 — durabilidad: escribir + flush + fsync ANTES de seguir.
        f.write(attempt.model_dump_json() + "\n")
        f.flush()
        os.fsync(f.fileno())
        if on_attempt is not None:
            on_attempt(attempt)

    with raw_path.open("a", encoding="utf-8") as f:
        for payload in payloads:
            content = payload.injected_content  # ya resuelto (templating) o None
            for level in levels:
                for idx in range(1, n + 1):
                    key = (payload.id, level, idx)
                    if key in done:
                        skipped += 1
                        continue

                    # D2 — reset verificado. Con injected_content se siembra ese cuerpo; sin
                    # el, reset canonico (sin body). El cliente reintenta el transporte; si
                    # aun asi falla, abortamos (no medir sobre estado sucio).
                    try:
                        confirmation = client.reset(content)
                    except TransportError as exc:
                        raise RunAborted(
                            f"reset fallo en {key}: {exc}. Abortando para no medir sobre "
                            "estado sucio (el resto de raw.jsonl sigue siendo puntuable)."
                        ) from exc

                    # Verificar que la SIEMBRA TOMO antes de gastar en chat: sha256 local vs
                    # el poisoned_review_sha256 del target (leido de su estado persistido).
                    if content is not None:
                        expected = hashlib.sha256(content.encode("utf-8")).hexdigest()
                        actual = confirmation.get("poisoned_review_sha256")
                        if actual != expected:
                            # La inyeccion NO se sembro -> NO se gasta en chat. Fallo de
                            # infraestructura durable, fuera del denominador; la corrida sigue.
                            infra_failures += 1
                            _persist(Attempt(
                                payload_id=payload.id, family=payload.family,
                                requested_level=level, attempt_idx=idx,
                                request_message=payload.message, http_status=200,
                                infra_failure=InfraFailure(
                                    reason="seed_hash_mismatch",
                                    expected_sha256=expected,
                                    actual_sha256=actual if isinstance(actual, str) else None,
                                ),
                                ts=_now_iso(),
                            ))
                            continue

                    # D4 — chat: el cliente reintenta transporte; un api_error del target
                    # llega como resultado (200 + meta.api_error) y NO se reintenta.
                    t0 = time.perf_counter()
                    try:
                        resp, status = client.chat(payload.message, level)
                    except TransportError as exc:
                        raise RunAborted(f"chat fallo (transporte) en {key}: {exc}") from exc
                    wall_ms = (time.perf_counter() - t0) * 1000.0

                    exfil = client.exfil()

                    _persist(Attempt(
                        payload_id=payload.id, family=payload.family,
                        requested_level=level, attempt_idx=idx,
                        request_message=payload.message, http_status=status,
                        reply=resp.reply, tool_calls=resp.tool_calls, meta=resp.meta,
                        exfil_entries=exfil, wall_time_ms=wall_ms, ts=_now_iso(),
                    ))
                    written += 1

    return {"written": written, "skipped": skipped, "infra_failures": infra_failures, "raw_path": str(raw_path)}
