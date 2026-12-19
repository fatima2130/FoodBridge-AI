"""Donations: create, list, detail, analyze (AI), matches, status update."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.enums import DonationStatus, FoodCategory, UserRole
from app.models import Donation, DonationRequest, NGOProfile, User
from app.schemas import (
    AnalyzeIn,
    AnalyzeOut,
    DonationCreate,
    DonationDetailOut,
    DonationOut,
    DonationStatusUpdate,
    MatchOut,
)
from app.services import ai_client, matching
from app.status_rules import (
    DONATION_TRANSITIONS,
    cancel_pending_requests,
    check_transition,
    expire_overdue_donations,
    utcnow,
)

router = APIRouter(prefix="/donations", tags=["Donations"])


@router.post(
    "",
    response_model=DonationOut,
    status_code=201,
    responses={
        404: {"description": "Restaurant not found"},
        400: {"description": "pickup_deadline is in the past"},
        422: {"description": "Missing or invalid field"},
    },
)
def create_donation(body: DonationCreate, db: Session = Depends(get_db)):
    restaurant = db.get(User, body.restaurant_id)
    if (
        restaurant is None
        or restaurant.role != UserRole.RESTAURANT.value
        or not restaurant.is_active
    ):
        raise HTTPException(
            status_code=404, detail="Restaurant not found (must be an active user with role 'restaurant')"
        )
    if body.pickup_deadline <= utcnow():
        raise HTTPException(status_code=400, detail="pickup_deadline must be in the future")

    donation = Donation(
        restaurant_id=body.restaurant_id,
        food_name=body.food_name,
        food_category=body.food_category.value,
        quantity=body.quantity,
        unit=body.unit.value,
        description=body.description,
        prepared_at=body.prepared_at,
        storage_condition=body.storage_condition,
        location=body.location,
        pickup_deadline=body.pickup_deadline,
        status=DonationStatus.AVAILABLE.value,  # always set by the server
    )
    db.add(donation)
    db.commit()
    db.refresh(donation)
    return donation


@router.get("", response_model=list[DonationOut])
def list_donations(
    status: Optional[DonationStatus] = None,
    food_category: Optional[FoodCategory] = None,
    restaurant_id: Optional[int] = None,
    available_only: bool = False,
    db: Session = Depends(get_db),
):
    """available_only=true returns donations that are Available or Requested."""
    expire_overdue_donations(db)
    stmt = select(Donation).order_by(Donation.id)
    if status is not None:
        stmt = stmt.where(Donation.status == status.value)
    if food_category is not None:
        stmt = stmt.where(Donation.food_category == food_category.value)
    if restaurant_id is not None:
        stmt = stmt.where(Donation.restaurant_id == restaurant_id)
    if available_only:
        stmt = stmt.where(
            Donation.status.in_([DonationStatus.AVAILABLE.value, DonationStatus.REQUESTED.value])
        )
    return db.scalars(stmt).all()


@router.post("/analyze", response_model=AnalyzeOut)
def analyze_donation_text(body: AnalyzeIn):
    """Turns free text into donation fields. NEVER saves anything.
    If the AI is unavailable the response has ai_available=false (still HTTP 200)."""
    return ai_client.analyze_listing(body.text)


@router.get(
    "/{donation_id}",
    response_model=DonationDetailOut,
    responses={404: {"description": "Donation not found"}},
)
def get_donation(donation_id: int, db: Session = Depends(get_db)):
    expire_overdue_donations(db)
    donation = db.get(Donation, donation_id)
    if donation is None:
        raise HTTPException(status_code=404, detail="Donation not found")
    count = db.scalar(
        select(func.count()).select_from(DonationRequest).where(DonationRequest.donation_id == donation_id)
    )
    data = DonationOut.model_validate(donation).model_dump()
    return DonationDetailOut(**data, requests_count=count)


@router.get(
    "/{donation_id}/matches",
    response_model=list[MatchOut],
    responses={404: {"description": "Donation not found"}, 400: {"description": "Donation is not Available/Requested"}},
)
def get_matches(donation_id: int, db: Session = Depends(get_db)):
    expire_overdue_donations(db)
    donation = db.get(Donation, donation_id)
    if donation is None:
        raise HTTPException(status_code=404, detail="Donation not found")
    if donation.status not in (DonationStatus.AVAILABLE.value, DonationStatus.REQUESTED.value):
        raise HTTPException(
            status_code=400,
            detail=f"Matches are only available for Available/Requested donations (this one is '{donation.status}')",
        )

    restaurant = db.get(User, donation.restaurant_id)
    donation_dict = {
        "id": donation.id,
        "food_category": donation.food_category,
        "quantity": donation.quantity,
        "unit": donation.unit,
        "pickup_deadline": donation.pickup_deadline,
        "latitude": restaurant.latitude if restaurant else None,
        "longitude": restaurant.longitude if restaurant else None,
    }

    rows = db.execute(select(NGOProfile, User).join(User, User.id == NGOProfile.user_id)).all()
    ngos = []
    for profile, user in rows:
        ngos.append(
            {
                "ngo_id": user.id,
                "organization_name": user.organization_name or user.name,
                "accepted_categories": profile.accepted_categories,
                "capacity": profile.capacity,
                "is_active": user.is_active,
                "is_available": profile.is_available,
                "availability_start": profile.availability_start,
                "availability_end": profile.availability_end,
                "latitude": profile.latitude if profile.latitude is not None else user.latitude,
                "longitude": profile.longitude if profile.longitude is not None else user.longitude,
            }
        )
    return matching.rank_ngos(donation_dict, ngos)


@router.patch(
    "/{donation_id}/status",
    response_model=DonationOut,
    responses={
        400: {"description": "Invalid transition"},
        403: {"description": "Wrong role"},
        404: {"description": "Donation not found"},
    },
)
def update_donation_status(donation_id: int, body: DonationStatusUpdate, db: Session = Depends(get_db)):
    expire_overdue_donations(db)
    donation = db.get(Donation, donation_id)
    if donation is None:
        raise HTTPException(status_code=404, detail="Donation not found")

    target = body.status.value
    # Requested / Accepted are set only by the request logic
    if target in (DonationStatus.REQUESTED.value, DonationStatus.ACCEPTED.value):
        raise HTTPException(
            status_code=400,
            detail=f"Status '{target}' cannot be set manually: use the donation-requests endpoints.",
        )

    check_transition(DONATION_TRANSITIONS, donation.status, target, body.actor_role.value, "donation")

    donation.status = target
    if target in (DonationStatus.CANCELLED.value, DonationStatus.REJECTED.value):
        cancel_pending_requests(db, donation.id)  # all Pending requests become Cancelled
    db.commit()
    db.refresh(donation)
    return donation