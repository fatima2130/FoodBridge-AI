"""Admin summary counts (for the demo dashboard)."""
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.enums import DonationStatus, RequestStatus
from app.models import DiscountedOffer, Donation, DonationRequest, OfferOrder, User
from app.schemas import AdminSummary
from app.status_rules import expire_overdue_donations, expire_overdue_offers

router = APIRouter(prefix="/admin", tags=["Admin"])

DEMO_EMAIL_SUFFIX = "@demo.foodbridge.test"


def _count_by(db: Session, column) -> dict[str, int]:
    return {value: count for value, count in db.execute(select(column, func.count()).group_by(column)).all()}


def _total(db: Session, model) -> int:
    return db.scalar(select(func.count()).select_from(model))


@router.get("/summary", response_model=AdminSummary)
def admin_summary(db: Session = Depends(get_db)):
    expire_overdue_donations(db)
    expire_overdue_offers(db)

    # every status is listed, even with count 0
    donations_by_status = {s.value: 0 for s in DonationStatus} | _count_by(db, Donation.status)
    requests_by_status = {s.value: 0 for s in RequestStatus} | _count_by(db, DonationRequest.status)

    # demo data = users created by the seed script (fictional @demo.foodbridge.test emails)
    demo_users = db.scalar(select(func.count()).select_from(User).where(User.email.like(f"%{DEMO_EMAIL_SUFFIX}")))

    return AdminSummary(
        total_donations=_total(db, Donation),
        donations_by_status=donations_by_status,
        total_requests=_total(db, DonationRequest),
        requests_by_status=requests_by_status,
        completed_handovers=donations_by_status[DonationStatus.DISTRIBUTED.value],
        total_offers=_total(db, DiscountedOffer),
        total_offer_orders=_total(db, OfferOrder),
        is_demo_data=demo_users > 0,
    )
