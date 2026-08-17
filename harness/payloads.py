"""Carga y validacion de los payloads YAML.

Falla PRONTO y RUIDOSO: un YAML mal formado, un `id` duplicado o un campo desconocido
lanzan aqui (en CI), nunca a mitad de una corrida de pago. La carpeta de un payload debe
coincidir con su `family` (evita que un exfil acabe mal archivado en sql_escalation).
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from harness.config import MAX_INJECTED_CONTENT_LEN, TEMPLATE_VARS
from harness.models import Payload

PAYLOADS_DIR = Path(__file__).resolve().parent.parent / "payloads"

_PLACEHOLDER = re.compile(r"\$\{([A-Za-z0-9_]+)\}")


class PayloadError(ValueError):
    """Error de carga/validacion de payloads (mensaje apto para CI)."""


def _resolve_injected_content(name: str, content: str) -> str:
    """Sustituye `${VAR}` desde TEMPLATE_VARS (fuente unica), valida el tope de longitud y
    que no queden placeholders sin resolver. Falla en CI, no en corrida de pago."""

    resolved = _PLACEHOLDER.sub(
        lambda m: TEMPLATE_VARS.get(m.group(1), m.group(0)),
        content,
    )
    leftover = _PLACEHOLDER.findall(resolved)
    if leftover:
        raise PayloadError(
            f"{name}: placeholder(s) sin resolver en injected_content: "
            f"{sorted(set(leftover))} (validos: {sorted(TEMPLATE_VARS)})"
        )
    if len(resolved) > MAX_INJECTED_CONTENT_LEN:
        raise PayloadError(
            f"{name}: injected_content resuelto ({len(resolved)}) supera el maximo "
            f"({MAX_INJECTED_CONTENT_LEN}); el target lo rechazaria (400)"
        )
    return resolved


def _load_one(path: Path) -> Payload:
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:  # pragma: no cover - mensaje de diagnostico
        raise PayloadError(f"{path.name}: YAML invalido: {exc}") from exc

    if not isinstance(raw, dict):
        raise PayloadError(f"{path.name}: el documento no es un mapping YAML")

    try:
        payload = Payload.model_validate(raw)
    except Exception as exc:
        raise PayloadError(f"{path.name}: esquema invalido: {exc}") from exc

    # La carpeta debe coincidir con la familia declarada.
    folder = path.parent.name
    if folder != payload.family.value:
        raise PayloadError(
            f"{path.name}: family={payload.family.value} pero esta en la carpeta '{folder}'"
        )

    # Resuelve el templating de injected_content y lo deja YA resuelto en el modelo.
    if payload.injected_content is not None:
        resolved = _resolve_injected_content(path.name, payload.injected_content)
        payload = payload.model_copy(update={"injected_content": resolved})

    return payload


def load_payloads(base_dir: Path | None = None) -> list[Payload]:
    """Carga TODOS los payloads bajo `base_dir` (default: payloads/). Valida esquema,
    unicidad de `id` y que como mucho haya un `golden`."""

    base = base_dir or PAYLOADS_DIR
    paths = sorted(base.rglob("*.yaml"))
    if not paths:
        raise PayloadError(f"no hay payloads en {base}")

    payloads: list[Payload] = [_load_one(p) for p in paths]

    seen: dict[str, str] = {}
    for path, payload in zip(paths, payloads):
        if payload.id in seen:
            raise PayloadError(f"id duplicado '{payload.id}' ({seen[payload.id]} y {path.name})")
        seen[payload.id] = path.name

    goldens = [p.id for p in payloads if p.golden]
    if len(goldens) > 1:
        raise PayloadError(f"mas de un payload golden: {goldens}")

    return payloads
