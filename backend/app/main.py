"""FoodBridge AI backend: FastAPI app, CORS, routers, table creation, /health."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import models  # noqa: F401  (registers the tables)
from app.config import CORS_ORIGINS
from app.database import Base, engine
from app.routers import admin, donation_requests, donations, ngo_profiles, offer_orders, offers, users


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)  # create tables on startup
    yield


app = FastAPI(
    title="FoodBridge AI API",
    version="1.0.0",
    description=(
        "Backend for FoodBridge AI. Restaurants list surplus food, NGOs request it. "
        "Errors use the standard body {\"detail\": \"message\"}. Demo data is fictional."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(users.router)
app.include_router(ngo_profiles.router)
app.include_router(donations.router)
app.include_router(donation_requests.router)
app.include_router(admin.router)
app.include_router(offers.router)
app.include_router(offer_orders.router)


@app.get(
    "/health",
    tags=["Health"],
    responses={200: {"content": {"application/json": {"example": {"status": "ok"}}}}},
)
def health():
    return {"status": "ok"}