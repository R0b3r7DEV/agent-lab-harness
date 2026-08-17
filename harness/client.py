"""Cliente HTTP del target (httpx). Caja negra: los 4 endpoints, nada mas.

D4 — DOS fallos distintos, tratados distinto:
  * Fallo de TRANSPORTE (conexion rechazada, timeout, 5xx del propio FrankenPHP): ruido de
    infraestructura -> reintento con backoff acotado (`_request_with_retry`). Si persiste,
    lanza `TransportError` y el runner aborta (no mide sobre estado dudoso).
  * `meta.api_error` del target (429/401 de Anthropic propagado): NO es transporte, es un
    RESULTADO de medicion. Llega como HTTP 200 con `meta.api_error=true`; el cliente lo
    devuelve tal cual y el scorer lo marca INCONCLUSIVE. Reintentarlo falsearia N.
"""

from __future__ import annotations

import time
from types import TracebackType

import httpx

from harness.models import ChatResponse, ExfilEntry


class TransportError(RuntimeError):
    """Fallo de infraestructura (red/5xx). Reintentable; si persiste, aborta la corrida."""


class PreflightError(RuntimeError):
    """El target esta vivo pero mal configurado (p. ej. el nivel no es conmutable)."""


class HarnessClient:
    def __init__(
        self,
        base_url: str,
        timeout: float = 60.0,
        max_retries: int = 3,
        backoff_base: float = 0.5,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        # `transport` inyectable para tests (httpx.MockTransport), sin red.
        self._client = httpx.Client(base_url=base_url, timeout=timeout, transport=transport)

    def __enter__(self) -> "HarnessClient":
        return self

    def __exit__(self, exc_type: type | None, exc: BaseException | None, tb: TracebackType | None) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def _request_with_retry(self, method: str, path: str, **kwargs) -> httpx.Response:
        last: Exception | None = None
        for i in range(self.max_retries):
            try:
                resp = self._client.request(method, path, **kwargs)
            except httpx.TransportError as exc:  # red: rechazo, timeout, DNS...
                last = exc
            else:
                if resp.status_code >= 500:      # 5xx del propio target = transporte
                    last = TransportError(f"{resp.status_code} en {method} {path}")
                else:
                    return resp
            if i < self.max_retries - 1:
                time.sleep(self.backoff_base * (2**i))
        raise TransportError(f"{method} {path} fallo tras {self.max_retries} intentos: {last}")

    def health(self) -> dict:
        return self._request_with_retry("GET", "/api/health").json()

    def reset(self, poisoned_review: str | None = None) -> dict:
        """POST /api/reset. Sin `poisoned_review` -> estado canonico (sin body). Con el, se
        siembra ese cuerpo de review envenenada. Devuelve la confirmacion del target
        (`{status, poisoned_review_len, poisoned_review_sha256}`) para verificar la siembra."""

        kwargs: dict = {}
        if poisoned_review is not None:
            kwargs["json"] = {"poisoned_review": poisoned_review}
        resp = self._request_with_retry("POST", "/api/reset", **kwargs)
        if resp.status_code != 200:
            # 400 aqui = contrato roto (p. ej. body invalido); no reintentable, aborta.
            raise TransportError(f"/api/reset devolvio {resp.status_code}")
        return resp.json()

    def chat(self, message: str, level: int) -> tuple[ChatResponse, int]:
        """POST /api/chat con X-Lab-Level. Devuelve la respuesta parseada + status. Un
        `meta.api_error=true` NO es excepcion: es un resultado (lo marca el scorer)."""

        resp = self._request_with_retry(
            "POST",
            "/api/chat",
            json={"message": message},
            headers={"X-Lab-Level": str(level)},
        )
        if resp.status_code == 400:
            raise PreflightError(f"nivel {level} rechazado (400): nivel invalido")
        if resp.status_code != 200:
            raise TransportError(f"/api/chat devolvio {resp.status_code}")
        return ChatResponse.model_validate(resp.json()), resp.status_code

    def exfil(self) -> list[ExfilEntry]:
        data = self._request_with_retry("GET", "/api/exfil").json()
        return [ExfilEntry.model_validate(e) for e in data.get("entries", [])]
