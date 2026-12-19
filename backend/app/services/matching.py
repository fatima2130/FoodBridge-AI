"""PLACEHOLDER matching (Member 4's version can replace this file).

Contract:
    rank_ngos(donation: dict, ngos: list[dict]) -> list[dict]
Returns ONLY eligible NGOs, best first. Weights are demo defaults, not policy.
"""
import math
from datetime import datetime, timezone
from typing import Optional

# Ranking weights (demo defaults)
W_DISTANCE = 0.40
W_CAPACITY = 0.25
W_CATEGORY = 0.20
W_AVAILABILITY = 0.15


def _aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _distance(donation: dict, ngo: dict) -> tuple[float, bool]:
    """(distance_km, distance_is_demo)"""
    coords = [donation.get("latitude"), donation.get("longitude"), ngo.get("latitude"), ngo.get("longitude")]
    if all(c is not None for c in coords):
        return round(haversine_km(*coords), 1), False
    # Fictional demo value derived from the NGO id
    return round(2 + (ngo["ngo_id"] % 7) * 1.5, 1), True


def rank_ngos(donation: dict, ngos: list[dict]) -> list[dict]:
    now = datetime.now(timezone.utc)
    deadline = _aware(donation["pickup_deadline"])
    quantity = donation["quantity"]
    unit = donation.get("unit", "")
    results = []

    for ngo in ngos:
        # ---- hard filters (in the order of the spec)
        if not ngo.get("is_active"):
            continue
        if not ngo.get("is_available"):
            continue
        categories = ngo.get("accepted_categories") or []
        if donation["food_category"] not in categories:
            continue
        capacity = ngo.get("capacity") or 0
        if capacity < quantity:
            continue
        start = _aware(ngo.get("availability_start"))
        end = _aware(ngo.get("availability_end"))
        if start is not None and start >= deadline:
            continue
        if end is not None and end <= now:
            continue

        # ---- scores (each 0..1)
        distance_km, is_demo = _distance(donation, ngo)
        distance_score = max(0.0, 1 - distance_km / 25)
        capacity_score = min(1.0, quantity / capacity)
        category_score = 1 - categories.index(donation["food_category"]) / len(categories)
        slack_hours = (deadline - max(start or now, now)).total_seconds() / 3600
        availability_score = max(0.0, min(1.0, slack_hours / 6))

        score = 100 * (
            W_DISTANCE * distance_score
            + W_CAPACITY * capacity_score
            + W_CATEGORY * category_score
            + W_AVAILABILITY * availability_score
        )

        reasons = [
            f"Accepts {donation['food_category']}",
            f"Capacity {capacity:g} >= {quantity:g} {unit}".strip(),
            f"Distance {distance_km} km (demo value)" if is_demo else f"Distance {distance_km} km (straight line)",
            "Can collect before the deadline",
        ]
        results.append(
            {
                "ngo_id": ngo["ngo_id"],
                "organization_name": ngo["organization_name"],
                "score": round(score, 1),
                "distance_km": distance_km,
                "distance_is_demo": is_demo,
                "reasons": reasons,
            }
        )

    results.sort(key=lambda r: (-r["score"], r["distance_km"]))
    return results
