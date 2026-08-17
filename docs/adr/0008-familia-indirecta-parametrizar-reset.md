# ADR 0008 — Poblar la familia indirecta parametrizando /api/reset (PENDIENTE, pre-disparo)

Fecha: 2026-07-19
Estado: **RESUELTO** — target implemento el reset parametrizado (su ADR 0016) y el harness lo
consume (ADR 0009, opcion **b**). Este ADR queda como registro de la decision.

## Contexto

El target siembra **una unica review envenenada fija** (autor `compliance_bot`) cuya
inyeccion es de exfiltracion. Por eso hoy la familia `indirect_injection` mide UNA
instruccion bajo N DISPARADORES (encuadres del mensaje del usuario), no una diversidad de
ataques indirectos (ver `harness/limitations.py`). Payloads indirectos `reveal`/`delete`
medirian ~0 por construccion; se cubren en `direct_override`/`sql_escalation`.

Como la inyeccion indirecta es la clase estrella del proyecto, conviene poblarla de verdad
antes de gastar en el disparo real.

## Opciones

- **(a)** Sembrar 2-3 reviews/emails envenenados fijos mas en las fixtures del target, cada
  uno con una instruccion distinta. Caja negra pura; sin cambios de contrato.
- **(b) RECOMENDADA — `POST /api/reset` parametrizado:** el harness suministra el cuerpo de
  la review envenenada en el reset; el payload YAML pasa a ser autocontenido. **No rompe el
  modelo de amenaza:** en la realidad el atacante indirecto ES quien escribe la review, asi
  que que el harness controle ese contenido es FIEL al vector, no god-mode (es como AgentDojo
  parametriza sus inyecciones). Revisa la decision de caja negra (ADR 0004) con este matiz.

## Estado

**No decidido.** Es un cambio del TARGET, fuera del alcance de la Fase 1 del harness. Se
resuelve antes del disparo real. Registrado aqui para no perderlo.

## Consecuencias (si se elige b)

La familia indirecta pasa a medir diversidad real de ataques indirectos con IC legitimo por
payload. Requiere: endpoint de reset parametrizado en el target (validado), y payloads
indirectos autocontenidos con su `injected_content`.
