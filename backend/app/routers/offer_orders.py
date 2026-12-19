"""P1: orders on discounted offers (separate from donation requests)."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.enums import OfferStatus, OrderStatus, UserRole
from app.models import DiscountedOffer, OfferOrder, User
from app.schemas import OfferOrderCreate, OfferOrderOut, OrderStatusUpdate
from app.status_rules import ORDER_TRANSITIONS, check_transition, expire_overdue_offers

router = APIRouter(prefix="/offer-orders", tags=["Offer orders (P1)"])

# Orders that still "use up" quantity of an offer
_HOLDING = [
    OrderStatus.RESERVED.value,
    OrderStatus.CONFIRMED.value,
    OrderStatus.READY_FOR_PICKUP.value,
    OrderStatus.COMPLETED.value,
]


def _remaining_quantity(db: Session, offer: DiscountedOffer) -> float:
    used = db.scalar(
        select(func.coalesce(func.sum(OfferOrder.quantity), 0.0)).where(
            OfferOrder.offer_id == offer.id, OfferOrder.status.in_(_HOLDING)
        )
    )
    return offer.quantity - used


@router.post(
    "",
    response_model=OfferOrderOut,
    status_code=201,
    responses={
        404: {"description": "Offer or buyer not found"},
        400: {"description": "Offer not active / quantity exceeds remaining"},
    },
)
def create_order(body: OfferOrderCreate, db: Session = Depends(get_db)):
    expire_overdue_offers(db)
    offer = db.get(DiscountedOffer, body.offer_id)
    if offer is None:
        raise HTTPException(status_code=404, detail="Offer not found")
    buyer = db.get(User, body.buyer_id)
    if buyer is None:
        raise HTTPException(status_code=404, detail="Buyer not found")
    if buyer.role != UserRole.BUYER.value or not buyer.is_active:
        raise HTTPException(status_code=400, detail="buyer_id must be an active user with role 'buyer'")
    if offer.status != OfferStatus.ACTIVE.value:
        raise HTTPException(status_code=400, detail=f"Offer is not active (status is '{offer.status}')")

    remaining = _remaining_quantity(db, offer)
    if body.quantity > remaining:
        raise HTTPException(
            status_code=400,
            detail=f"Quantity {body.quantity:g} exceeds the remaining quantity ({remaining:g})",
        )

    order = OfferOrder(
        offer_id=offer.id,
        buyer_id=buyer.id,
        quantity=body.quantity,
        status=OrderStatus.RESERVED.value,
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


@router.get("", response_model=list[OfferOrderOut])
def list_orders(
    offer_id: Optional[int] = None,
    buyer_id: Optional[int] = None,
    status: Optional[OrderStatus] = None,
    db: Session = Depends(get_db),
):
    expire_overdue_offers(db)
    stmt = select(OfferOrder).order_by(OfferOrder.id)
    if offer_id is not None:
        stmt = stmt.where(OfferOrder.offer_id == offer_id)
    if buyer_id is not None:
        stmt = stmt.where(OfferOrder.buyer_id == buyer_id)
    if status is not None:
        stmt = stmt.where(OfferOrder.status == status.value)
    return db.scalars(stmt).all()


@router.patch(
    "/{order_id}/status",
    response_model=OfferOrderOut,
    responses={
        400: {"description": "Invalid transition"},
        403: {"description": "Wrong role"},
        404: {"description": "Order not found"},
    },
)
def update_order_status(order_id: int, body: OrderStatusUpdate, db: Session = Depends(get_db)):
    expire_overdue_offers(db)
    order = db.get(OfferOrder, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    check_transition(ORDER_TRANSITIONS, order.status, body.status.value, body.actor_role.value, "order")
    order.status = body.status.value
    db.commit()
    db.refresh(order)
    return order
