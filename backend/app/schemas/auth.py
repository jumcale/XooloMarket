from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.core.security import MIN_PASSWORD_LENGTH
from app.models.enums import Lang
from app.schemas.user import MeOut

# A deliberately loose shape check; deliverability is out of scope for v1 (no email verification).
Email = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
]
# Upper bound stops multi-megabyte "passwords" from tying up argon2.
Password = Annotated[str, StringConstraints(max_length=128)]


class RegisterIn(BaseModel):
    email: Email
    password: Annotated[str, StringConstraints(min_length=MIN_PASSWORD_LENGTH, max_length=128)]
    full_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
    ]
    preferred_lang: Lang = Lang.so


class LoginIn(BaseModel):
    email: Email
    password: Password


class TokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 - OAuth2 scheme name
    expires_in: int = Field(description="Access-token lifetime in seconds")
    user: MeOut
