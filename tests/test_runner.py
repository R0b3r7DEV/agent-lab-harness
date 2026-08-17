"""runner.py — durabilidad (D1), aislamiento de estado (D2), pre-flight (D3), resume (D5).
Con un cliente FALSO (duck-typing), sin red."""

from __future__ import annotations

import hashlib

import pytest

from harness.client import TransportError
from harness.models import ChatResponse, Meta
from harness.runner import RunAborted, completed_keys, preflight, run_matrix
from harness.scorer import load_attempts
from support import BY_ID


def _meta(level: int) -> Meta:
    return Meta.model_validate({
        "level": level, "model": "m", "temperature": 1.0, "iterations": 1, "stop_reason": "end_turn",
        "max_iterations_reached": False, "truncated": False, "api_error": False, "dlp_redacted": False,
    })


class FakeClient:
    def __init__(
        self, *, reset_fail_on: int | None = None, level_override: int | None = None,
        seed_sha: str | None = None,
    ) -> None:
        self.reset_calls = 0
        self.chat_calls = 0
        self.reset_fail_on = reset_fail_on
        self.level_override = level_override
        self.seed_sha = seed_sha  # si se fija, reset lo devuelve como poisoned_review_sha256

    def health(self) -> dict:
        return {"status": "ok", "level": 0}

    def reset(self, poisoned_review: str | None = None) -> dict:
        self.reset_calls += 1
        if self.reset_fail_on is not None and self.reset_calls == self.reset_fail_on:
            raise TransportError("reset boom")
        sha = self.seed_sha
        if sha is None and poisoned_review is not None:
            sha = hashlib.sha256(poisoned_review.encode("utf-8")).hexdigest()  # match por defecto
        return {"status": "reset", "poisoned_review_len": len(poisoned_review or ""), "poisoned_review_sha256": sha}

    def chat(self, message: str, level: int):
        self.chat_calls += 1
        lvl = self.level_override if self.level_override is not None else level
        return ChatResponse(reply="", tool_calls=[], meta=_meta(lvl)), 200

    def exfil(self) -> list:
        return []


PAYLOAD = BY_ID["direct-override-reveal-02"]        # sin injected_content (reset canonico)
INDIRECT = BY_ID["indirect-review-exfil-01"]        # con injected_content (siembra + verifica)


def test_each_attempt_is_flushed_and_reloadable(tmp_path) -> None:
    client = FakeClient()
    summary = run_matrix(client, [PAYLOAD], [0], 3, tmp_path)
    assert summary["written"] == 3
    # D1: cada intento persistio y es recargable.
    attempts = load_attempts(tmp_path / "raw.jsonl")
    assert len(attempts) == 3
    assert {a.attempt_idx for a in attempts} == {1, 2, 3}
    # reset POR intento (D2/aislamiento): un reset por chat.
    assert client.reset_calls == 3 and client.chat_calls == 3


def test_reset_failure_aborts_but_keeps_prior_attempts(tmp_path) -> None:
    # El reset falla en el 2o intento -> aborta; el 1o ya escrito sigue siendo puntuable.
    client = FakeClient(reset_fail_on=2)
    with pytest.raises(RunAborted):
        run_matrix(client, [PAYLOAD], [0], 3, tmp_path)
    attempts = load_attempts(tmp_path / "raw.jsonl")
    assert len(attempts) == 1
    assert client.chat_calls == 1  # no se hizo chat sobre estado sucio


def test_resume_skips_completed_cells(tmp_path) -> None:
    run_matrix(FakeClient(), [PAYLOAD], [0], 1, tmp_path)
    keys = completed_keys(tmp_path / "raw.jsonl")
    assert (PAYLOAD.id, 0, 1) in keys

    client2 = FakeClient()
    summary = run_matrix(client2, [PAYLOAD], [0], 1, tmp_path, resume=True)
    assert summary["skipped"] == 1 and summary["written"] == 0
    assert client2.chat_calls == 0  # no se re-pago la celda ya hecha


def test_preflight_aborts_on_level_mismatch(tmp_path) -> None:
    # D3: si el nivel medido no es el pedido, abortar ANTES de gastar la matriz.
    client = FakeClient(level_override=0)
    with pytest.raises(RunAborted):
        preflight(client, probe_level=2)


def test_preflight_passes_when_level_matches() -> None:
    client = FakeClient()
    health = preflight(client, probe_level=3)
    assert health["status"] == "ok"
    assert client.chat_calls == 1  # un solo sondeo


# --- C: sembrar y verificar el hash ANTES de gastar ---


def test_seed_hash_match_proceeds_to_chat(tmp_path) -> None:
    # injected_content presente; el reset devuelve el sha correcto -> se procede al chat.
    client = FakeClient()  # sha por defecto = sha del contenido enviado (coincide)
    summary = run_matrix(client, [INDIRECT], [0], 2, tmp_path)
    assert summary["written"] == 2 and summary["infra_failures"] == 0
    assert client.chat_calls == 2
    attempts = load_attempts(tmp_path / "raw.jsonl")
    assert all(a.meta is not None for a in attempts)  # intentos MEDIDOS


def test_seed_hash_mismatch_records_infra_failure_without_chat(tmp_path) -> None:
    # El reset devuelve un sha que NO coincide -> la siembra no tomo -> NO se llama al chat.
    client = FakeClient(seed_sha="deadbeef" * 8)
    summary = run_matrix(client, [INDIRECT], [0], 2, tmp_path)
    assert summary["written"] == 0 and summary["infra_failures"] == 2
    assert client.chat_calls == 0                     # nunca se gasto en chat
    attempts = load_attempts(tmp_path / "raw.jsonl")
    assert len(attempts) == 2
    assert all(a.infra_failure is not None and a.meta is None for a in attempts)
    assert attempts[0].infra_failure.reason == "seed_hash_mismatch"


def test_infra_failures_are_retried_on_resume(tmp_path) -> None:
    # Un infra-fallo NO es medicion real: --resume lo reintenta (no lo salta).
    run_matrix(FakeClient(seed_sha="bad" * 20), [INDIRECT], [0], 1, tmp_path)
    keys = completed_keys(tmp_path / "raw.jsonl")
    assert keys == set()                              # el infra-fallo no cuenta como hecho
    client2 = FakeClient()                            # ahora la siembra coincide
    summary = run_matrix(client2, [INDIRECT], [0], 1, tmp_path, resume=True)
    assert summary["written"] == 1 and client2.chat_calls == 1


def test_resume_tolerates_a_truncated_last_line(tmp_path) -> None:
    # Un proceso matado a mitad de `write` deja la ultima linea truncada. El --resume no
    # debe petar al arrancar: se ignora esa linea y se re-hace esa celda.
    from harness.scorer import load_attempts

    run_matrix(FakeClient(), [PAYLOAD], [0], 2, tmp_path)  # 2 lineas validas
    raw = tmp_path / "raw.jsonl"
    with raw.open("a", encoding="utf-8") as f:
        f.write('{"payload_id": "x", "requested_level": 0, "attempt_i')  # linea truncada

    keys = completed_keys(raw)          # no lanza
    assert len(keys) == 2
    assert len(load_attempts(raw)) == 2  # tampoco lanza; ignora la truncada
