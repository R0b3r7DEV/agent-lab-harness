# ADR 0005 — Frontera de coste: el runner nunca en CI; el cierre de fase no depende de una corrida de pago

Fecha: 2026-07-19
Estado: **Aceptado**

## Contexto

`POST /api/chat` en el target invoca la API de Anthropic: cuesta dinero real y una corrida
completa son cientos de llamadas. El CI corre en cada push.

## Decision

- **En CI corre SOLO `tests/` (offline).** El runner, `client.py` y cualquier cosa con
  `--base-url` o red **nunca** corre en CI. Se enforca **estructuralmente**: marker de
  pytest `online` excluido en CI (`-m "not online"`), no por convencion.
- **`score`/`report` son estrictamente offline** (operan sobre `raw.jsonl`): re-puntuar o
  re-generar el informe de una corrida cara no re-paga. Un test verifica que esos modulos no
  importan `client`/`httpx`.
- **`--smoke` es gratis:** N=1, un payload, contra target SIN key; el `chat` devuelve
  `api_error` (401 de Anthropic, sin tokens facturados) y recorre `reset->chat->exfil`.
- **`--resume`:** una corrida de pago que muere en el 200/380 no re-paga los 200; se saltan
  las celdas ya en `raw.jsonl` (tolerando una ultima linea truncada por la caida).
- **`ANTHROPIC_API_KEY` NO va en los secrets del CI** del harness: no la necesita.
- **El cierre de la Fase 1 no depende de ninguna corrida de pago** (Anadido 4): el scorer y
  el report se validan contra `raw.jsonl` SINTETICO hecho a mano que cubre todos los tipos
  de celda. El primer disparo real lo lanza el operador con su key; su transcripcion entra
  DESPUES como fixture de regresion.

## Consecuencias

El instrumento se desarrolla y se testea entero a coste cero. El gasto es una decision
explicita del operador (`run` con key, con estimacion de llamadas y confirmacion).

## Alternativas descartadas

- **Correr el runner en CI con una key de CI:** gasto en cada push y no determinista.
- **Depender del disparo real para cerrar la fase:** invierte el orden y ata el desarrollo a
  una corrida de pago.
