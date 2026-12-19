"""NGO profiles: create / list / get / update."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.enums import UserRole
from app.models import NGOProfile, User
from app.schemas import NGOProfileCreate, NGOProfileOut, NGOProfileUpdate

router = APIRouter(prefix="/ngo-profiles", tags=["NGO profiles"])


@router.post(
    "",
    response_model=NGOProfileOut,
    status_code=201,
    responses={
        404: {"description": "User not found"},
        400: {"description": "User is not role ngo"},
        409: {"description": "Profile already exists"},
    },
)
def create_ngo_profile(body: NGOProfileCreate, db: Session = Depends(get_db)):
    user = db.get(User, body.user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if user.role != UserRole.NGO.value:
        raise HTTPException(status_code=400, detail="User is not role 'ngo'")
    if db.scalar(select(NGOProfile).where(NGOProfile.user_id == body.user_id)):
        raise HTTPException(status_code=409, detail="This NGO already has a profile")
    profile = NGOProfile(
        user_id=body.user_id,
        accepted_categories=[c.value for c in body.accepted_categories],
        capacity=body.capacity,
        is_available=body.is_available,
        availability_start=body.availability_start,
        availability_end=body.availability_end,
        location=body.location,
        latitude=body.latitude,
        longitude=body.longitude,
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


@router.get("", response_model=list[NGOProfileOut])
def list_ngo_profiles(db: Session = Depends(get_db)):
    return db.scalars(select(NGOProfile).order_by(NGOProfile.id)).all()


def _get_profile_or_404(db: Session, user_id: int) -> NGOProfile:
    profile = db.scalar(select(NGOProfile).where(NGOProfile.user_id == user_id))
    if profile is None:
        raise HTTPException(status_code=404, detail="NGO profile not found")
    return profile


@router.get("/{user_id}", response_model=NGOProfileOut, responses={404: {"description": "Not found"}})
def get_ngo_profile(user_id: int, db: Session = Depends(get_db)):
    return _get_profile_or_404(db, user_id)


@router.patch(
    "/{user_id}",
    response_model=NGOProfileOut,
    responses={404: {"description": "Not found"}, 422: {"description": "Invalid value"}},
)
def update_ngo_profile(user_id: int, body: NGOProfileUpdate, db: Session = Depends(get_db)):
    profile = _get_profile_or_404(db, user_id)
    changes = body.model_dump(exclude_unset=True)

    # These columns cannot be empty
    for key in ("accepted_categories", "capacity", "is_available"):
        if key in changes and changes[key] is None:
            raise HTTPException(status_code=422, detail=f"{key} cannot be null")
    if "accepted_categories" in changes:
        changes["accepted_categories"] = [c.value for c in changes["accepted_categories"]]

    for key, value in changes.items():
        setattr(profile, key, value)

    if (
        profile.availability_start
        and profile.availability_end
        and profile.availability_end <= profile.availability_start
    ):
        db.rollback()
        raise HTTPException(status_code=422, detail="availability_end must be after availability_start")

    db.commit()
    db.refresh(profile)
    return profile
