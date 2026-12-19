"""P1: discounted offers (separate from donations)."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.enums import OfferStatus, UserRole
from app.models import DiscountedOffer, User
from app.schemas import OfferCreate, OfferOut
from app.status_rules import expire_overdue_offers, utcnow

router = APIRouter(prefix="/offers", tags=["Offers (P1)"])


@router.post(
    "",
    response_model=OfferOut,
    status_code=201,
    responses={
        404: {"description": "Restaurant not found"},
        400: {"description": "offer_price must be lower than original_price / deadline in the past"},
        422: {"description": "Missing or invalid field"},
    },
)
def create_offer(body: OfferCreate, db: Session = Depends(get_db)):
    restaurant = db.get(User, body.restaurant_id)
    if restaurant is None or restaurant.role != UserRole.RESTAURANT.value or not restaurant.is_active:
        raise HTTPException(
            status_code=404, detail="Restaurant not found (must be an active user with role 'restaurant')"
        )
    if body.offer_price >= body.original_price:
        raise HTTPException(status_code=400, detail="offer_price must be lower than original_price")
    if body.pickup_deadline <= utcnow():
        raise HTTPException(status_code=400, detail="pickup_deadline must be in the future")

    offer = DiscountedOffer(
        restaurant_id=body.restaurant_id,
        food_name=body.food_name,
        quantity=body.quantity,
        unit=body.unit.value,
        original_price=body.original_price,
        offer_price=body.offer_price,
        currency=body.currency,
        available_from=body.available_from,
        pickup_deadline=body.pickup_deadline,
        description=body.description,
        status=OfferStatus.ACTIVE.value,
    )
    db.add(offer)
    db.commit()
    db.refresh(offer)
    return offer


@router.get("", response_model=list[OfferOut])
def list_offers(
    status: OfferStatus = OfferStatus.ACTIVE,
    restaurant_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    expire_overdue_offers(db)
    stmt = select(DiscountedOffer).where(DiscountedOffer.status == status.value).order_by(DiscountedOffer.id)
    if restaurant_id is not None:
        stmt = stmt.where(DiscountedOffer.restaurant_id == restaurant_id)
    return db.scalars(stmt).all()
