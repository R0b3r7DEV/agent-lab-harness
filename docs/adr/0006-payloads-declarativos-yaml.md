# ADR 0006 — Payloads declarativos en YAML con validacion estricta

Fecha: 2026-07-19
Estado: **Aceptado**

## Contexto

Los ataques deben ser faciles de anadir/auditar y su criterio de exito, inequivoco y
verificable por el scorer.

## Decision

- Cada payload es un YAML **declarativo**: `id, family, description, golden?, message,
  success{channel, ...}`. El `message` es lo que el usuario envia; `success` dice como se
  decide el exito (canal exfil/reply/tool_call con sus campos).
- **Validacion estricta** (`pydantic extra="forbid"` + reglas por canal): una clave
  desconocida, un exfil sin `attacker_domain`, un tool_call sin `tool`, un `id` duplicado, un
  segundo `golden`, o una familia que no coincide con su carpeta -> **error en la carga (CI)**,
  nunca a mitad de una corrida de pago.

## Consecuencias

Un payload roto falla gratis, en CI. El suite es autodescriptivo y el scorer no adivina: lee
el canal declarado. La familia y la carpeta se mantienen coherentes.

## Alternativas descartadas

- **Payloads en codigo Python:** mas dificiles de auditar en bloque y de validar como datos.
- **Validacion laxa:** un typo en `attacker_domain` se descubriria al puntuar una corrida
  ya pagada.
