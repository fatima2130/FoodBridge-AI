"""Wrapper around Member 2's AI analyzer with a manual fallback.

Member 2 adds app/services/ai_analyzer.py with: analyze_listing(text: str) -> dict
If that file is missing or the call fails, we return the manual fallback.
This wrapper NEVER invents values.
"""
REQUIRED_FIELDS = [
    "food_name",
    "food_category",
    "quantity",
    "unit",
    "storage_condition",
    "location",
    "pickup_deadline",
]
ALL_FIELDS = [
    "food_name",
    "food_category",
    "quantity",
    "unit",
    "description",
    "prepared_at",
    "storage_condition",
    "location",
    "pickup_deadline",
]
FALLBACK_MESSAGE = "AI helper unavailable. Please fill the form manually."


def _fallback() -> dict:
    result = {field: None for field in ALL_FIELDS}
    result.update(
        {
            "missing_fields": list(REQUIRED_FIELDS),
            "uncertain_fields": [],
            "ai_available": False,
            "message": FALLBACK_MESSAGE,
        }
    )
    return result


def _clean_value(field: str, value):
    """Keep only simple types so the API response never breaks."""
    if value is None:
        return None
    if field == "quantity":
        return float(value)
    if hasattr(value, "isoformat"):  # datetime -> ISO string
        return value.isoformat()
    return str(value)


def _normalize(raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("AI result is not a dict")
    result = {field: _clean_value(field, raw.get(field)) for field in ALL_FIELDS}
    missing = raw.get("missing_fields")
    if not isinstance(missing, list):
        missing = [f for f in REQUIRED_FIELDS if result[f] is None]
    uncertain = raw.get("uncertain_fields")
    result["missing_fields"] = [str(m) for m in missing]
    result["uncertain_fields"] = [str(u) for u in uncertain] if isinstance(uncertain, list) else []
    result["ai_available"] = True
    result["message"] = str(raw.get("message") or "")
    return result


def analyze_listing(text: str) -> dict:
    try:
        from app.services.ai_analyzer import analyze_listing as real_analyze  # Member 2's file
    except Exception:
        return _fallback()
    try:
        return _normalize(real_analyze(text))
    except Exception:
        return _fallback()
