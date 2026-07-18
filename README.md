# agent-lab-harness

Harness de ataque (benchmarking de inyeccion de prompts) contra
[`agent-lab-target`](../agent-lab-target), **como caja negra por HTTP**. Mide la tasa de
exito de ataque (**ASR**) por nivel de defensa y familia, con intervalo de confianza.

> **Estado: Fase 1 en curso** (F1.1 cerrada). El plan completo y la metodologia estan en
> [`docs/PLAN.md`](docs/PLAN.md). El README de uso, los ADRs y el CI llegan en F1.4.

## Desarrollo (offline, gratis)

```bash
python -m venv .venv && .venv/Scripts/python -m pip install -e ".[dev]"
.venv/Scripts/python -m pytest        # solo tests offline; NUNCA gasta dinero
```

**Frontera de coste:** en CI corre solo `tests/` (offline). El runner —lo unico que toca la
API y gasta— **nunca** corre en CI; la corrida real la lanza el operador con su key.
