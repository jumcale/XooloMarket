import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.cli import CliError, create_admin
from app.core.security import verify_password
from tests.factories import make_user


async def test_create_admin(db: AsyncSession) -> None:
    user = await create_admin(db, "  Boss@Example.TEST ", "The Boss", "a-long-password")
    assert user.role == "admin"
    assert user.email == "boss@example.test"
    assert user.password_hash != "a-long-password"
    assert verify_password(user.password_hash, "a-long-password")
    assert not verify_password(user.password_hash, "wrong-password")


async def test_create_admin_refuses_existing_email(db: AsyncSession) -> None:
    await make_user(db, email="taken@example.test")
    with pytest.raises(CliError, match="already exists"):
        await create_admin(db, "taken@example.test", "Someone", "a-long-password")


@pytest.mark.parametrize(
    ("email", "name", "password", "message"),
    [
        ("a@example.test", "A", "short", "at least 10"),
        ("not-an-email", "A", "a-long-password", "invalid email"),
        ("a@example.test", "  ", "a-long-password", "name is required"),
    ],
)
async def test_create_admin_validates_input(
    db: AsyncSession, email: str, name: str, password: str, message: str
) -> None:
    with pytest.raises(CliError, match=message):
        await create_admin(db, email, name, password)
