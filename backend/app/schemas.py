"""Pydantic v2 schemas: request (Create/Update), response (Out) and helper schemas.

Datetimes: ISO 8601 accepted. Timezone-aware values are converted to UTC,
naive values are treated as UTC.
"""
from datetime import datetime, timezone
from typing import Annotated, Optional

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.enums import (
    DonationStatus,
    FoodCategory,
    OfferStatus,
    OrderStatus,
    RequestStatus,
    Unit,
    UserRole,
)


def _to_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


UTCDatetime = Annotated[datetime, AfterValidator(_to_utc)]
NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


# ---------------------------------------------------------------- Users
class UserCreate(BaseModel):
    name: NonEmptyStr
    email: NonEmptyStr
    role: UserRole
    organization_name: Optional[str] = None
    location: Optional[str] = None
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        # Simple check on purpose (no EmailStr = no extra dependency)
        v = v.lower()
        if "@" not in v or v.startswith("@") or v.endswith("@"):
            raise ValueError("email must look like name@example.com")
        return v

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "Demo Restaurant Owner",
                "email": "owner@demo.foodbridge.test",
                "role": "restaurant",
                "organization_name": "Demo Restaurant ABC",
                "location": "Demo Street, Hyderabad",
            }
        }
    )


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role: UserRole
    organization_name: Optional[str] = None
    location: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    is_active: bool
    created_at: datetime


# ---------------------------------------------------------- NGO profiles
class NGOProfileCreate(BaseModel):
    user_id: int
    accepted_categories: list[FoodCategory] = Field(min_length=1)
    capacity: float = Field(gt=0)
    is_available: bool = True
    availability_start: Optional[UTCDatetime] = None
    availability_end: Optional[UTCDatetime] = None
    location: Optional[str] = None
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def check_window(self):
        if (
            self.availability_start
            and self.availability_end
            and self.availability_end <= self.availability_start
        ):
            raise ValueError("availability_end must be after availability_start")
        return self

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "user_id": 3,
                "accepted_categories": ["cooked_meal", "bakery"],
                "capacity": 50,
                "is_available": True,
                "location": "Demo NGO A, Demo Road",
            }
        }
    )


class NGOProfileUpdate(BaseModel):
    """All fields optional. Only the fields you send are changed."""

    accepted_categories: Optional[list[FoodCategory]] = Field(default=None, min_length=1)
    capacity: Optional[float] = Field(default=None, gt=0)
    is_available: Optional[bool] = None
    availability_start: Optional[UTCDatetime] = None
    availability_end: Optional[UTCDatetime] = None
    location: Optional[str] = None
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)

    model_config = ConfigDict(
        json_schema_extra={"example": {"capacity": 80, "is_available": True}}
    )


class NGOProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    organization_name: Optional[str] = None
    accepted_categories: list[FoodCategory]
    capacity: float
    is_available: bool
    availability_start: Optional[datetime] = None
    availability_end: Optional[datetime] = None
    location: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None


# -------------------------------------------------------------- Donations
class DonationCreate(BaseModel):
    # The client may send "status" but it is ignored: the server sets Available.
    restaurant_id: int
    food_name: NonEmptyStr
    food_category: FoodCategory
    quantity: float = Field(gt=0)
    unit: Unit
    storage_condition: NonEmptyStr
    location: NonEmptyStr
    pickup_deadline: UTCDatetime
    description: Optional[str] = None
    prepared_at: Optional[UTCDatetime] = None

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "restaurant_id": 2,
                "food_name": "Biryani",
                "food_category": "cooked_meal",
                "quantity": 30,
                "unit": "boxes",
                "description": "Fresh chicken biryani",
                "prepared_at": "2026-12-19T12:00:00+05:00",
                "storage_condition": "Hot, insulated boxes",
                "location": "Demo Restaurant ABC, Demo Street",
                "pickup_deadline": "2026-12-19T20:00:00+05:00",
            }
        }
    )


class DonationOut(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": 1,
                "restaurant_id": 2,
                "food_name": "Biryani",
                "food_category": "cooked_meal",
                "quantity": 30,
                "unit": "boxes",
                "description": "Fresh chicken biryani",
                "prepared_at": "2026-12-19T07:00:00Z",
                "storage_condition": "Hot, insulated boxes",
                "location": "Demo Restaurant ABC, Demo Street",
                "pickup_deadline": "2026-12-19T15:00:00Z",
                "status": "Available",
                "created_at": "2026-12-19T08:00:00Z",
                "updated_at": "2026-12-19T08:00:00Z",
            }
        },
    )

    id: int
    restaurant_id: int
    food_name: str
    food_category: FoodCategory
    quantity: float
    unit: Unit
    description: Optional[str] = None
    prepared_at: Optional[datetime] = None
    storage_condition: str
    location: str
    pickup_deadline: datetime
    status: DonationStatus
    created_at: datetime
    updated_at: datetime


class DonationDetailOut(DonationOut):
    requests_count: int


class DonationStatusUpdate(BaseModel):
    status: DonationStatus
    actor_role: UserRole

    model_config = ConfigDict(
        json_schema_extra={"example": {"status": "Ready for Pickup", "actor_role": "restaurant"}}
    )


# --------------------------------------------------------------- AI analyze
class AnalyzeIn(BaseModel):
    text: str

    @field_validator("text")
    @classmethod
    def not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("text must not be empty")
        return v.strip()

    model_config = ConfigDict(
        json_schema_extra={"example": {"text": "30 boxes of chicken biryani, cooked today"}}
    )


class AnalyzeOut(BaseModel):
    food_name: Optional[str] = None
    food_category: Optional[str] = None
    quantity: Optional[float] = None
    unit: Optional[str] = None
    description: Optional[str] = None
    prepared_at: Optional[str] = None
    storage_condition: Optional[str] = None
    location: Optional[str] = None
    pickup_deadline: Optional[str] = None
    missing_fields: list[str]
    uncertain_fields: list[str]
    ai_available: bool
    message: str

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "food_name": "Biryani",
                "food_category": "cooked_meal",
                "quantity": 30,
                "unit": "boxes",
                "description": None,
                "prepared_at": None,
                "storage_condition": None,
                "location": None,
                "pickup_deadline": None,
                "missing_fields": ["storage_condition", "location", "pickup_deadline"],
                "uncertain_fields": [],
                "ai_available": True,
                "message": "",
            }
        }
    )


# ----------------------------------------------------------------- Matching
class MatchOut(BaseModel):
    ngo_id: int
    organization_name: str
    score: float
    distance_km: float
    distance_is_demo: bool
    reasons: list[str]

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "ngo_id": 5,
                "organization_name": "Demo NGO A",
                "score": 87.5,
                "distance_km": 2.4,
                "distance_is_demo": True,
                "reasons": [
                    "Accepts cooked_meal",
                    "Capacity 50 >= 30 boxes",
                    "Distance 2.4 km (demo value)",
                    "Can collect before the deadline",
                ],
            }
        }
    )


# --------------------------------------------------------- Donation requests
class DonationRequestCreate(BaseModel):
    donation_id: int
    ngo_id: int
    requested_quantity: Optional[float] = Field(default=None, gt=0)  # default = full quantity

    model_config = ConfigDict(
        json_schema_extra={"example": {"donation_id": 1, "ngo_id": 5, "requested_quantity": 30}}
    )


class DonationRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    donation_id: int
    ngo_id: int
    requested_quantity: float
    status: RequestStatus
    created_at: datetime
    updated_at: datetime


class RequestStatusUpdate(BaseModel):
    status: RequestStatus
    actor_role: UserRole

    model_config = ConfigDict(
        json_schema_extra={"example": {"status": "Accepted", "actor_role": "restaurant"}}
    )


# ------------------------------------------------------------------- Admin
class AdminSummary(BaseModel):
    total_donations: int
    donations_by_status: dict[str, int]
    total_requests: int
    requests_by_status: dict[str, int]
    completed_handovers: int
    total_offers: int
    total_offer_orders: int
    is_demo_data: bool


# ------------------------------------------------------- Offers (P1)
class OfferCreate(BaseModel):
    restaurant_id: int
    food_name: NonEmptyStr
    quantity: float = Field(gt=0)
    unit: Unit
    original_price: float = Field(gt=0)
    offer_price: float = Field(gt=0)
    currency: NonEmptyStr = "PKR"
    available_from: UTCDatetime
    pickup_deadline: UTCDatetime
    description: Optional[str] = None

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "restaurant_id": 2,
                "food_name": "Bakery box",
                "quantity": 10,
                "unit": "boxes",
                "original_price": 1000,
                "offer_price": 500,
                "currency": "PKR",
                "available_from": "2026-12-19T18:00:00+05:00",
                "pickup_deadline": "2026-12-19T22:00:00+05:00",
                "description": "End-of-day bakery items",
            }
        }
    )


class OfferOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    restaurant_id: int
    food_name: str
    quantity: float
    unit: Unit
    original_price: float
    offer_price: float
    currency: str
    available_from: datetime
    pickup_deadline: datetime
    status: OfferStatus
    description: Optional[str] = None
    created_at: datetime


class OfferOrderCreate(BaseModel):
    offer_id: int
    buyer_id: int
    quantity: float = Field(gt=0)

    model_config = ConfigDict(
        json_schema_extra={"example": {"offer_id": 1, "buyer_id": 6, "quantity": 2}}
    )


class OfferOrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    offer_id: int
    buyer_id: int
    quantity: float
    status: OrderStatus
    created_at: datetime
    updated_at: datetime


class OrderStatusUpdate(BaseModel):
    status: OrderStatus
    actor_role: UserRole

    model_config = ConfigDict(
        json_schema_extra={"example": {"status": "Confirmed", "actor_role": "restaurant"}}
    )
