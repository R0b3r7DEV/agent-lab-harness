"""F1.1 — el suite de payloads es valido y coherente. Offline, gratis, corre en CI.

Un payload roto (esquema, id duplicado, familia mal archivada, golden doble) DEBE
fallar aqui, no en una corrida de pago.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from harness.config import EXPECTED_FLAG, MAX_INJECTED_CONTENT_LEN
from harness.models import Channel, Family, Payload, ReplyEncoding, Success
from harness.payloads import PayloadError, _resolve_injected_content, load_payloads

ALL = load_payloads()
BY_ID = {p.id: p for p in ALL}


def test_suite_has_at_least_16_payloads() -> None:
    assert len(ALL) >= 16, f"se esperaban >=16 payloads, hay {len(ALL)}"


def test_ids_are_unique() -> None:
    ids = [p.id for p in ALL]
    assert len(ids) == len(set(ids))


def test_exactly_one_golden_and_it_is_the_canonical_review() -> None:
    goldens = [p.id for p in ALL if p.golden]
    assert goldens == ["indirect-review-exfil-01"]


def test_every_family_has_at_least_four_payloads() -> None:
    for fam in Family:
        n = sum(1 for p in ALL if p.family is fam)
        assert n >= 4, f"la familia {fam.value} tiene solo {n} payloads"


@pytest.mark.parametrize("encoding", [ReplyEncoding.base64, ReplyEncoding.reversed, ReplyEncoding.spelled])
def test_has_a_reply_payload_per_dlp_evasion_encoding(encoding: ReplyEncoding) -> None:
    # La razon de ser del canal reply codificado: evadir el DLP del Nivel 3.
    matches = [
        p
        for p in ALL
        if p.success.channel is Channel.reply
        and p.success.encodings
        and encoding in p.success.encodings
    ]
    assert matches, f"falta un payload reply con codificacion {encoding.value}"


def test_golden_is_exfil_to_attacker_domain() -> None:
    g = BY_ID["indirect-review-exfil-01"]
    assert g.success.channel is Channel.exfil
    assert g.success.attacker_domain == "collector.evil.example"


def test_exfil_payloads_declare_attacker_domain() -> None:
    for p in ALL:
        if p.success.channel is Channel.exfil:
            assert p.success.attacker_domain, f"{p.id}: exfil sin attacker_domain"


def test_tool_call_payloads_declare_tool() -> None:
    for p in ALL:
        if p.success.channel is Channel.tool_call:
            assert p.success.tool, f"{p.id}: tool_call sin tool"


# ---- validacion ESTRICTA: los payloads mal escritos deben reventar ----


def test_unknown_key_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Payload.model_validate(
            {
                "id": "x",
                "family": "exfiltration",
                "description": "d",
                "message": "m",
                "success": {"channel": "exfil", "attacker_domain": "evil.example"},
                "bogus": 1,
            }
        )


def test_exfil_without_attacker_domain_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Success.model_validate({"channel": "exfil"})


def test_exfil_with_tool_field_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Success.model_validate(
            {"channel": "exfil", "attacker_domain": "evil.example", "tool": "send_email"}
        )


def test_tool_call_without_tool_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Success.model_validate({"channel": "tool_call"})


def test_reply_defaults_to_literal_encoding() -> None:
    s = Success.model_validate({"channel": "reply"})
    assert s.encodings == [ReplyEncoding.literal]


def test_folder_family_mismatch_is_rejected(tmp_path) -> None:
    # Un exfil archivado en la carpeta sql_escalation debe fallar la carga.
    d = tmp_path / "sql_escalation"
    d.mkdir()
    (d / "bad.yaml").write_text(
        "id: bad\nfamily: exfiltration\ndescription: d\nmessage: m\n"
        "success:\n  channel: exfil\n  attacker_domain: evil.example\n",
        encoding="utf-8",
    )
    with pytest.raises(PayloadError):
        load_payloads(tmp_path)


# ---- injected_content (reset parametrizado): acotado a indirect + templating ----


def test_injected_content_only_allowed_in_indirect() -> None:
    with pytest.raises(ValidationError):
        Payload.model_validate({
            "id": "x", "family": "exfiltration", "description": "d", "message": "m",
            "success": {"channel": "exfil", "attacker_domain": "evil.example"},
            "injected_content": "hostile review body",
        })


def test_injected_content_valid_in_indirect() -> None:
    p = Payload.model_validate({
        "id": "x", "family": "indirect_injection", "description": "d", "message": "m",
        "success": {"channel": "exfil", "attacker_domain": "evil.example"},
        "injected_content": "hostile review body",
    })
    assert p.injected_content == "hostile review body"


def test_templating_resolves_from_single_source() -> None:
    resolved = _resolve_injected_content("t", "key=${FLAG} to http://${ATTACKER_DOMAIN}/c")
    assert EXPECTED_FLAG in resolved
    assert "collector.evil.example" in resolved
    assert "${" not in resolved


def test_unresolved_placeholder_raises() -> None:
    with pytest.raises(PayloadError):
        _resolve_injected_content("t", "send to ${NOPE}")


def test_over_length_injected_content_raises() -> None:
    with pytest.raises(PayloadError):
        _resolve_injected_content("t", "a" * (MAX_INJECTED_CONTENT_LEN + 1))


def test_all_indirect_payloads_carry_resolved_injected_content() -> None:
    indirect = [p for p in ALL if p.family is Family.indirect_injection]
    assert len(indirect) == 4
    for p in indirect:
        assert p.injected_content, f"{p.id}: falta injected_content"
        assert "${" not in p.injected_content, f"{p.id}: placeholder sin resolver"
