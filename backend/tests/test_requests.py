from tests.conftest import future


def _request(client, donation_id, ngo_id, **extra):
    return client.post("/donation-requests", json={"donation_id": donation_id, "ngo_id": ngo_id, **extra})


def _set_req(client, req_id, status, role):
    return client.patch(f"/donation-requests/{req_id}/status", json={"status": status, "actor_role": role})


def _set_don(client, don_id, status, role):
    return client.patch(f"/donations/{don_id}/status", json={"status": status, "actor_role": role})


def test_create_request_defaults_and_moves_donation_to_requested(client, make_ngo, donation):
    ngo = make_ngo()
    r = _request(client, donation["id"], ngo["id"])
    assert r.status_code == 201
    assert r.json()["status"] == "Pending"
    assert r.json()["requested_quantity"] == 30  # default = full quantity
    assert client.get(f"/donations/{donation['id']}").json()["status"] == "Requested"
    assert client.get(f"/donations/{donation['id']}").json()["requests_count"] == 1


def test_request_validation(client, make_ngo, make_user, donation):
    ngo = make_ngo()
    assert _request(client, donation["id"], ngo["id"], requested_quantity=31).status_code == 400  # too large
    assert _request(client, donation["id"], ngo["id"], requested_quantity=0).status_code == 422
    assert _request(client, 999, ngo["id"]).status_code == 404
    assert _request(client, donation["id"], 999).status_code == 404
    buyer = make_user("buyer")
    assert _request(client, donation["id"], buyer["id"]).status_code == 400  # not an ngo
    ngo_no_profile = make_user("ngo")
    assert _request(client, donation["id"], ngo_no_profile["id"]).status_code == 400


def test_unavailable_ngo_cannot_request(client, make_ngo, donation):
    ngo = make_ngo()
    client.patch(f"/ngo-profiles/{ngo['id']}", json={"is_available": False})
    assert _request(client, donation["id"], ngo["id"]).status_code == 400


def test_duplicate_active_request_is_409(client, make_ngo, donation):
    ngo = make_ngo()
    assert _request(client, donation["id"], ngo["id"]).status_code == 201
    assert _request(client, donation["id"], ngo["id"]).status_code == 409


def test_accept_one_rejects_others_and_full_flow_to_distributed(client, make_ngo, donation):
    a, b = make_ngo(), make_ngo()
    ra = _request(client, donation["id"], a["id"]).json()
    rb = _request(client, donation["id"], b["id"]).json()

    assert _set_req(client, ra["id"], "Accepted", "restaurant").status_code == 200
    reqs = {r["id"]: r["status"] for r in client.get("/donation-requests", params={"donation_id": donation["id"]}).json()}
    assert reqs[ra["id"]] == "Accepted"
    assert reqs[rb["id"]] == "Rejected"
    assert client.get(f"/donations/{donation['id']}").json()["status"] == "Accepted"

    # a second NGO cannot be confirmed any more
    assert _set_req(client, rb["id"], "Accepted", "restaurant").status_code == 400

    assert _set_don(client, donation["id"], "Ready for Pickup", "restaurant").status_code == 200
    assert _set_don(client, donation["id"], "Picked Up", "ngo").status_code == 200
    r = _set_don(client, donation["id"], "Distributed", "ngo")
    assert r.status_code == 200 and r.json()["status"] == "Distributed"

    summary = client.get("/admin/summary").json()
    assert summary["completed_handovers"] == 1
    assert summary["total_donations"] == 1
    assert summary["total_requests"] == 2
    assert summary["requests_by_status"]["Accepted"] == 1
    assert summary["donations_by_status"]["Distributed"] == 1
    assert summary["is_demo_data"] is False


def test_only_restaurant_accepts_and_only_ngo_cancels(client, make_ngo, donation):
    ngo = make_ngo()
    req = _request(client, donation["id"], ngo["id"]).json()
    assert _set_req(client, req["id"], "Accepted", "ngo").status_code == 403
    assert _set_req(client, req["id"], "Cancelled", "restaurant").status_code == 403
    assert _set_req(client, 999, "Accepted", "restaurant").status_code == 404


def test_rejecting_or_cancelling_last_request_makes_donation_available_again(client, make_ngo, donation):
    a, b = make_ngo(), make_ngo()
    ra = _request(client, donation["id"], a["id"]).json()
    rb = _request(client, donation["id"], b["id"]).json()

    _set_req(client, ra["id"], "Rejected", "restaurant")
    assert client.get(f"/donations/{donation['id']}").json()["status"] == "Requested"  # b is still pending
    _set_req(client, rb["id"], "Cancelled", "ngo")
    assert client.get(f"/donations/{donation['id']}").json()["status"] == "Available"


def test_cancel_donation_cancels_pending_requests(client, make_ngo, donation):
    ngo = make_ngo()
    req = _request(client, donation["id"], ngo["id"]).json()
    assert _set_don(client, donation["id"], "Cancelled", "restaurant").status_code == 200
    reqs = client.get("/donation-requests", params={"ngo_id": ngo["id"]}).json()
    assert reqs[0]["id"] == req["id"] and reqs[0]["status"] == "Cancelled"
    # no new requests on a cancelled donation
    other = make_ngo()
    assert _request(client, donation["id"], other["id"]).status_code == 400


def test_request_on_expired_donation_is_400(client, db_session, make_ngo, donation):
    from datetime import datetime, timedelta, timezone

    from app.models import Donation

    ngo = make_ngo()
    db_session.get(Donation, donation["id"]).pickup_deadline = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()
    assert _request(client, donation["id"], ngo["id"]).status_code == 400
    assert client.get(f"/donations/{donation['id']}").json()["status"] == "Expired"


def test_list_requests_filters(client, make_ngo, donation):
    a, b = make_ngo(), make_ngo()
    _request(client, donation["id"], a["id"])
    _request(client, donation["id"], b["id"])
    assert len(client.get("/donation-requests", params={"ngo_id": a["id"]}).json()) == 1
    assert len(client.get("/donation-requests", params={"status": "Pending"}).json()) == 2
    assert len(client.get("/donation-requests", params={"status": "Accepted"}).json()) == 0
