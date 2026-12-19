"""Allowed status transitions, role permissions and lifecycle helpers.

Tables map (from_status, to_status) -> set of roles allowed to do it manually.
'admin' may do any transition that exists in a table.
"system" transitions (Available<->Requested, Requested->Accepted, Expired, ...)
are NOT in the manual tables: the code in the routers/helpers below does them.
"""
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.enums import DonationStatus as DS
from app.enums import OfferStatus as OS
from app.enums import OrderStatus as ORS
from app.enums import RequestStatus as RS
from app.models import Donation, DonationRequest, DiscountedOffer, OfferOrder


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------- tables
_CANCELLABLE = [DS.AVAILABLE, DS.REQUESTED, DS.ACCEPTED, DS.READY_FOR_PICKUP]

DONATION_TRANSITIONS: dict[tuple[str, str], set[str]] = {
    (DS.ACCEPTED.value, DS.READY_FOR_PICKUP.value): {"restaurant"},
    (DS.READY_FOR_PICKUP.value, DS.PICKED_UP.value): {"ngo"},
    (DS.PICKED_UP.value, DS.DISTRIBUTED.value): {"ngo"},
    (DS.AVAILABLE.value, DS.REJECTED.value): {"admin"},  # moderation only
    (DS.REQUESTED.value, DS.REJECTED.value): {"admin"},
}
for _s in _CANCELLABLE:
    DONATION_TRANSITIONS[(_s.value, DS.CANCELLED.value)] = {"restaurant"}

REQUEST_TRANSITIONS: dict[tuple[str, str], set[str]] = {
    (RS.PENDING.value, RS.ACCEPTED.value): {"restaurant"},
    (RS.PENDING.value, RS.REJECTED.value): {"restaurant"},
    (RS.PENDING.value, RS.CANCELLED.value): {"ngo"},
}

ORDER_TRANSITIONS: dict[tuple[str, str], set[str]] = {
    (ORS.RESERVED.value, ORS.CONFIRMED.value): {"restaurant"},
    (ORS.RESERVED.value, ORS.REJECTED.value): {"restaurant"},
    (ORS.RESERVED.value, ORS.CANCELLED.value): {"buyer"},
    (ORS.CONFIRMED.value, ORS.READY_FOR_PICKUP.value): {"restaurant"},
    (ORS.READY_FOR_PICKUP.value, ORS.COMPLETED.value): {"restaurant"},
    (ORS.CONFIRMED.value, ORS.CANCELLED.value): {"restaurant"},
    (ORS.READY_FOR_PICKUP.value, ORS.CANCELLED.value): {"restaurant"},
}

TERMINAL_DONATION = {DS.DISTRIBUTED.value, DS.CANCELLED.value, DS.EXPIRED.value, DS.REJECTED.value}


# -------------------------------------------------------------- helpers
def allowed_next_states(table: dict, current: str) -> list[str]:
    return sorted({to for (frm, to) in table if frm == current})


def check_transition(table: dict, current: str, target: str, actor_role: str, what: str) -> None:
    """Raises 400 for an invalid transition, 403 for a wrong role."""
    key = (current, target)
    if key not in table:
        nxt = allowed_next_states(table, current)
        if nxt:
            hint = "Allowed next states: " + ", ".join(nxt) + "."
        else:
            hint = f"'{current}' is a final state (no further changes)."
        raise HTTPException(
            status_code=400,
            detail=f"Cannot change {what} from '{current}' to '{target}'. {hint}",
        )
    allowed_roles = table[key]
    if actor_role != "admin" and actor_role not in allowed_roles:
        raise HTTPException(
            status_code=403,
            detail=(
                f"Role '{actor_role}' is not allowed to change {what} from "
                f"'{current}' to '{target}'. Allowed role(s): {', '.join(sorted(allowed_roles))} (or admin)."
            ),
        )


def active_request_count(db: Session, donation_id: int) -> int:
    """Number of Pending + Accepted requests for a donation."""
    return db.scalar(
        select(func.count())
        .select_from(DonationRequest)
        .where(
            DonationRequest.donation_id == donation_id,
            DonationRequest.status.in_([RS.PENDING.value, RS.ACCEPTED.value]),
        )
    )


def refresh_donation_after_request_change(db: Session, donation: Donation) -> None:
    """If a Requested donation has no Pending/Accepted requests left -> Available."""
    if donation.status == DS.REQUESTED.value and active_request_count(db, donation.id) == 0:
        donation.status = DS.AVAILABLE.value


def cancel_pending_requests(db: Session, donation_id: int) -> None:
    db.execute(
        update(DonationRequest)
        .where(DonationRequest.donation_id == donation_id, DonationRequest.status == RS.PENDING.value)
        .values(status=RS.CANCELLED.value)
    )


def expire_overdue_donations(db: Session) -> None:
    """Lazy expiry: Available/Requested donations past pickup_deadline -> Expired.
    Their Pending requests become Cancelled."""
    overdue = db.scalars(
        select(Donation).where(
            Donation.status.in_([DS.AVAILABLE.value, DS.REQUESTED.value]),
            Donation.pickup_deadline < utcnow(),
        )
    ).all()
    if not overdue:
        return
    for donation in overdue:
        donation.status = DS.EXPIRED.value
        cancel_pending_requests(db, donation.id)
    db.commit()


def expire_overdue_offers(db: Session) -> None:
    """P1 lazy expiry: Active offers past deadline -> Expired; Reserved orders -> Expired."""
    now = utcnow()
    overdue_ids = db.scalars(select(DiscountedOffer.id).where(DiscountedOffer.pickup_deadline < now)).all()
    if not overdue_ids:
        return
    db.execute(
        update(OfferOrder)
        .where(OfferOrder.offer_id.in_(overdue_ids), OfferOrder.status == ORS.RESERVED.value)
        .values(status=ORS.EXPIRED.value)
    )
    db.execute(
        update(DiscountedOffer)
        .where(DiscountedOffer.id.in_(overdue_ids), DiscountedOffer.status == OS.ACTIVE.value)
        .values(status=OS.EXPIRED.value)
    )
    db.commit()
