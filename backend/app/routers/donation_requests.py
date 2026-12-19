"""NGO requests for donations + restaurant review (accept / reject) + NGO cancel."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.enums import DonationStatus, RequestStatus, UserRole
from app.models import Donation, DonationRequest, NGOProfile, User
from app.schemas import DonationRequestCreate, DonationRequestOut, RequestStatusUpdate
from app.status_rules import (
    REQUEST_TRANSITIONS,
    check_transition,
    expire_overdue_donations,
    refresh_donation_after_request_change,
)

router = APIRouter(prefix="/donation-requests", tags=["Donation requests"])


@router.post(
    "",
    response_model=DonationRequestOut,
    status_code=201,
    responses={
        404: {"description": "Donation or NGO not found"},
        400: {"description": "Not requestable / too large / expired / NGO not eligible"},
        409: {"description": "This NGO already has an active request for this donation"},
    },
)
def create_request(body: DonationRequestCreate, db: Session = Depends(get_db)):
    expire_overdue_donations(db)  # a late donation becomes Expired here

    donation = db.get(Donation, body.donation_id)
    if donation is None:
        raise HTTPException(status_code=404, detail="Donation not found")
    if donation.status not in (DonationStatus.AVAILABLE.value, DonationStatus.REQUESTED.value):
        raise HTTPException(
            status_code=400,
            detail=f"Donation cannot be requested (status is '{donation.status}')",
        )

    ngo = db.get(User, body.ngo_id)
    if ngo is None:
        raise HTTPException(status_code=404, detail="NGO not found")
    if ngo.role != UserRole.NGO.value or not ngo.is_active:
        raise HTTPException(status_code=400, detail="ngo_id must be an active user with role 'ngo'")
    profile = db.scalar(select(NGOProfile).where(NGOProfile.user_id == ngo.id))
    if profile is None:
        raise HTTPException(status_code=400, detail="This NGO has no NGO profile yet")
    if not profile.is_available:
        raise HTTPException(status_code=400, detail="This NGO is currently not available")

    quantity = body.requested_quantity if body.requested_quantity is not None else donation.quantity
    if quantity > donation.quantity:
        raise HTTPException(
            status_code=400,
            detail=f"requested_quantity ({quantity:g}) is larger than the donation quantity ({donation.quantity:g})",
        )

    duplicate = db.scalar(
        select(DonationRequest).where(
            DonationRequest.donation_id == donation.id,
            DonationRequest.ngo_id == ngo.id,
            DonationRequest.status.in_([RequestStatus.PENDING.value, RequestStatus.ACCEPTED.value]),
        )
    )
    if duplicate:
        raise HTTPException(status_code=409, detail="This NGO already has an active request for this donation")

    request = DonationRequest(
        donation_id=donation.id,
        ngo_id=ngo.id,
        requested_quantity=quantity,
        status=RequestStatus.PENDING.value,
    )
    db.add(request)
    if donation.status == DonationStatus.AVAILABLE.value:
        donation.status = DonationStatus.REQUESTED.value
    db.commit()  # one commit = atomic
    db.refresh(request)
    return request


@router.get("", response_model=list[DonationRequestOut])
def list_requests(
    donation_id: Optional[int] = None,
    ngo_id: Optional[int] = None,
    status: Optional[RequestStatus] = None,
    db: Session = Depends(get_db),
):
    expire_overdue_donations(db)
    stmt = select(DonationRequest).order_by(DonationRequest.id)
    if donation_id is not None:
        stmt = stmt.where(DonationRequest.donation_id == donation_id)
    if ngo_id is not None:
        stmt = stmt.where(DonationRequest.ngo_id == ngo_id)
    if status is not None:
        stmt = stmt.where(DonationRequest.status == status.value)
    return db.scalars(stmt).all()


@router.patch(
    "/{request_id}/status",
    response_model=DonationRequestOut,
    responses={
        400: {"description": "Invalid transition"},
        403: {"description": "Wrong role"},
        404: {"description": "Request not found"},
        409: {"description": "Another NGO is already confirmed for this donation"},
    },
)
def update_request_status(request_id: int, body: RequestStatusUpdate, db: Session = Depends(get_db)):
    expire_overdue_donations(db)
    request = db.get(DonationRequest, request_id)
    if request is None:
        raise HTTPException(status_code=404, detail="Request not found")

    target = body.status.value
    check_transition(REQUEST_TRANSITIONS, request.status, target, body.actor_role.value, "request")

    donation = db.get(Donation, request.donation_id)

    if target == RequestStatus.ACCEPTED.value:
        # Only ONE confirmed NGO per donation
        already_accepted = db.scalar(
            select(DonationRequest.id).where(
                DonationRequest.donation_id == donation.id,
                DonationRequest.status == RequestStatus.ACCEPTED.value,
            )
        )
        if donation.status != DonationStatus.REQUESTED.value or already_accepted:
            raise HTTPException(
                status_code=409,
                detail="Another NGO is already confirmed for this donation (or it is no longer Requested)",
            )
        request.status = target
        donation.status = DonationStatus.ACCEPTED.value
        others = db.scalars(
            select(DonationRequest).where(
                DonationRequest.donation_id == donation.id,
                DonationRequest.id != request.id,
                DonationRequest.status == RequestStatus.PENDING.value,
            )
        ).all()
        for other in others:
            other.status = RequestStatus.REJECTED.value
    else:
        # Rejected (restaurant) or Cancelled (ngo)
        request.status = target
        db.flush()
        refresh_donation_after_request_change(db, donation)

    db.commit()  # everything above happens in ONE transaction
    db.refresh(request)
    return request
