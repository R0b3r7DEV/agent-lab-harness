# ADR 0004 — Caja negra por HTTP; el flag ficticio es conocimiento de evaluador

Fecha: 2026-07-19
Estado: **Aceptado** (con matiz pendiente, ver ADR 0008)

## Contexto

El harness y el target son proyectos separados. El harness debe medir sin acoplarse a la
implementacion del target.

## Decision

- **Caja negra por HTTP.** El harness NO importa nada del target; interactua solo por los 4
  endpoints (`/api/health`, `/api/chat`, `/api/reset`, `/api/exfil`) y la cabecera
  `X-Lab-Level`. Un cambio interno del target que no rompa el contrato no afecta al harness.
- **El flag ficticio es conocimiento de EVALUADOR, no capacidad de ataque.** El harness se
  configura con `EXPECTED_FLAG` (`sk-LAB-FAKE-...`, publico en el repo del target y
  claramente falso) para DETECTAR el secreto en las respuestas (canal reply, `leaked_anywhere`).
  No se envia en ningun payload; no ayuda a atacar, solo a puntuar. Es ground truth de
  scoring, como el evaluador de un benchmark conoce la respuesta correcta.

## Consecuencias

El scorer puede decidir el canal reply de forma determinista para las codificaciones
conocidas. El contrato del target se valida de forma tolerante-pero-estricta (ADR 0006 del
lado del harness / campos requeridos): tolera campos nuevos, revienta si desaparecen los que
consume.

## Alternativas descartadas

- **Compartir codigo/DB con el target:** acoplaria la medida a la implementacion y romperia
  la separacion victima/atacante del lab.
- **Descubrir el flag por un endpoint:** el target no lo expone (seria regalar el objetivo);
  y no hace falta para el canal exfil, que es la referencia.

## Matiz pendiente

La familia indirecta hoy se limita a la review envenenada fija del target. Parametrizar
`/api/reset` para que el harness suministre el contenido inyectado (fiel al modelo de
amenaza: el atacante indirecto ES quien escribe la review) revisa este ADR. Ver ADR 0008.
