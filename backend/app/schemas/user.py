import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.models.enums import Lang, Role
from app.schemas.common import Phone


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


class MeUpdate(BaseModel):
    """Fields people may change about themselves. Email, role and verification are not here."""

    model_config = ConfigDict(extra="forbid")

    full_name: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
        | None
    ) = None
    preferred_lang: Lang | None = None
    phone: Phone | None = None  # null removes it
