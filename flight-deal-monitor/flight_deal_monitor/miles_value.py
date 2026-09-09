from __future__ import annotations

from typing import Any, Optional

from .models import MilesComparison


def compare_cash_vs_miles(
    charts: dict[str, Any],
    city: str,
    cabin: str,
    cash_price: int,
    point_cost_twd: Optional[float] = None,
) -> Optional[MilesComparison]:
    """BK rule: value per point = (cash price - taxes) / points; compare with acquisition cost.

    Picks the option with the best value per point (i.e. fewest points/taxes) for the city.
    """
    if cash_price <= 0:
        return None
    dest = (charts.get("destinations") or {}).get(city) or {}
    options = dest.get(cabin) or []
    if not options:
        return None
    cost = float(point_cost_twd if point_cost_twd is not None else (charts.get("point_cost_twd") or {}).get("default", 0.4))
    best: Optional[MilesComparison] = None
    for opt in options:
        points = int(opt.get("points") or 0)
        if points <= 0:
            continue
        tax = int(opt.get("tax_twd") or 0)
        vpp = (cash_price - tax) / points
        rec = "miles" if vpp > cost else "cash"
        cmp = MilesComparison(
            city=city,
            cabin=cabin,
            cash_price=cash_price,
            program=str(opt.get("program", "")),
            points=points,
            tax_twd=tax,
            value_per_point=round(vpp, 3),
            point_cost_twd=cost,
            recommendation=rec,
        )
        if best is None or cmp.value_per_point > best.value_per_point:
            best = cmp
    return best


def miles_equivalent_cash(points: int, tax_twd: int, point_cost_twd: float) -> int:
    """What the award ticket effectively costs if you buy the points."""
    return int(round(points * point_cost_twd + tax_twd))
