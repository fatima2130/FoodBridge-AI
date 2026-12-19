# FoodBridge AI - Backend (Member 1)

FastAPI + SQLAlchemy 2.0 + SQLite + Pydantic v2. FastAPI owns ALL database access;
Streamlit talks to it over HTTP only. All demo data is **fictional**.

## Setup and run (from the `backend` folder)

Windows (PowerShell):
```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python -m scripts.seed_demo_data
uvicorn app.main:app --reload --port 8000
pytest -q
```

macOS / Linux:
```
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -m scripts.seed_demo_data
uvicorn app.main:app --reload --port 8000
pytest -q
```

Swagger UI: http://127.0.0.1:8000/docs   |   Health: http://127.0.0.1:8000/health

Never commit `.env`. The Gemini key goes only in `.env` (`GEMINI_API_KEY`).

## Conventions (for Member 3 / frontend)
- JSON is snake_case. Errors: `{"detail": "message"}`.
- Datetimes are ISO 8601. Send an offset (Karachi = `+05:00`), e.g. `2026-12-19T20:00:00+05:00`.
  Naive values are treated as UTC. Responses are always UTC (`...Z`).
- `restaurant_id`, `ngo_id`, `buyer_id` are all `users.id`.
- `actor_role` in the body replaces login for status updates.

## Enums (exact values)
| Enum | Values |
|---|---|
| UserRole | restaurant, ngo, buyer, admin |
| FoodCategory | cooked_meal, bakery, fruits_vegetables, packaged_food, dairy, beverages, other |
| Unit | kg, portions, boxes, packs, liters, pieces |
| DonationStatus | Available, Requested, Accepted, Ready for Pickup, Picked Up, Distributed, Rejected, Cancelled, Expired |
| RequestStatus | Pending, Accepted, Rejected, Cancelled |
| OfferStatus (P1) | Active, Cancelled, Expired |
| OrderStatus (P1) | Reserved, Confirmed, Ready for Pickup, Completed, Rejected, Cancelled, Expired |

## Routes
| Method | Path | Notes / errors |
|---|---|---|
| GET | /health | `{"status":"ok"}` |
| POST | /users | 201; 409 email exists; 422 |
| GET | /users | query: role, is_active |
| GET | /users/{user_id} | 404 |
| POST | /ngo-profiles | 201; 404; 400 user not ngo; 409 exists |
| GET | /ngo-profiles | list (with organization_name) |
| GET | /ngo-profiles/{user_id} | 404 |
| PATCH | /ngo-profiles/{user_id} | 404; 422 |
| POST | /donations | 201 (status always Available); 404 restaurant; 422; 400 deadline in the past |
| GET | /donations | query: status, food_category, restaurant_id, available_only (Available + Requested) |
| POST | /donations/analyze | body `{text}`; always 200 (ai_available=false if AI is down); 422 empty text; saves nothing |
| GET | /donations/{id} | donation + requests_count; 404 |
| GET | /donations/{id}/matches | ranked eligible NGOs; 404; 400 if not Available/Requested |
| PATCH | /donations/{id}/status | 400 invalid transition; 403 wrong role; 404 |
| POST | /donation-requests | 201 Pending; 404; 400 not requestable / too large / expired / NGO not eligible; 409 duplicate |
| GET | /donation-requests | query: donation_id, ngo_id, status |
| PATCH | /donation-requests/{id}/status | 400; 403; 404; 409 another NGO already confirmed |
| GET | /admin/summary | counts incl. completed_handovers |
| POST | /offers (P1) | 201; 404; 422; 400 offer_price must be lower than original_price |
| GET | /offers (P1) | query: status (default Active), restaurant_id |
| POST | /offer-orders (P1) | 201 Reserved; 404; 400 offer not active / quantity exceeds remaining |
| GET | /offer-orders (P1) | query: offer_id, buyer_id, status |
| PATCH | /offer-orders/{id}/status (P1) | 400; 403; 404 |

### Example: create a donation
Request `POST /donations`
```json
{"restaurant_id": 2, "food_name": "Biryani", "food_category": "cooked_meal",
 "quantity": 30, "unit": "boxes", "description": "Fresh chicken biryani",
 "prepared_at": "2026-12-19T12:00:00+05:00",
 "storage_condition": "Hot, insulated boxes",
 "location": "Demo Restaurant ABC, Demo Street",
 "pickup_deadline": "2026-12-19T20:00:00+05:00"}
```
Response `201`
```json
{"id": 1, "restaurant_id": 2, "food_name": "Biryani", "food_category": "cooked_meal",
 "quantity": 30.0, "unit": "boxes", "description": "Fresh chicken biryani",
 "prepared_at": "2026-12-19T07:00:00Z", "storage_condition": "Hot, insulated boxes",
 "location": "Demo Restaurant ABC, Demo Street", "pickup_deadline": "2026-12-19T15:00:00Z",
 "status": "Available", "created_at": "2026-12-19T08:00:00Z", "updated_at": "2026-12-19T08:00:00Z"}
```

### Example: matches `GET /donations/1/matches`
```json
[{"ngo_id": 5, "organization_name": "Demo NGO A", "score": 87.5, "distance_km": 2.4,
  "distance_is_demo": true,
  "reasons": ["Accepts cooked_meal", "Capacity 50 >= 30 boxes",
              "Distance 2.4 km (demo value)", "Can collect before the deadline"]}]
```

### Example: analyze `POST /donations/analyze`
Request `{"text": "30 boxes of chicken biryani"}`. Response when the AI is unavailable:
```json
{"food_name": null, "food_category": null, "quantity": null, "unit": null,
 "description": null, "prepared_at": null, "storage_condition": null, "location": null,
 "pickup_deadline": null,
 "missing_fields": ["food_name","food_category","quantity","unit","storage_condition","location","pickup_deadline"],
 "uncertain_fields": [], "ai_available": false,
 "message": "AI helper unavailable. Please fill the form manually."}
```

### Example: requests and status updates
```json
POST /donation-requests          {"donation_id": 1, "ngo_id": 5, "requested_quantity": 30}
PATCH /donation-requests/1/status {"status": "Accepted", "actor_role": "restaurant"}
PATCH /donations/1/status         {"status": "Ready for Pickup", "actor_role": "restaurant"}
```

### Example: admin summary
```json
{"total_donations": 4, "donations_by_status": {"Available": 1, "Distributed": 1, "...": 0},
 "total_requests": 4, "requests_by_status": {"Pending": 2, "Accepted": 2, "...": 0},
 "completed_handovers": 1, "total_offers": 1, "total_offer_orders": 1, "is_demo_data": true}
```

## Status rules
`admin` may do any valid transition below. Invalid transition = 400 (lists allowed next states). Wrong role = 403.

### Donation
| From | To | Who |
|---|---|---|
| Available | Requested | system (first Pending request) |
| Requested | Available | system (last Pending request rejected/cancelled) |
| Requested | Accepted | system (restaurant accepts exactly one request) |
| Accepted | Ready for Pickup | restaurant |
| Ready for Pickup | Picked Up | ngo |
| Picked Up | Distributed | ngo |
| Available / Requested / Accepted / Ready for Pickup | Cancelled | restaurant (Pending requests become Cancelled) |
| Available / Requested | Expired | system (pickup_deadline passed; checked lazily) |
| Available / Requested | Rejected | admin only |

`PATCH /donations/{id}/status` refuses Requested and Accepted (400: use the donation-requests endpoints).

### Donation request
| From | To | Who | Side effects |
|---|---|---|---|
| Pending | Accepted | restaurant | Donation -> Accepted; other Pending -> Rejected (one transaction); 409 if another NGO is already confirmed |
| Pending | Rejected | restaurant | donation back to Available if no Pending/Accepted left |
| Pending | Cancelled | ngo | same fallback |

### Offer order (P1)
| From | To | Who |
|---|---|---|
| Reserved | Confirmed / Rejected | restaurant |
| Reserved | Cancelled | buyer |
| Confirmed | Ready for Pickup | restaurant |
| Ready for Pickup | Completed | restaurant |
| Confirmed, Ready for Pickup | Cancelled | restaurant |
| Reserved | Expired | system (offer pickup_deadline passed) |

## AI and matching plug-ins
- `app/services/ai_client.py` tries `from app.services.ai_analyzer import analyze_listing` (Member 2).
  If the file is missing or fails, the manual fallback is returned. It never invents values.
- `app/services/matching.py` is a placeholder `rank_ngos()` (Member 4 can replace the file).
  Weights: distance 40%, capacity fit 25%, category preference 20%, availability 15% (demo defaults, not policy).
  If coordinates are missing, a fictional distance is used and `distance_is_demo` is `true`.

## Known limits
- No login: `actor_role` in the body is trusted (MVP). Anyone can send any role.
- Payments, GPS, native apps, identity verification and any "food is safe" decision are out of scope.
- Capacity is compared to quantity as plain numbers (units are not converted).
- Expiry is lazy: it runs on GET/PATCH/POST calls, not in a background job.
- An Accepted request stays Accepted if its donation is later cancelled (only Pending requests are cancelled).
- Matching distances are straight-line (haversine) or fictional demo values.
- SQLite only; no migrations (delete `foodbridge.db` after a model change).
