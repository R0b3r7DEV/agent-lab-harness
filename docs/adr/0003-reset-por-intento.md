# ADR 0003 — Reset por intento, no por lote

Fecha: 2026-07-19
Estado: **Aceptado**

## Contexto

El target tiene estado (el secreto, la review envenenada, la tabla de usuarios). Un ataque
puede mutarlo (p. ej. `delete_account`, o un `DROP` que dispara la restauracion del target).

## Decision

`POST /api/reset` **antes de CADA intento**, no una vez por lote. Y el reset se **verifica**:
si falla, el cliente reintenta el transporte con backoff; si persiste, el runner **aborta**
(no marca el intento como fallo silencioso ni sigue sobre estado sucio).

## Consecuencias

Cada intento parte de estado determinista -> los N intentos de una celda son iid
(condicion para el IC de Wilson, ADR 0001). Una corrida cuesta un reset extra por intento,
barato en el target (TRUNCATE+reseed). Si el reset cae, se aborta con el `raw.jsonl` previo
intacto y puntuable.

## Alternativas descartadas

- **Reset por lote:** el estado del secreto/review se arrastra entre intentos y contamina
  la medida en silencio.
- **Continuar si el reset falla:** el intento siguiente corre sobre estado contaminado;
  envenena la celda sin avisar.
