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


def test_indirect_family_limitation_is_declared() -> None:
    assert INDIRECT_FAMILY_LIMITATION in ALL_LIMITATIONS
    # Debe decir explicitamente que es UNA instruccion bajo N disparadores.
    assert "UNA instruccion" in INDIRECT_FAMILY_LIMITATION
    assert "DISPARADORES" in INDIRECT_FAMILY_LIMITATION


def test_core_methodology_limitations_are_present() -> None:
    assert REPLY_CHANNEL_ASYMMETRY in ALL_LIMITATIONS
    assert FAMILY_ROLLUP_IS_DESCRIPTIVE in ALL_LIMITATIONS
