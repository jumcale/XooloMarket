from fastapi import APIRouter

from app.api.v1 import admin, auth, engagement, listings, trade, transport, uploads

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
# engagement before listings: POST /listings/ai-text must not be shadowed by /listings/{id} routes
api_router.include_router(engagement.router)
api_router.include_router(listings.router)
api_router.include_router(uploads.router)
api_router.include_router(trade.router)
api_router.include_router(transport.router)
api_router.include_router(admin.router)
