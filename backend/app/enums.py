"""All enums. Values are stored in the database as these exact strings."""
from enum import Enum


class UserRole(str, Enum):
    RESTAURANT = "restaurant"
    NGO = "ngo"
    BUYER = "buyer"
    ADMIN = "admin"


class FoodCategory(str, Enum):
    COOKED_MEAL = "cooked_meal"
    BAKERY = "bakery"
    FRUITS_VEGETABLES = "fruits_vegetables"
    PACKAGED_FOOD = "packaged_food"
    DAIRY = "dairy"
    BEVERAGES = "beverages"
    OTHER = "other"


class Unit(str, Enum):
    KG = "kg"
    PORTIONS = "portions"
    BOXES = "boxes"
    PACKS = "packs"
    LITERS = "liters"
    PIECES = "pieces"


class DonationStatus(str, Enum):
    AVAILABLE = "Available"
    REQUESTED = "Requested"
    ACCEPTED = "Accepted"
    READY_FOR_PICKUP = "Ready for Pickup"
    PICKED_UP = "Picked Up"
    DISTRIBUTED = "Distributed"
    REJECTED = "Rejected"
    CANCELLED = "Cancelled"
    EXPIRED = "Expired"


class RequestStatus(str, Enum):
    PENDING = "Pending"
    ACCEPTED = "Accepted"
    REJECTED = "Rejected"
    CANCELLED = "Cancelled"


class OfferStatus(str, Enum):  # P1
    ACTIVE = "Active"
    CANCELLED = "Cancelled"
    EXPIRED = "Expired"


class OrderStatus(str, Enum):  # P1
    RESERVED = "Reserved"
    CONFIRMED = "Confirmed"
    READY_FOR_PICKUP = "Ready for Pickup"
    COMPLETED = "Completed"
    REJECTED = "Rejected"
    CANCELLED = "Cancelled"
    EXPIRED = "Expired"
