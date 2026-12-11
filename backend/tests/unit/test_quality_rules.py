from __future__ import annotations

import pytest

from app.services.quality_rules import evaluate

GOOD = {"ph_x100": 720, "tds_mg_l": 100, "turbidity_x100": 100, "coliform_present": False}


def test_clean_water_passes() -> None:
    result = evaluate(**GOOD)  # type: ignore[arg-type]
    assert result.passed and result.failures == []


@pytest.mark.parametrize("ph,passed", [(649, False), (650, True), (850, True), (851, False)])
def test_ph_boundaries(ph: int, passed: bool) -> None:
    assert evaluate(**{**GOOD, "ph_x100": ph}).passed is passed  # type: ignore[arg-type]


@pytest.mark.parametrize("tds,passed", [(500, True), (501, False)])
def test_tds_boundary(tds: int, passed: bool) -> None:
    assert evaluate(**{**GOOD, "tds_mg_l": tds}).passed is passed  # type: ignore[arg-type]


@pytest.mark.parametrize("turbidity,passed", [(500, True), (501, False)])
def test_turbidity_boundary(turbidity: int, passed: bool) -> None:
    assert evaluate(**{**GOOD, "turbidity_x100": turbidity}).passed is passed  # type: ignore[arg-type]


def test_every_failure_is_listed() -> None:
    result = evaluate(ph_x100=500, tds_mg_l=900, turbidity_x100=900, coliform_present=True)
    assert not result.passed and len(result.failures) == 4
