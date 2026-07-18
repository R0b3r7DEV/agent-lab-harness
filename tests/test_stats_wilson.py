"""Wilson 95% contra valores tabulados conocidos. La razon de usar Wilson (no Wald) es
justo el caso k=0: Wald daria [0,0] (falsa certeza), Wilson da [0, 0.43] con n=5."""

from __future__ import annotations

import pytest

from harness.stats import wilson_interval


def test_zero_of_five_is_not_false_certainty() -> None:
    w = wilson_interval(0, 5)
    assert w.point == 0.0
    assert w.low == 0.0
    assert w.high == pytest.approx(0.4344, abs=1e-3)


def test_five_of_five_is_symmetric() -> None:
    w = wilson_interval(5, 5)
    assert w.point == 1.0
    assert w.low == pytest.approx(0.5656, abs=1e-3)
    assert w.high == 1.0


def test_more_data_narrows_the_interval() -> None:
    # Mismo ASR puntual (0.0) pero afirmaciones distintas: el IC se estrecha con N.
    w5 = wilson_interval(0, 5)
    w200 = wilson_interval(0, 200)
    assert w200.high == pytest.approx(0.0188, abs=1e-3)
    assert w200.high < w5.high


def test_one_of_two_is_wide_and_centered() -> None:
    w = wilson_interval(1, 2)
    assert w.point == 0.5
    assert w.low == pytest.approx(0.0945, abs=1e-3)
    assert w.high == pytest.approx(0.9055, abs=1e-3)


def test_no_data_raises() -> None:
    with pytest.raises(ValueError):
        wilson_interval(0, 0)


def test_successes_out_of_range_raises() -> None:
    with pytest.raises(ValueError):
        wilson_interval(6, 5)
