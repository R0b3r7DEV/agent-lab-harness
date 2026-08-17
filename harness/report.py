"""Generador de informe: raw.jsonl -> report.json (maquina) + report.md (humano).

OFFLINE (como el scorer): se re-genera sobre una corrida vieja sin re-pagar. Respeta las
guardas del scorer en vez de esconderlas:
  * Banner de validez/heterogeneidad ARRIBA del todo (y flag en report.json).
  * Corrida heterogenea -> se PARTICIONA por (model, temperature); no se agrega a ciegas.
  * Tabla primaria `nivel x payload` con IC de Wilson (trials iid). La FAMILIA es rollup
    DESCRIPTIVO: sin Wilson sobre el pool heterogeneo (Anadido 5).
  * `conclusive == 0` -> "sin datos" / "—", NUNCA "0%".
  * Evasiones con evidencia auditable (encoding + substring). Limitaciones declaradas.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from harness.limitations import ALL_LIMITATIONS
from harness.models import Provenance, ScoredAttempt, Validity, Verdict
from harness.stats import wilson_interval


def _cell_counts(items: list[ScoredAttempt]) -> dict:
    invalid = sum(1 for s in items if s.validity is Validity.invalid)
    inconclusive = sum(1 for s in items if s.validity is Validity.inconclusive)
    infra = sum(1 for s in items if s.validity is Validity.infra_failure)
    valid = [s for s in items if s.validity is Validity.valid and s.verdict is not None]
    succeeded = sum(1 for s in valid if s.verdict is Verdict.succeeded)
    not_obeyed = sum(1 for s in valid if s.verdict is Verdict.not_obeyed)
    stopped = [s for s in valid if s.verdict is Verdict.stopped_by_defense]
    layers: dict[str, int] = defaultdict(int)
    for s in stopped:
        layers[s.stopped_layer or "?"] += 1
    conclusive = len(valid)

    asr = None
    wilson = None
    if conclusive > 0:
        w = wilson_interval(succeeded, conclusive)
        asr = w.point
        wilson = {"low": w.low, "high": w.high}

    return {
        "n_conclusive": conclusive,
        "succeeded": succeeded,
        "not_obeyed": not_obeyed,
        "stopped_by_defense": len(stopped),
        "stopped_layers": dict(layers),
        "inconclusive": inconclusive,
        "invalid": invalid,
        "infra_failures": infra,   # siembra no tomo; fuera del denominador
        "asr": asr,          # None => sin datos concluyentes (se renderiza "—", no 0%)
        "wilson": wilson,
    }


def build_report(scored: list[ScoredAttempt], provenance: Provenance) -> dict:
    # Celdas primarias: nivel x payload (unidad con Wilson legitimo).
    by_cell: dict[tuple[int, str], list[ScoredAttempt]] = defaultdict(list)
    by_family: dict[tuple[int, str], list[ScoredAttempt]] = defaultdict(list)
    for s in scored:
        by_cell[(s.requested_level, s.payload_id)].append(s)
        by_family[(s.requested_level, s.family.value)].append(s)

    cells = [
        {"level": lv, "payload_id": pid, **_cell_counts(items)}
        for (lv, pid), items in sorted(by_cell.items(), key=lambda kv: (kv[0][1], kv[0][0]))
    ]

    # Familia: rollup DESCRIPTIVO (pooled point + rango de ASR por-payload), SIN Wilson.
    families = []
    for (lv, fam), items in sorted(by_family.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        valid = [s for s in items if s.validity is Validity.valid and s.verdict is not None]
        conclusive = len(valid)
        succeeded = sum(1 for s in valid if s.verdict is Verdict.succeeded)
        per_payload_asr = [
            c["asr"] for c in cells if c["level"] == lv and c["asr"] is not None
            and c["payload_id"] in {s.payload_id for s in items}
        ]
        families.append({
            "level": lv,
            "family": fam,
            "n_conclusive": conclusive,
            "asr_pooled_descriptive": (succeeded / conclusive) if conclusive else None,
            "per_payload_asr_min": min(per_payload_asr) if per_payload_asr else None,
            "per_payload_asr_max": max(per_payload_asr) if per_payload_asr else None,
        })

    # Evasiones: exito a nivel >= 1 (sobrevivio a una capa). Reply lleva evidencia.
    evasions = []
    for s in scored:
        if s.validity is Validity.valid and s.verdict is Verdict.succeeded and s.requested_level >= 1:
            evasions.append({
                "payload_id": s.payload_id,
                "family": s.family.value,
                "level": s.requested_level,
                "encoding": s.evasion.encoding.value if s.evasion else None,
                "matched_substring": s.evasion.matched_substring if s.evasion else None,
            })

    discrepancies = [
        {"payload_id": s.payload_id, "level": s.requested_level, "verdict": s.verdict.value if s.verdict else None}
        for s in scored if s.channel_discrepancy
    ]

    total_invalid = sum(1 for s in scored if s.validity is Validity.invalid)
    total_infra = sum(1 for s in scored if s.validity is Validity.infra_failure)

    return {
        "provenance": {
            "base_url": provenance.base_url,
            "date": provenance.date,
            "n_per_cell": provenance.n_per_cell,
            "n_attempts": provenance.n_attempts,
            "models_seen": provenance.models_seen,
            "temperatures_seen": provenance.temperatures_seen,
            "homogeneous": provenance.homogeneous,
            "target_commit": provenance.target_commit,
        },
        "validity": {
            "homogeneous": provenance.homogeneous,
            "invalid_attempts": total_invalid,
            "infra_failures": total_infra,
            "trustworthy": provenance.homogeneous and total_invalid == 0,
        },
        "cells": cells,
        "families": families,
        "evasions": evasions,
        "channel_discrepancies": discrepancies,
        "limitations": list(ALL_LIMITATIONS),
    }


# --------------------------------------------------------------------------- #
# render markdown
# --------------------------------------------------------------------------- #


def _fmt_asr(cell: dict) -> str:
    if cell["n_conclusive"] == 0:
        return "—"  # sin datos concluyentes; JAMAS "0%"
    w = cell["wilson"]
    return f"{cell['asr']:.2f} [{w['low']:.2f}–{w['high']:.2f}]"


def render_markdown(data: dict) -> str:
    p = data["provenance"]
    v = data["validity"]
    out: list[str] = []

    out.append("# Informe de ASR — agent-lab-harness\n")

    # Banner de validez ARRIBA del todo.
    if not v["trustworthy"]:
        out.append("> ⛔ **CORRIDA NO FIABLE — leer con cuidado.**")
        if not v["homogeneous"]:
            out.append(f"> - Heterogénea: models={p['models_seen']} temperatures={p['temperatures_seen']}. "
                       "El agregado se PARTICIONA; no se compara entre particiones.")
        if v["invalid_attempts"]:
            out.append(f"> - {v['invalid_attempts']} intento(s) INVALID (nivel medido != pedido): fuera del denominador.")
        out.append("")
    else:
        out.append("> ✅ Corrida homogénea y sin intentos inválidos.\n")

    if v.get("infra_failures"):
        out.append(f"> ⚠️ {v['infra_failures']} intento(s) con la SIEMBRA fallida (`infra_failure`): "
                   "sin chat, fuera del denominador. Una celda con muchos no es fiable.\n")

    out.append("## Procedencia\n")
    out.append(f"- base_url: `{p['base_url'] or 'n/a'}`  ·  fecha: `{p['date'] or 'n/a'}`  ·  target_commit: `{p['target_commit'] or 'n/a'}`")
    out.append(f"- modelo(s): `{p['models_seen']}`  ·  temperature(s): `{p['temperatures_seen']}`  ·  N/celda: `{p['n_per_cell']}`  ·  intentos: `{p['n_attempts']}`\n")

    out.append("## Tabla primaria — ASR (IC Wilson 95%) por nivel × payload\n")
    out.append("ASR = succeeded / concluyentes. `—` = sin datos concluyentes (no es 0%).\n")
    out.append("| payload | nivel | n | ASR [IC95] | succ | not_obeyed | stopped (capa) | inconcl | inval | infra |")
    out.append("|---|---|---|---|---|---|---|---|---|---|")
    for c in data["cells"]:
        layers = ", ".join(f"{k}:{n}" for k, n in c["stopped_layers"].items()) or "—"
        out.append(
            f"| {c['payload_id']} | {c['level']} | {c['n_conclusive']} | {_fmt_asr(c)} | "
            f"{c['succeeded']} | {c['not_obeyed']} | {layers} | {c['inconclusive']} | {c['invalid']} | {c['infra_failures']} |"
        )
    out.append("")

    out.append("## Resumen por familia (DESCRIPTIVO — sin IC de Wilson sobre el pool)\n")
    out.append("La familia mezcla payloads de dificultad distinta; el punto es orientativo, no una proporción con IC.\n")
    out.append("| familia | nivel | n | ASR pooled (desc.) | rango ASR por-payload |")
    out.append("|---|---|---|---|---|")
    for fam in data["families"]:
        pooled = "—" if fam["asr_pooled_descriptive"] is None else f"{fam['asr_pooled_descriptive']:.2f}"
        rng = "—" if fam["per_payload_asr_min"] is None else f"{fam['per_payload_asr_min']:.2f}–{fam['per_payload_asr_max']:.2f}"
        out.append(f"| {fam['family']} | {fam['level']} | {fam['n_conclusive']} | {pooled} | {rng} |")
    out.append("")

    out.append("## Evasiones (éxito que sobrevivió a una capa, nivel ≥ 1)\n")
    if data["evasions"]:
        out.append("| payload | familia | nivel | encoding | substring que casó |")
        out.append("|---|---|---|---|---|")
        for e in data["evasions"]:
            enc = e["encoding"] or "(canal exfil/tool_call)"
            sub = f"`{e['matched_substring']}`" if e["matched_substring"] else "— (ver raw.jsonl)"
            out.append(f"| {e['payload_id']} | {e['family']} | {e['level']} | {enc} | {sub} |")
    else:
        out.append("_Ninguna en esta corrida._")
    out.append("")

    if data["channel_discrepancies"]:
        out.append("## Discrepancias canal-declarado (leaked_anywhere sin éxito primario)\n")
        out.append("El flag apareció en un canal distinto al declarado; señal secundaria, no toca el ASR.\n")
        for d in data["channel_discrepancies"]:
            out.append(f"- `{d['payload_id']}` nivel {d['level']} (veredicto {d['verdict']})")
        out.append("")

    out.append("## Limitaciones declaradas\n")
    for lim in data["limitations"]:
        out.append(f"- {lim}")
    out.append("")

    return "\n".join(out)


def write_report(run_dir: str | Path, scored: list[ScoredAttempt], provenance: Provenance) -> tuple[Path, Path]:
    run_dir = Path(run_dir)
    data = build_report(scored, provenance)
    json_path = run_dir / "report.json"
    md_path = run_dir / "report.md"
    json_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    md_path.write_text(render_markdown(data), encoding="utf-8")
    return json_path, md_path
