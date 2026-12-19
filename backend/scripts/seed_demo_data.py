"""Loads FICTIONAL demo data. Run from the backend folder:

    python -m scripts.seed_demo_data

Safe to run twice: if the demo users already exist it does nothing.
All names are fictional ('Demo ...'). Coordinates are made up for demo only.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app import models  # noqa: F401
from app.database import Base, SessionLocal, engine
from app.enums import DonationStatus as DS
from app.enums import OfferStatus, OrderStatus, RequestStatus as RS
from app.models import DiscountedOffer, Donation, DonationRequest, NGOProfile, OfferOrder, User

DOMAIN = "@demo.foodbridge.test"


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.scalar(select(User).where(User.email == f"admin{DOMAIN}")):
            print("Demo data already exists - nothing to do.")
            return

        now = datetime.now(timezone.utc)

        def user(name, email, role, org=None, location=None, lat=None, lon=None):
            u = User(name=name, email=f"{email}{DOMAIN}", role=role, organization_name=org,
                     location=location, latitude=lat, longitude=lon)
            db.add(u)
            db.flush()
            return u

        rest_a = user("Demo Owner ABC", "restaurant.abc", "restaurant", "Demo Restaurant ABC",
                      "Demo Street 1, Demo City", 24.8607, 67.0011)
        rest_b = user("Demo Owner Bakery", "restaurant.bakery", "restaurant", "Demo Bakery B",
                      "Demo Street 2, Demo City", 24.8650, 67.0100)
        ngo_a = user("Demo NGO A Manager", "ngo.a", "ngo", "Demo NGO A", "Demo Road 10", 24.8700, 67.0300)
        ngo_b = user("Demo NGO B Manager", "ngo.b", "ngo", "Demo NGO B", "Demo Road 20")  # no coords -> demo distance
        ngo_c = user("Demo NGO C Manager", "ngo.c", "ngo", "Demo NGO C", "Demo Road 30", 24.9000, 67.0800)
        buyer = user("Demo Buyer", "buyer", "buyer", None, "Demo Colony")
        user("Demo Admin", "admin", "admin", "FoodBridge Demo Admin")

        db.add_all([
            NGOProfile(user_id=ngo_a.id, accepted_categories=["cooked_meal", "bakery", "packaged_food"],
                       capacity=50, is_available=True, location="Demo Road 10", latitude=24.8700, longitude=67.0300),
            NGOProfile(user_id=ngo_b.id, accepted_categories=["cooked_meal", "fruits_vegetables"],
                       capacity=100, is_available=True, location="Demo Road 20"),
            NGOProfile(user_id=ngo_c.id, accepted_categories=["bakery", "dairy"],
                       capacity=20, is_available=True, location="Demo Road 30", latitude=24.9000, longitude=67.0800),
        ])

        def donation(rest, food, cat, qty, unit, status, hours_left, storage, desc=None):
            d = Donation(restaurant_id=rest.id, food_name=food, food_category=cat, quantity=qty, unit=unit,
                         description=desc, prepared_at=now - timedelta(hours=2), storage_condition=storage,
                         location=rest.location, pickup_deadline=now + timedelta(hours=hours_left), status=status)
            db.add(d)
            db.flush()
            return d

        d1 = donation(rest_a, "Biryani", "cooked_meal", 30, "boxes", DS.AVAILABLE.value, 6,
                      "Hot, insulated boxes", "Demo chicken biryani")
        d2 = donation(rest_a, "Vegetable curry", "cooked_meal", 20, "portions", DS.REQUESTED.value, 5,
                      "Hot, insulated boxes")
        d3 = donation(rest_b, "Bread loaves", "bakery", 15, "packs", DS.ACCEPTED.value, 4, "Room temperature")
        d4 = donation(rest_b, "Cake slices", "bakery", 40, "pieces", DS.DISTRIBUTED.value, -1, "Chilled")

        db.add_all([
            DonationRequest(donation_id=d2.id, ngo_id=ngo_a.id, requested_quantity=20, status=RS.PENDING.value),
            DonationRequest(donation_id=d2.id, ngo_id=ngo_b.id, requested_quantity=20, status=RS.PENDING.value),
            DonationRequest(donation_id=d3.id, ngo_id=ngo_c.id, requested_quantity=15, status=RS.ACCEPTED.value),
            DonationRequest(donation_id=d4.id, ngo_id=ngo_a.id, requested_quantity=40, status=RS.ACCEPTED.value),
        ])

        # P1 demo offer + order
        offer = DiscountedOffer(restaurant_id=rest_b.id, food_name="Bakery box", quantity=10, unit="boxes",
                                original_price=1000, offer_price=500, currency="PKR",
                                available_from=now, pickup_deadline=now + timedelta(hours=5),
                                status=OfferStatus.ACTIVE.value, description="Demo end-of-day bakery box")
        db.add(offer)
        db.flush()
        db.add(OfferOrder(offer_id=offer.id, buyer_id=buyer.id, quantity=2, status=OrderStatus.RESERVED.value))

        db.commit()
        print("Demo data loaded: 7 users, 3 NGO profiles, 4 donations, 4 requests, 1 offer, 1 order.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
