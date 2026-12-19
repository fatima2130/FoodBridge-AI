from app.models import Donation
from tests.conftest import future


def test_create_donation_sets_available_and_ignores_client_status(client, donation_payload):
    r = client.post("/donations", json=donation_payload(status="Accepted"))
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "Available"
    assert body["food_name"] == "Biryani"
    assert body["pickup_deadline"].endswith("Z")  # stored/returned in UTC


def test_missing_required_field_is_422_with_field_name(client, donation_payload):
    payload = donation_payload()
    del payload["location"]
    r = client.post("/donations", json=payload)
    assert r.status_code == 422
    assert "location" in r.text


def test_invalid_enum_and_quantity_are_422(client, donation_payload):
    assert client.post("/donations", json=donation_payload(food_category="pizza")).status_code == 422
    assert client.post("/donations", json=donation_payload(unit="tons")).status_code == 422
    assert client.post("/donations", json=donation_payload(quantity=0)).status_code == 422


def test_past_deadline_is_400(client, donation_payload):
    r = client.post("/donations", json=donation_payload(pickup_deadline=future(-1)))
    assert r.status_code == 400


def test_unknown_or_wrong_role_restaurant_is_404(client, make_user, donation_payload):
    assert client.post("/donations", json=donation_payload(restaurant_id=999)).status_code == 404
    buyer = make_user("buyer")
    assert client.post("/donations", json=donation_payload(restaurant_id=buyer["id"])).status_code == 404


def test_naive_datetime_is_treated_as_utc(client, donation_payload):
    r = client.post("/donations", json=donation_payload(pickup_deadline="2099-01-01T10:00:00"))
    assert r.status_code == 201
    assert r.json()["pickup_deadline"] == "2099-01-01T10:00:00Z"


def test_list_filters_and_detail(client, donation_payload, restaurant):
    d1 = client.post("/donations", json=donation_payload()).json()
    client.post("/donations", json=donation_payload(food_category="bakery", food_name="Bread"))
    client.patch(f"/donations/{d1['id']}/status", json={"status": "Cancelled", "actor_role": "restaurant"})

    assert len(client.get("/donations").json()) == 2
    assert len(client.get("/donations", params={"available_only": True}).json()) == 1
    assert len(client.get("/donations", params={"food_category": "bakery"}).json()) == 1
    assert len(client.get("/donations", params={"status": "Cancelled"}).json()) == 1
    assert len(client.get("/donations", params={"restaurant_id": restaurant["id"]}).json()) == 2

    detail = client.get(f"/donations/{d1['id']}")
    assert detail.status_code == 200
    assert detail.json()["requests_count"] == 0
    assert client.get("/donations/999").status_code == 404


def test_analyze_fallback_when_ai_missing(client):
    r = client.post("/donations/analyze", json={"text": "30 boxes of biryani"})
    assert r.status_code == 200
    body = r.json()
    assert body["ai_available"] is False
    assert body["message"] == "AI helper unavailable. Please fill the form manually."
    assert body["food_name"] is None
    assert "pickup_deadline" in body["missing_fields"]
    assert client.get("/donations").json() == []  # analyze never saves anything


def test_analyze_empty_text_is_422(client):
    assert client.post("/donations/analyze", json={"text": "   "}).status_code == 422


def test_matches_apply_hard_filters_and_give_reasons(client, make_ngo, donation):
    good = make_ngo(categories=["cooked_meal"], capacity=50)
    make_ngo(categories=["bakery"], capacity=50)  # wrong category
    make_ngo(categories=["cooked_meal"], capacity=10)  # over capacity
    unavailable = make_ngo(categories=["cooked_meal"], capacity=50)
    client.patch(f"/ngo-profiles/{unavailable['id']}", json={"is_available": False})
    second_good = make_ngo(categories=["cooked_meal"], capacity=50)

    r = client.get(f"/donations/{donation['id']}/matches")
    assert r.status_code == 200
    ids = [m["ngo_id"] for m in r.json()]
    assert good["id"] in ids
    assert unavailable["id"] not in ids
    assert len(ids) == 2  # only the two fully eligible NGOs
    first = r.json()[0]
    assert first["reasons"] and first["distance_is_demo"] is True
    assert 0 <= first["score"] <= 100
    assert second_good["id"] in ids


def test_matches_exclude_inactive_ngo(client, db_session, make_ngo, donation):
    from app.models import User

    ngo = make_ngo()
    db_session.get(User, ngo["id"]).is_active = False
    db_session.commit()
    assert client.get(f"/donations/{donation['id']}/matches").json() == []


def test_matches_400_when_donation_not_open(client, donation):
    client.patch(f"/donations/{donation['id']}/status", json={"status": "Cancelled", "actor_role": "restaurant"})
    assert client.get(f"/donations/{donation['id']}/matches").status_code == 400
    assert client.get("/donations/999/matches").status_code == 404


def test_lazy_expiry_on_get(client, db_session, donation):
    row = db_session.get(Donation, donation["id"])
    from datetime import datetime, timedelta, timezone

    row.pickup_deadline = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()
    r = client.get(f"/donations/{donation['id']}")
    assert r.json()["status"] == "Expired"
