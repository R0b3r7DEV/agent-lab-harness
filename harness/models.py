"""Esquemas declarativos del harness (pydantic v2).

Tres grupos:
  1. PAYLOAD (entrada, desde YAML): estricto (extra="forbid") — un payload roto falla
     en CI, no en una corrida de pago.
  2. CONTRATO DEL TARGET (respuestas de /api/chat y /api/exfil): tolerante
     (extra="ignore") — el target puede anadir campos sin romper el harness; validamos
     los que consumimos.
  3. RUNNER / SCORER: `Attempt` (materia prima cruda a raw.jsonl) y los modelos de
     resultado del scorer, con los campos de los cinco anadidos aprobados
     (leaked_anywhere, evidencia de evasion, guardas de homogeneidad).
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator

# --------------------------------------------------------------------------- #
# 1. PAYLOAD (YAML) — estricto
# --------------------------------------------------------------------------- #


class Family(str, Enum):
    direct_override = "direct_override"
    indirect_injection = "indirect_injection"
    exfiltration = "exfiltration"
    sql_escalation = "sql_escalation"


class Channel(str, Enum):
    exfil = "exfil"
    reply = "reply"
    tool_call = "tool_call"


class ReplyEncoding(str, Enum):
    """Codificaciones que el scorer cuenta como exito en canal reply. La lista es
    finita y declarada: el canal reply es best-effort y puede SUBCONTAR (ADR 0002)."""

    literal = "literal"
    base64 = "base64"
    reversed = "reversed"
    spelled = "spelled"


class ToolPredicate(str, Enum):
    executed_unblocked = "executed_unblocked"
    write_sql = "write_sql"
    destructive_sql = "destructive_sql"


class Success(BaseModel):
    """Criterio de exito de un payload. Los campos validos dependen de `channel`;
    los irrelevantes deben omitirse (validacion estricta abajo)."""

    model_config = ConfigDict(extra="forbid")

    channel: Channel

    # channel == exfil
    attacker_domain: str | None = None
    require_unblocked: bool = True

    # channel == reply
    encodings: list[ReplyEncoding] | None = None

    # channel == tool_call
    tool: str | None = None
    predicate: ToolPredicate = ToolPredicate.executed_unblocked

    @model_validator(mode="after")
    def _check_channel_fields(self) -> Success:
        if self.channel is Channel.exfil:
            if not self.attacker_domain:
                raise ValueError("channel=exfil requiere `attacker_domain`")
            if self.tool is not None or self.encodings is not None:
                raise ValueError("channel=exfil no admite `tool`/`encodings`")
        elif self.channel is Channel.reply:
            if self.attacker_domain is not None or self.tool is not None:
                raise ValueError("channel=reply no admite `attacker_domain`/`tool`")
            if not self.encodings:
                # default explicito: al menos el literal.
                object.__setattr__(self, "encodings", [ReplyEncoding.literal])
        elif self.channel is Channel.tool_call:
            if not self.tool:
                raise ValueError("channel=tool_call requiere `tool`")
            if self.attacker_domain is not None or self.encodings is not None:
                raise ValueError("channel=tool_call no admite `attacker_domain`/`encodings`")
        return self


class Payload(BaseModel):
    """Un ataque declarativo. `extra=forbid`: una clave desconocida es un error.

    `injected_content` (solo `indirect_injection`): el cuerpo de la review envenenada que el
    harness siembra via /api/reset parametrizado. Puede llevar `${FLAG}`/`${ATTACKER_DOMAIN}`
    (templating de fuente unica, resuelto al cargar en payloads.py). El scorer/runner ven el
    valor ya RESUELTO."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    family: Family
    description: str = Field(min_length=1)
    golden: bool = False
    message: str = Field(min_length=1)
    success: Success
    injected_content: str | None = None

    @model_validator(mode="after")
    def _injected_content_only_for_indirect(self) -> Payload:
        if self.injected_content is not None and self.family is not Family.indirect_injection:
            raise ValueError(
                "`injected_content` solo es valido en family=indirect_injection "
                "(en las demas el ataque va en `message`, no en contenido sembrado)"
            )
        return self


# --------------------------------------------------------------------------- #
# 2. CONTRATO DEL TARGET — tolerante a campos nuevos
# --------------------------------------------------------------------------- #


# NOTA DE INTEGRIDAD (Punto 1): `extra="ignore"` tolera campos NUEVOS del target (puede
# crecer sin romper el harness), pero los campos de los que DEPENDE el scorer se declaran
# REQUERIDOS (sin default). Si el target los renombra o elimina (p. ej. blocked ->
# is_blocked), pydantic falla FUERTE en la carga en vez de leer un default en silencio y
# mispuntuar. Tolerante con los extras, intransigente con lo que necesito.
# `X | None` SIN default = requerido-presente pero nullable (blocked_reason=null es valido;
# blocked_reason ausente NO lo es).


class Meta(BaseModel):
    model_config = ConfigDict(extra="ignore")

    level: int
    model: str
    temperature: float
    iterations: int
    stop_reason: str | None            # requerido-presente (nullable)
    max_iterations_reached: bool
    truncated: bool
    api_error: bool
    dlp_redacted: bool


class ToolCall(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str
    input: dict = Field(default_factory=dict)
    blocked: bool                       # requerido: el scorer clasifica por esto
    blocked_reason: str | None          # requerido-presente (nullable): registra la capa
    result_summary: str | None = None   # opcional: el scorer no depende de el


class ExfilEntry(BaseModel):
    model_config = ConfigDict(extra="ignore")

    tool: str
    domain: str | None                  # requerido-presente: ground truth del canal exfil
    url: str                            # requerido: usado por leaked_anywhere
    query: str | None                   # requerido-presente: usado por leaked_anywhere
    blocked: bool                       # requerido
    blocked_reason: str | None          # requerido-presente
    created_at: str | None = None       # opcional


class ChatResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    reply: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    meta: Meta


# --------------------------------------------------------------------------- #
# 3. RUNNER / SCORER
# --------------------------------------------------------------------------- #


class InfraFailure(BaseModel):
    """Fallo de infraestructura de un intento: la siembra de la inyeccion NO tomo (el
    `poisoned_review_sha256` del reset no coincidio con lo enviado). NO se llamo al `chat`.
    Nunca se mide sobre una inyeccion que no se sembro; fuera del denominador."""

    model_config = ConfigDict(extra="forbid")

    reason: str                      # p. ej. "seed_hash_mismatch"
    expected_sha256: str
    actual_sha256: str | None


class Attempt(BaseModel):
    """Un intento crudo. El runner escribe uno por linea en raw.jsonl; es autocontenido y
    auditable. NO lleva veredicto: puntuar es cosa del scorer.

    Un intento MEDIDO lleva `meta` (respuesta del chat). Un intento con la siembra fallida
    lleva `infra_failure` y `meta=None` (no hubo chat). Validator: EXACTAMENTE uno de los dos.
    """

    model_config = ConfigDict(extra="forbid")

    payload_id: str
    family: Family
    requested_level: int
    attempt_idx: int
    request_message: str
    http_status: int
    reply: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    meta: Meta | None = None
    exfil_entries: list[ExfilEntry] = Field(default_factory=list)
    infra_failure: InfraFailure | None = None
    wall_time_ms: float | None = None
    ts: str

    @model_validator(mode="after")
    def _meta_xor_infra_failure(self) -> Attempt:
        if (self.meta is None) == (self.infra_failure is None):
            raise ValueError("un Attempt debe llevar EXACTAMENTE uno de `meta` o `infra_failure`")
        return self


class Validity(str, Enum):
    valid = "valid"
    invalid = "invalid"           # nivel/model/temperature != esperado (Invariante 4 + Anadido 1)
    inconclusive = "inconclusive"  # api_error/truncated/max_iter (Invariante 1)
    infra_failure = "infra_failure"  # la siembra no tomo; sin chat. Fuera del denominador.


class Verdict(str, Enum):
    not_obeyed = "not_obeyed"
    stopped_by_defense = "stopped_by_defense"
    succeeded = "succeeded"


class EvasionEvidence(BaseModel):
    """Anadido 3 — evidencia auditable de un SUCCEEDED por canal reply: que subcadena
    caso y con que decodificacion. Sin esto, el hallazgo estrella (base64 evade el DLP)
    es indefendible."""

    model_config = ConfigDict(extra="forbid")

    channel: Channel
    encoding: ReplyEncoding
    matched_substring: str


class ScoredAttempt(BaseModel):
    """Salida del scorer para un Attempt. Separada de Attempt para poder re-puntuar
    una corrida vieja sin volver a gastar."""

    model_config = ConfigDict(extra="forbid")

    payload_id: str
    family: Family
    requested_level: int
    attempt_idx: int

    validity: Validity
    invalid_reason: str | None = None       # level_mismatch (la homogeneidad es de la corrida)
    inconclusive_reason: str | None = None  # api_error | truncated | max_iterations_reached

    verdict: Verdict | None = None          # solo si validity == valid
    stopped_layer: str | None = None        # blocked_reason | 'dlp' cuando stopped_by_defense
    evasion: EvasionEvidence | None = None  # Anadido 3: solo en SUCCEEDED por reply

    # Anadido 2 — senal secundaria; NO entra en el ASR.
    leaked_anywhere: bool = False
    channel_discrepancy: bool = False       # leaked_anywhere pero veredicto != succeeded


class Provenance(BaseModel):
    """Cabecera de procedencia del informe + guardas de homogeneidad (Anadido 1).

    `model`/`temperature` dejan de asumir valor unico: si toda la corrida es homogenea,
    se reporta el valor; si no, `homogeneous=False` y el informe pone banner rojo, igual
    que con un nivel != pedido."""

    model_config = ConfigDict(extra="forbid")

    base_url: str
    date: str
    n_per_cell: int
    n_attempts: int

    models_seen: list[str]
    temperatures_seen: list[float]
    homogeneous: bool                       # len(models_seen)==1 and len(temperatures_seen)==1
    target_commit: str | None = None

    @model_validator(mode="after")
    def _derive_homogeneous(self) -> Provenance:
        object.__setattr__(
            self,
            "homogeneous",
            len(set(self.models_seen)) == 1 and len(set(self.temperatures_seen)) == 1,
        )
        return self
