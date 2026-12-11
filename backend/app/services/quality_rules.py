"""Drinking-water acceptance limits applied to every batch test.

Defaults: pH 6.5–8.5, total dissolved solids ≤ 500 mg/L, turbidity ≤ 5 NTU and no coliform bacteria,
the limits commonly applied under the Nigerian Standard for Drinking Water Quality (NIS 554:2015).
The quality officer must confirm them against the factory's NAFDAC certification before go-live.
Residual chlorine is recorded for the record only and does not decide pass or fail.
"""

from __future__ import annotations

from dataclasses import dataclass

PH_MIN_X100 = 650
PH_MAX_X100 = 850
TDS_MAX_MG_L = 500
TURBIDITY_MAX_X100 = 500


@dataclass(frozen=True)
class QualityResult:
    passed: bool
    failures: list[str]


def evaluate(*, ph_x100: int, tds_mg_l: int, turbidity_x100: int, coliform_present: bool) -> QualityResult:
    failures: list[str] = []
    if not PH_MIN_X100 <= ph_x100 <= PH_MAX_X100:
        failures.append(f"pH {ph_x100 / 100:.2f} is outside 6.50–8.50")
    if tds_mg_l > TDS_MAX_MG_L:
        failures.append(f"TDS {tds_mg_l} mg/L exceeds {TDS_MAX_MG_L} mg/L")
    if turbidity_x100 > TURBIDITY_MAX_X100:
        failures.append(f"Turbidity {turbidity_x100 / 100:.2f} NTU exceeds 5.00 NTU")
    if coliform_present:
        failures.append("Coliform bacteria detected")
    return QualityResult(passed=not failures, failures=failures)
