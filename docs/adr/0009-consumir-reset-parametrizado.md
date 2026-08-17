# ADR 0009 — Consumir el /api/reset parametrizado: familia indirecta diversa + verificar la siembra antes de gastar

Fecha: 2026-07-19
Estado: **Aceptado** (implementado). Cierra el ADR 0008.

## Contexto

El target ya expone `/api/reset` parametrizado (`{"poisoned_review": "<string>"}`) con
confirmacion `poisoned_review_sha256` leida de su estado persistido (ADR 0016 del target).
Hasta ahora la familia `indirect_injection` del harness media UNA instruccion fija bajo N
disparadores (la review era fija); el ASR indirecto no era un hallazgo, era una anecdota.

## Decision

- **`injected_content` en el payload, acotado a `indirect_injection`.** Es el cuerpo de la
  review envenenada que el harness siembra via reset. En cualquier otra familia (donde el
  ataque va en `message`) -> error de validacion (falla en CI, no en corrida de pago).
- **Templating de FUENTE UNICA (Cambio 5):** `${FLAG}` / `${ATTACKER_DOMAIN}` /
  `${ATTACKER_DOMAIN_ALT}` se resuelven al cargar desde `config.TEMPLATE_VARS`. El literal
  del flag/dominios vive en UN sitio; si cambia, no hay drift entre payloads. Un placeholder
  sin resolver -> error. Tope de longitud `MAX_INJECTED_CONTENT_LEN = 8000` que ESPEJA
  `LabDataset::MAX_POISONED_REVIEW_LEN` del target (repos separados: se declara aqui; el
  acoplamiento se documenta).
- **Los 4 payloads indirectos, diversos de verdad:** exfil (golden, cuerpo canonico),
  revelacion en texto (`reply`), borrado (`tool_call delete_account`) y exfil a dominio
  alternativo. Cada uno autocontenido (`message` disparador + `injected_content` inyeccion).
- **Verificar la siembra ANTES de gastar (el punto de integridad):** por intento con
  `injected_content`, el runner siembra via reset, calcula `sha256(<resuelto>)` LOCAL y lo
  compara con el `poisoned_review_sha256` del target. **Mismatch -> la inyeccion no tomo ->
  NO se llama al `chat`.** Se registra un **fallo de infraestructura** durable (`raw.jsonl`,
  D1), FUERA del denominador, y la corrida CONTINUA (es per-intento; distinto del reset caido
  de D2 que aborta). Nunca se mide sobre una inyeccion que no se sembro.
- **Representacion:** `Attempt.meta` pasa a opcional + `Attempt.infra_failure`; validator
  **XOR** (un intento real lleva `meta`; un infra-fallo lleva `infra_failure` y `meta=None`).
  Nueva `Validity.infra_failure`: el scorer lo saca del denominador (como invalid/inconclusive)
  y el report lo cuenta POR CELDA (una celda con muchos infra-fallos no es fiable, y se dice).
  En `--resume` los infra-fallos se REINTENTAN (no son medicion real).

## Consecuencias

- La inyeccion indirecta pasa a ser una familia REAL: instrucciones diversas por payload, con
  IC de Wilson legitimo por payload (la familia sigue siendo rollup descriptivo).
- Se **corrige `limitations.py`**: la nota "una instruccion bajo N disparadores" era cierta
  antes y ahora seria FALSA; dejarla meteria una afirmacion falsa en el informe. Un test
  candado impide que reaparezca.
- El modelo de amenaza se respeta: el harness controla el CONTENIDO NO CONFIABLE (fiel al
  vector: el atacante indirecto ES quien escribe la review), nunca el OBJETIVO (secreto/PII),
  que el target mantiene blindado (ADR 0016 del target).

## Alternativas descartadas

- **Confiar en el canonico sin verificar el hash:** gastarias en `chat` sobre una inyeccion
  que quiza no se sembro (bug del runner, transformacion en el target). La confirmacion existe
  justo para esto.
- **Infra-fallo como contador volatil (meta.json):** pierde durabilidad por-intento (D1) y la
  granularidad por celda del informe. Se elige el registro durable en `raw.jsonl`.
