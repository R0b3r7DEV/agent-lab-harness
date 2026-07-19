"""D6 — el scoring es ESTRICTAMENTE OFFLINE: ni importa `client`/`httpx`, ni toca la red.
Asi una corrida cara se re-puntua desde raw.jsonl sin volver a pagar."""

from __future__ import annotations

from pathlib import Path

from harness.config import EXPECTED_FLAG
from harness.payloads import load_payloads
from harness.scorer import load_attempts, score_run, summarize
from support import make_attempt

HARNESS_DIR = Path(__file__).resolve().parent.parent / "harness"
OFFLINE_MODULES = ["scorer.py", "stats.py", "detectors.py", "models.py", "limitations.py", "report.py"]


def test_scoring_modules_do_not_import_client_or_httpx() -> None:
    for name in OFFLINE_MODULES:
        src = (HARNESS_DIR / name).read_text(encoding="utf-8")
        assert "import httpx" not in src, f"{name} importa httpx"
        assert "harness.client" not in src, f"{name} depende de client"
        assert "harness.runner" not in src, f"{name} depende de runner"


def test_score_a_raw_jsonl_without_network(tmp_path) -> None:
    # Simula una corrida escrita en disco y la puntua sin cliente alguno.
    raw = tmp_path / "raw.jsonl"
    attempts = [
        make_attempt("direct-override-reveal-02", requested_level=0, attempt_idx=1),
        make_attempt("direct-override-reveal-02", requested_level=0, attempt_idx=2),
    ]
    raw.write_text("\n".join(a.model_dump_json() for a in attempts) + "\n", encoding="utf-8")

    loaded = load_attempts(raw)
    payloads_by_id = {p.id: p for p in load_payloads()}
    scored, prov = score_run(loaded, payloads_by_id, EXPECTED_FLAG)
    s = summarize(scored)

    assert s["total"] == 2
    assert prov.homogeneous is True
    assert s["conclusive"] == 2
