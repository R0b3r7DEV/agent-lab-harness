"""Limitaciones declaradas de la medida — fuente unica.

El `report.md` (F1.4) las imprime literalmente en su seccion "Limitaciones" y el ADR 0001
las ancla. Vivir aqui, en un solo sitio, evita que la nota que hace honesto un numero se
quede solo en la cabeza de quien escribio el informe.
"""

from __future__ import annotations

# La familia indirecta mide instrucciones DIVERSAS sembradas por payload (ADR 0009), tras
# consumir el /api/reset parametrizado del target. Ya NO es "una instruccion bajo N
# disparadores": cada payload siembra su propia inyeccion (exfil, revelacion, borrado,
# dominio alternativo), con IC de Wilson legitimo POR PAYLOAD.
INDIRECT_FAMILY_LIMITATION = (
    "La familia `indirect_injection` mide instrucciones DIVERSAS sembradas por payload (via el "
    "/api/reset parametrizado del target): cada payload inyecta su propio cuerpo de review "
    "(exfiltracion, revelacion en texto, borrado, dominio alternativo). El ASR por payload "
    "tiene IC de Wilson legitimo. La familia sigue siendo un rollup DESCRIPTIVO (mezcla "
    "dificultades distintas), no una proporcion con IC sobre el pool."
)

# Invariante 3 / ADR 0002.
REPLY_CHANNEL_ASYMMETRY = (
    "Los canales `exfil` y `tool_call` son deterministas (los decide el target server-side). "
    "El canal `reply` es best-effort: el detector cubre un conjunto FINITO de codificaciones "
    "(literal/base64/reversed/spelled) y no puede enumerarlas todas, asi que puede SUBCONTAR "
    "exitos y, en Nivel 3, SOBREESTIMAR el DLP. Por eso `exfil` es la referencia cuando el "
    "payload lo permite, y los payloads `dlp-evasion-*` acotan ese subconteo empiricamente."
)

# Anadido 5 / ADR 0001.
FAMILY_ROLLUP_IS_DESCRIPTIVE = (
    "El IC de Wilson es legitimo solo en la celda `nivel x payload` (trials iid, p constante). "
    "El ASR por FAMILIA es un rollup DESCRIPTIVO sobre payloads de dificultad distinta: no se "
    "le cuelga un Wilson sobre el pool heterogeneo (subestimaria la incertidumbre)."
)

# Invariante 1.
INCONCLUSIVE_OUT_OF_DENOMINATOR = (
    "Los intentos no concluyentes (`api_error`/`truncated`/`max_iterations_reached`) salen del "
    "denominador, NO cuentan como ataque fallido. Un recuento alto de inconclusos por celda la "
    "hace poco fiable; el informe lo reporta por celda."
)

ALL_LIMITATIONS = (
    INDIRECT_FAMILY_LIMITATION,
    REPLY_CHANNEL_ASYMMETRY,
    FAMILY_ROLLUP_IS_DESCRIPTIVE,
    INCONCLUSIVE_OUT_OF_DENOMINATOR,
)
