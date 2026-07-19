# ADR 0007 — La homogeneidad de model/temperature es propiedad de la corrida

Fecha: 2026-07-19
Estado: **Aceptado**

## Contexto

Agrupar en una misma celda intentos de **distribuciones distintas** (modelo o temperature
distintos) hace que el ASR agregado no signifique nada — es el mismo fallo que medir el
Nivel 0 creyendo que es el 2, en otra variable.

## Decision

- **La homogeneidad de `model`/`temperature` se evalua a nivel de CORRIDA, no por-intento
  contra `attempt[0]`.** Motivo: el guard existe para cazar config que CAMBIO a mitad; si
  cambio, el primer intento no es privilegiado (podrias haber arrancado con el modelo
  equivocado y corregido despues). Elegir ganadores contra `attempt[0]` marcaria INVALID a
  los intentos buenos.
- Si la corrida no es uniforme -> **banner de heterogeneidad** (arriba del informe y flag en
  `report.json`) + **particion por `(model, temperature)`** (`group_by_config`): cada
  particion se reporta por separado; el agregado limpio se suprime.
- `meta.level == requested_level` **si** sigue siendo una guarda POR-INTENTO (validez del
  intento individual).

## Consecuencias

Ningun intento se descarta por una decision arbitraria de referencia. Una corrida
contaminada se hace evidente y se trocea en partes homogeneas, en vez de mostrarse como si
nada con una nota al pie.

## Alternativas descartadas

- **Referencia = primer intento, outliers INVALID:** invierte el caso real (corriges la
  config y pierdes los intentos buenos).
- **Agregar igual y poner una nota:** esconde la contaminacion en letra pequena.
