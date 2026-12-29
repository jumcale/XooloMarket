import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import Lang, Role


class MeOut(BaseModel):
    """The signed-in user's own account. Never returned for other users."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    role: Role
    preferred_lang: Lang
    phone: str | None
    phone_verified: bool
    identity_verified: bool
    business_verified: bool
    created_at: datetime
