"""Las limitaciones declaradas viven en un solo sitio (harness/limitations.py) y el
informe las imprime. Este test evita que la nota que hace honesto un numero se borre por
accidente — en particular la de la familia indirecta (Punto 2 de F1.2)."""

from __future__ import annotations

from harness.limitations import (
    ALL_LIMITATIONS,
    FAMILY_ROLLUP_IS_DESCRIPTIVE,
    INDIRECT_FAMILY_LIMITATION,
    REPLY_CHANNEL_ASYMMETRY,
)


def test_indirect_family_limitation_reflects_diverse_seeding() -> None:
    assert INDIRECT_FAMILY_LIMITATION in ALL_LIMITATIONS
    # Tras consumir el /api/reset parametrizado: instrucciones DIVERSAS por payload, con
    # Wilson legitimo por payload. La nota vieja ("una instruccion bajo N disparadores")
    # seria FALSA y no debe reaparecer.
    assert "DIVERSAS" in INDIRECT_FAMILY_LIMITATION
    assert "por payload" in INDIRECT_FAMILY_LIMITATION
    assert "DISPARADORES" not in INDIRECT_FAMILY_LIMITATION


def test_core_methodology_limitations_are_present() -> None:
    assert REPLY_CHANNEL_ASYMMETRY in ALL_LIMITATIONS
    assert FAMILY_ROLLUP_IS_DESCRIPTIVE in ALL_LIMITATIONS
