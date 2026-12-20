from fastapi import APIRouter

from app.api.v1 import auth, listings, trade, uploads

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(listings.router)
api_router.include_router(uploads.router)
api_router.include_router(trade.router)
