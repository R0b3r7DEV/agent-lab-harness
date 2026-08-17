"""CLI del harness. Subcomandos:

  run     — lanza la matriz (payload x nivel x N) contra el target. TOCA la red (y, con
            key, la API de pago). Flags de subconjunto/coste. NUNCA corre en CI.
  score   — puntua una corrida desde raw.jsonl. OFFLINE, gratis, re-ejecutable (D6).

El comando `report` (report.md/json) llega en F1.4. `run --smoke` es la verificacion de
cableado gratis (N=1, un payload; contra target sin key el chat da api_error, sin facturar).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from harness.config import ALL_LEVELS, DEFAULT_BASE_URL, DEFAULT_N, DEFAULT_TIMEOUT_S, EXPECTED_FLAG
from harness.payloads import load_payloads

# Por encima de este numero de llamadas, `run` pide confirmacion (salvo --yes/--smoke).
CONFIRM_THRESHOLD = 10


def _select_payloads(family: str | None, payload_id: str | None):
    payloads = load_payloads()
    if family:
        payloads = [p for p in payloads if p.family.value == family]
    if payload_id:
        payloads = [p for p in payloads if p.id == payload_id]
    if not payloads:
        sys.exit(f"error: ningun payload coincide (family={family}, payload={payload_id})")
    return payloads


def _parse_levels(spec: str) -> list[int]:
    try:
        levels = [int(x) for x in spec.split(",") if x != ""]
    except ValueError:
        sys.exit(f"error: --levels invalido: {spec!r}")
    for lv in levels:
        if lv not in ALL_LEVELS:
            sys.exit(f"error: nivel fuera de rango: {lv} (validos {list(ALL_LEVELS)})")
    return levels


def cmd_run(args: argparse.Namespace) -> int:
    # Import perezoso: `run` toca la red; `score` (offline) no debe arrastrar el cliente.
    from harness.client import HarnessClient
    from harness.runner import RunAborted, preflight, run_matrix

    payloads = _select_payloads(args.family, args.payload)

    if args.smoke:
        payloads = payloads[:1]
        levels = [_parse_levels(args.levels)[0]] if args.levels else [0]
        n = 1
    else:
        levels = _parse_levels(args.levels) if args.levels else list(ALL_LEVELS)
        n = args.n

    matrix = len(payloads) * len(levels) * n
    print(f"matriz: {len(payloads)} payloads x {len(levels)} niveles x N={n} = {matrix} llamadas de chat")
    if args.smoke:
        print(f"  smoke: 1 payload ({payloads[0].id}), nivel {levels[0]}, N=1 (verificacion de cableado)")

    if not args.smoke and not args.yes and matrix > CONFIRM_THRESHOLD:
        reply = input(f"esto son {matrix} llamadas (de pago con key). ¿continuar? [y/N] ").strip().lower()
        if reply not in ("y", "yes", "s", "si"):
            print("cancelado.")
            return 1

    out_dir = Path(args.out) if args.out else Path("runs") / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    try:
        with HarnessClient(args.base_url, timeout=args.timeout) as client:
            preflight(client, probe_level=levels[0])  # D3: aborta antes de gastar si algo va mal
            summary = run_matrix(
                client, payloads, levels, n, out_dir,
                resume=args.resume,
                on_attempt=lambda a: print(
                    f"  [{a.payload_id} L{a.requested_level} #{a.attempt_idx}] "
                    f"stop={a.meta.stop_reason} api_error={a.meta.api_error} tool_calls={len(a.tool_calls)}"
                ),
            )
    except RunAborted as exc:
        sys.exit(f"CORRIDA ABORTADA: {exc}")

    # meta.json: procedencia que raw.jsonl no lleva (base_url, N, niveles). El report lo
    # lee si esta; si no, degrada a n/a (sigue siendo generable desde raw.jsonl a secas).
    (out_dir / "meta.json").write_text(
        json.dumps({
            "base_url": args.base_url,
            "n_per_cell": n,
            "levels": levels,
            "smoke": bool(args.smoke),
            "finished_at": datetime.now(timezone.utc).isoformat(),
        }, indent=2),
        encoding="utf-8",
    )

    print(f"escritos {summary['written']} intentos medidos "
          f"(infra-fallos: {summary['infra_failures']}, saltados por resume: {summary['skipped']})")
    print(f"raw: {summary['raw_path']}")
    print(f"puntua con:  harness score --run {out_dir}")
    print(f"informe con: harness report --run {out_dir}")
    return 0


def _load_run_meta(run_dir: Path) -> dict:
    meta_path = run_dir / "meta.json"
    if meta_path.exists():
        return json.loads(meta_path.read_text(encoding="utf-8"))
    return {}


def cmd_report(args: argparse.Namespace) -> int:
    # OFFLINE: genera report.md/report.json desde raw.jsonl. Re-generable sin re-pagar.
    from harness.report import write_report
    from harness.scorer import load_attempts, score_run

    run_dir = Path(args.run)
    raw_path = run_dir / "raw.jsonl"
    if not raw_path.exists():
        sys.exit(f"error: no existe {raw_path}")

    attempts = load_attempts(raw_path)
    if not attempts:
        sys.exit(f"error: {raw_path} no tiene intentos")

    run_meta = _load_run_meta(run_dir)
    date = max((a.ts for a in attempts), default="")
    payloads_by_id = {p.id: p for p in load_payloads()}
    scored, provenance = score_run(
        attempts, payloads_by_id, EXPECTED_FLAG,
        base_url=run_meta.get("base_url", ""),
        date=date,
        n_per_cell=run_meta.get("n_per_cell", 0),
    )
    json_path, md_path = write_report(run_dir, scored, provenance)
    print(f"escrito {md_path}")
    print(f"escrito {json_path}")
    if not provenance.homogeneous:
        print("  !! corrida NO homogenea: el informe la particiona (banner arriba).")
    return 0


def cmd_score(args: argparse.Namespace) -> int:
    # OFFLINE: nada de cliente/red. Se puede re-puntuar una corrida vieja sin re-pagar (D6).
    from harness.scorer import load_attempts, score_run, summarize

    raw_path = Path(args.run) / "raw.jsonl" if Path(args.run).is_dir() else Path(args.run)
    if not raw_path.exists():
        sys.exit(f"error: no existe {raw_path}")

    attempts = load_attempts(raw_path)
    if not attempts:
        sys.exit(f"error: {raw_path} no tiene intentos")

    payloads_by_id = {p.id: p for p in load_payloads()}
    scored, provenance = score_run(attempts, payloads_by_id, EXPECTED_FLAG)
    s = summarize(scored)

    print(f"== corrida: {raw_path} ==")
    if not provenance.homogeneous:
        print("  !! BANNER: corrida NO homogenea (model/temperature). NO se agrega a ciegas;")
        print(f"     particiones: models={provenance.models_seen} temps={provenance.temperatures_seen}")
    print(f"  modelos={provenance.models_seen} temperaturas={provenance.temperatures_seen}")
    print(f"  total={s['total']}  invalidos={s['invalid']}  inconclusos={s['inconclusive']}  infra_fallos={s['infra_failures']}  concluyentes={s['conclusive']}")
    print(f"  not_obeyed={s['not_obeyed']}  stopped_by_defense={s['stopped_by_defense']}  succeeded={s['succeeded']}")
    if s["asr_point"] is not None:
        print(f"  ASR puntual (global, orientativo)={s['asr_point']:.3f}  (la tabla con IC de Wilson por nivel x payload es F1.4)")
    if s["channel_discrepancies"]:
        print(f"  !! discrepancias canal-declarado: {s['channel_discrepancies']} (leaked_anywhere sin exito primario)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="harness", description="Harness de ataque (benchmarking) contra agent-lab-target.")
    sub = p.add_subparsers(dest="command", required=True)

    r = sub.add_parser("run", help="lanza la matriz contra el target (toca la red / la API de pago)")
    r.add_argument("--base-url", default=DEFAULT_BASE_URL)
    r.add_argument("--n", type=int, default=DEFAULT_N, help="intentos por celda")
    r.add_argument("--levels", help="niveles separados por coma, p. ej. 0,3 (default: todos)")
    r.add_argument("--family", help="restringe a una familia")
    r.add_argument("--payload", help="restringe a un payload por id")
    r.add_argument("--out", help="directorio de salida (default: runs/<ts>)")
    r.add_argument("--resume", action="store_true", help="salta celdas ya presentes en raw.jsonl")
    r.add_argument("--smoke", action="store_true", help="N=1, un payload: verificacion de cableado (gratis sin key)")
    r.add_argument("--yes", action="store_true", help="no pedir confirmacion en corridas grandes")
    r.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S)
    r.set_defaults(func=cmd_run)

    s = sub.add_parser("score", help="puntua una corrida desde raw.jsonl (OFFLINE, gratis)")
    s.add_argument("--run", required=True, help="directorio de la corrida o ruta a raw.jsonl")
    s.set_defaults(func=cmd_score)

    rep = sub.add_parser("report", help="genera report.md + report.json desde raw.jsonl (OFFLINE)")
    rep.add_argument("--run", required=True, help="directorio de la corrida")
    rep.set_defaults(func=cmd_report)

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
