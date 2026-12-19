"""P1: offers and orders (separate from donations)."""
from tests.conftest import future


def _offer_payload(restaurant_id, **over):
    data = {
        "restaurant_id": restaurant_id,
        "food_name": "Bakery box",
        "quantity": 10,
        "unit": "boxes",
        "original_price": 1000,
        "offer_price": 500,
        "currency": "PKR",
        "available_from": future(0),
        "pickup_deadline": future(5),
    }
    data.update(over)
    return data


def test_create_and_list_offer(client, restaurant):
    r = client.post("/offers", json=_offer_payload(restaurant["id"]))
    assert r.status_code == 201
    assert r.json()["status"] == "Active"
    assert len(client.get("/offers").json()) == 1
    assert client.get("/offers", params={"status": "Cancelled"}).json() == []
    assert len(client.get("/offers", params={"restaurant_id": restaurant["id"]}).json()) == 1


def test_offer_validation(client, restaurant):
    assert client.post("/offers", json=_offer_payload(restaurant["id"], offer_price=1000)).status_code == 400
    assert client.post("/offers", json=_offer_payload(restaurant["id"], offer_price=1500)).status_code == 400
    assert client.post("/offers", json=_offer_payload(999)).status_code == 404
    assert client.post("/offers", json=_offer_payload(restaurant["id"], quantity=0)).status_code == 422
    assert client.post("/offers", json=_offer_payload(restaurant["id"], pickup_deadline=future(-1))).status_code == 400


def test_order_flow_and_remaining_quantity(client, restaurant, make_user):
    buyer = make_user("buyer")
    offer = client.post("/offers", json=_offer_payload(restaurant["id"])).json()

    r = client.post("/offer-orders", json={"offer_id": offer["id"], "buyer_id": buyer["id"], "quantity": 8})
    assert r.status_code == 201 and r.json()["status"] == "Reserved"
    order_id = r.json()["id"]

    # only 2 left
    r = client.post("/offer-orders", json={"offer_id": offer["id"], "buyer_id": buyer["id"], "quantity": 3})
    assert r.status_code == 400

    def patch(status, role):
        return client.patch(f"/offer-orders/{order_id}/status", json={"status": status, "actor_role": role})

    assert patch("Confirmed", "buyer").status_code == 403
    assert patch("Confirmed", "restaurant").status_code == 200
    assert patch("Completed", "restaurant").status_code == 400  # must be Ready for Pickup first
    assert patch("Ready for Pickup", "restaurant").status_code == 200
    assert patch("Completed", "restaurant").json()["status"] == "Completed"
    assert patch("Cancelled", "restaurant").status_code == 400  # Completed is final


def test_cancelled_order_frees_quantity(client, restaurant, make_user):
    buyer = make_user("buyer")
    offer = client.post("/offers", json=_offer_payload(restaurant["id"], quantity=5)).json()
    order = client.post("/offer-orders", json={"offer_id": offer["id"], "buyer_id": buyer["id"], "quantity": 5}).json()
    client.patch(f"/offer-orders/{order['id']}/status", json={"status": "Cancelled", "actor_role": "buyer"})
    r = client.post("/offer-orders", json={"offer_id": offer["id"], "buyer_id": buyer["id"], "quantity": 5})
    assert r.status_code == 201


def test_order_validation(client, restaurant, make_user):
    buyer = make_user("buyer")
    offer = client.post("/offers", json=_offer_payload(restaurant["id"])).json()
    assert client.post("/offer-orders", json={"offer_id": 999, "buyer_id": buyer["id"], "quantity": 1}).status_code == 404
    assert client.post("/offer-orders", json={"offer_id": offer["id"], "buyer_id": 999, "quantity": 1}).status_code == 404
    assert client.post("/offer-orders", json={"offer_id": offer["id"], "buyer_id": restaurant["id"], "quantity": 1}).status_code == 400
    assert client.get("/offer-orders", params={"buyer_id": buyer["id"]}).json() == []
    assert client.patch("/offer-orders/999/status", json={"status": "Confirmed", "actor_role": "restaurant"}).status_code == 404


def test_expired_offer_blocks_orders_and_expires_reserved(client, db_session, restaurant, make_user):
    from datetime import datetime, timedelta, timezone

    from app.models import DiscountedOffer

    buyer = make_user("buyer")
    offer = client.post("/offers", json=_offer_payload(restaurant["id"])).json()
    order = client.post("/offer-orders", json={"offer_id": offer["id"], "buyer_id": buyer["id"], "quantity": 1}).json()

    db_session.get(DiscountedOffer, offer["id"]).pickup_deadline = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()

    orders = client.get("/offer-orders").json()
    assert orders[0]["id"] == order["id"] and orders[0]["status"] == "Expired"
    assert client.get("/offers").json() == []  # no longer Active
    r = client.post("/offer-orders", json={"offer_id": offer["id"], "buyer_id": buyer["id"], "quantity": 1})
    assert r.status_code == 400


def test_offers_are_separate_from_donations(client, restaurant):
    client.post("/offers", json=_offer_payload(restaurant["id"]))
    assert client.get("/donations").json() == []
    summary = client.get("/admin/summary").json()
    assert summary["total_offers"] == 1 and summary["total_donations"] == 0
