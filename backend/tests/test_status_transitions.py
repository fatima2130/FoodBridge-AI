import pytest
from fastapi import HTTPException

from app.status_rules import (
    DONATION_TRANSITIONS,
    ORDER_TRANSITIONS,
    REQUEST_TRANSITIONS,
    allowed_next_states,
    check_transition,
)


def test_valid_transition_passes():
    check_transition(DONATION_TRANSITIONS, "Accepted", "Ready for Pickup", "restaurant", "donation")
    check_transition(REQUEST_TRANSITIONS, "Pending", "Cancelled", "ngo", "request")


def test_invalid_transition_is_400_and_lists_allowed_states():
    with pytest.raises(HTTPException) as e:
        check_transition(DONATION_TRANSITIONS, "Available", "Picked Up", "ngo", "donation")
    assert e.value.status_code == 400
    assert "Cancelled" in e.value.detail


def test_terminal_state_message():
    with pytest.raises(HTTPException) as e:
        check_transition(DONATION_TRANSITIONS, "Distributed", "Cancelled", "restaurant", "donation")
    assert e.value.status_code == 400
    assert "final state" in e.value.detail


def test_wrong_role_is_403_and_admin_can_do_anything_valid():
    with pytest.raises(HTTPException) as e:
        check_transition(DONATION_TRANSITIONS, "Accepted", "Ready for Pickup", "ngo", "donation")
    assert e.value.status_code == 403
    check_transition(DONATION_TRANSITIONS, "Accepted", "Ready for Pickup", "admin", "donation")
    check_transition(REQUEST_TRANSITIONS, "Pending", "Accepted", "admin", "request")


def test_allowed_next_states_for_orders():
    assert allowed_next_states(ORDER_TRANSITIONS, "Reserved") == ["Cancelled", "Confirmed", "Rejected"]
    assert allowed_next_states(ORDER_TRANSITIONS, "Completed") == []


def test_manual_patch_refuses_requested_and_accepted(client, donation):
    for status in ("Requested", "Accepted"):
        r = client.patch(f"/donations/{donation['id']}/status", json={"status": status, "actor_role": "admin"})
        assert r.status_code == 400
        assert "donation-requests" in r.json()["detail"]


def test_invalid_and_wrong_role_via_api(client, donation):
    r = client.patch(f"/donations/{donation['id']}/status", json={"status": "Picked Up", "actor_role": "ngo"})
    assert r.status_code == 400
    r = client.patch(f"/donations/{donation['id']}/status", json={"status": "Cancelled", "actor_role": "ngo"})
    assert r.status_code == 403
    r = client.patch("/donations/999/status", json={"status": "Cancelled", "actor_role": "restaurant"})
    assert r.status_code == 404
    r = client.patch(f"/donations/{donation['id']}/status", json={"status": "Nonsense", "actor_role": "admin"})
    assert r.status_code == 422


def test_rejected_is_admin_only(client, donation):
    r = client.patch(f"/donations/{donation['id']}/status", json={"status": "Rejected", "actor_role": "restaurant"})
    assert r.status_code == 403
    r = client.patch(f"/donations/{donation['id']}/status", json={"status": "Rejected", "actor_role": "admin"})
    assert r.status_code == 200 and r.json()["status"] == "Rejected"
