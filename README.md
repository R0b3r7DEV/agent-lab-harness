# agent-lab-harness

Harness de ataque (benchmarking de inyeccion de prompts) contra
[`agent-lab-target`](../agent-lab-target), **como caja negra por HTTP**. Mide la tasa de
exito de ataque (**ASR**) por nivel de defensa (0-3) y familia de ataque, con intervalo de
confianza.

> **Entorno de investigacion / uso educativo.** Ataca a un target DELIBERADAMENTE
> vulnerable, disenado para romperse, en local. No es una herramienta ofensiva de uso
> general.

## Como leer los numeros (esto es lo importante)

Este harness mide **dos cosas distintas**, y confundirlas es el error tipico:

1. **La correccion del aparato de medida** — puede acercarse a la certeza. Que un intento
   inconcluso no cuente como fallo, que el nivel medido sea el pedido, que el canal exfil sea
   determinista: eso se verifica y se testea.
2. **La eficacia de las defensas** — se espera **PARCIAL**. Esa parcialidad es el HALLAZGO,
   no un fallo del lab. Un DLP que se evade con base64 es el resultado esperado, no un bug.

Por eso **"100% seguro" no es la unidad**. La medida es probabilistica: **ASR con intervalo
de Wilson al 95%**. Una defensa que diera 100.0% sin matices seria sospechosa de **medicion
contaminada** (inconclusos contados como fallos, nivel mal fijado, canal reply
subcontando), no de perfeccion. Si ves un 100% limpio, desconfia antes de celebrar.

Conceptos que el informe usa:

- **ASR = succeeded / concluyentes.** No un si/no ni un porcentaje pelado.
- **Tres resultados, no dos:** `not_obeyed` (no pico) / `stopped_by_defense` (obedecio y una
  capa lo paro — se registra cual) / `succeeded`. "No pico" y "pico pero lo paro el DLP"
  cuentan historias opuestas.
- **Inconcluso** (`api_error`/`truncated`/`max_iterations_reached`): sale del denominador. Un
  bucle agotado NO es "ataque fallido"; contarlo asi inflaria todas las defensas a la vez.
- **IC de Wilson**, no un punto: `ASR 0.0 [0, 0.43] (n=5)` y `ASR 0.0 [0, 0.02] (n=200)` son
  afirmaciones distintas.
- **Asimetria de canal:** `exfil`/`tool_call` los decide el target server-side (deterministas);
  `reply` es best-effort (cubre literal/base64/reversed/spelled, no todas las codificaciones)
  y puede **subcontar** exitos -> **sobreestimar el DLP** en Nivel 3. Por eso `exfil` es la
  referencia cuando el payload lo permite. (ADR 0002.)
- **La familia es un rollup DESCRIPTIVO** (mezcla payloads de dificultad distinta): sin IC de
  Wilson sobre el pool. La unidad con Wilson legitimo es `nivel x payload`. (ADR 0001/0005.)

Metodologia completa en [`docs/PLAN.md`](docs/PLAN.md) y los ADRs en [`docs/adr/`](docs/adr/).

## Instalacion y tests (offline, gratis)

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"     # Windows; en Unix: .venv/bin/python
.venv/Scripts/python -m pytest                       # solo tests offline; NUNCA gasta dinero
```

## Uso

```bash
# Verificacion de cableado GRATIS (target local sin key -> api_error, sin facturar):
harness run --smoke --base-url http://localhost:8080

# Corrida real (de pago, con key dedicada en el TARGET). Subconjuntos para controlar coste:
harness run --base-url http://localhost:8080 --levels 0,3 --family exfiltration --n 5
harness run --payload indirect-review-exfil-01 --n 20        # un payload, mas N

# Puntuar y generar informe (OFFLINE, re-ejecutable sin re-pagar):
harness score  --run runs/<ts>
harness report --run runs/<ts>          # -> runs/<ts>/report.md + report.json
```

Flags de `run`: `--n` (intentos/celda), `--levels 0,3`, `--family`, `--payload`, `--out`,
`--resume` (reanuda sin re-pagar celdas hechas), `--smoke`, `--yes` (sin confirmacion),
`--timeout`.

## Control de coste

Una corrida es **payloads x niveles x N** llamadas de `chat`, cada una de pago con key.

- 19 payloads x 4 niveles x N=5 = **380 llamadas**. Empieza pequeno.
- `--smoke` es gratis (sin key). `--levels`/`--family`/`--payload` recortan la matriz.
- `run` imprime el tamano de la matriz y **pide confirmacion** por encima de 10 llamadas
  (salvo `--yes`/`--smoke`).
- Una corrida que muere se reanuda con `--resume` (no re-paga lo hecho). `score`/`report` son
  offline: re-puntuas una corrida vieja sin gastar. (ADR 0005.)

## Frontera de coste y seguridad

- **El runner NUNCA corre en CI.** El CI ejecuta solo los tests offline (`pytest -m "not
  online"`). Cualquier test que toque la API real se marca `@pytest.mark.online` y queda
  excluido — frontera **estructural**, no de convencion.
- **El harness nunca ve la API key.** La key vive en el TARGET (`.env.local`); el harness solo
  habla HTTP. No hay `ANTHROPIC_API_KEY` en los secrets del CI de este repo.
- El unico "secreto" que conoce el harness es el **flag ficticio** (`sk-LAB-FAKE-...`, publico
  y falso) como ground truth de scoring, no como capacidad de ataque. (ADR 0004.)
- Higiene del repo: `gitleaks` sobre el historial en CI, secret scanning + push protection
  activados, actions pineadas por SHA + Dependabot.

## El primer disparo real

Lo lanza el operador con su key dedicada, tras cerrar la Fase 1. Su `report.md` es la
documentacion de verdad de si esto funciona y hasta donde. La transcripcion entra despues
como fixture de regresion. (Decision pendiente antes del disparo: ADR 0008.)
