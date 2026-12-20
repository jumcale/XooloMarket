"""SPEC §3 end to end over HTTP: register, login, me, refresh rotation and reuse, logout, CSRF,
rate limits, and disabled accounts."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import func, select, update

from app.core.db import get_sessionmaker
from app.core.security import create_access_token
from app.models import RefreshToken, User

pytestmark = pytest.mark.usefixtures("clean_db")

CSRF = {"X-Requested-With": "xoolomarket"}
PASSWORD = "correct-horse-battery"


async def register(
    client: httpx.AsyncClient, email: str = "faadumo@example.test", **extra: str
) -> httpx.Response:
    body = {"email": email, "password": PASSWORD, "full_name": "Faadumo Cali", **extra}
    return await client.post("/api/v1/auth/register", json=body)


def use_refresh_cookie(client: httpx.AsyncClient, token: str | None) -> None:
    """Replace the client's refresh cookie (simulates a replayed/stolen token). http.cookiejar
    files dotless hosts like `testserver` under `testserver.local`."""
    client.cookies.clear()
    client.cookies.set("xm_refresh", token or "", domain="testserver.local", path="/api/v1/auth")


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def set_user(email: str, **values: object) -> None:
    async with get_sessionmaker()() as db:
        await db.execute(update(User).where(User.email == email).values(**values))
        await db.commit()


async def token_rows(email: str) -> list[RefreshToken]:
    async with get_sessionmaker()() as db:
        user_id = await db.scalar(select(User.id).where(User.email == email))
        return list(await db.scalars(select(RefreshToken).where(RefreshToken.user_id == user_id)))


# --- register ---------------------------------------------------------------------------------


async def test_register_returns_token_and_sets_refresh_cookie(client: httpx.AsyncClient) -> None:
    resp = await register(client, email="  New.Person@Example.TEST ", preferred_lang="en")
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 15 * 60
    assert body["user"]["email"] == "new.person@example.test"
    assert body["user"]["role"] == "user"
    assert body["user"]["preferred_lang"] == "en"
    assert "password_hash" not in body["user"]

    cookie = resp.headers["set-cookie"].lower()
    assert "xm_refresh=" in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "path=/api/v1/auth" in cookie

    me = await client.get("/api/v1/auth/me", headers=bearer(body["access_token"]))
    assert me.status_code == 200
    assert me.json()["email"] == "new.person@example.test"


async def test_register_cannot_choose_role(client: httpx.AsyncClient) -> None:
    resp = await register(client, role="admin")  # extra field is ignored
    assert resp.status_code == 201
    assert resp.json()["user"]["role"] == "user"


async def test_register_duplicate_email_is_409(client: httpx.AsyncClient) -> None:
    assert (await register(client)).status_code == 201
    dup = await register(client, email="FAADUMO@example.test")
    assert dup.status_code == 409
    assert dup.json()["code"] == "email_taken"


@pytest.mark.parametrize(
    "body",
    [
        {"email": "a@example.test", "password": "short", "full_name": "A"},
        {"email": "not-an-email", "password": PASSWORD, "full_name": "A"},
        {"email": "a@example.test", "password": PASSWORD, "full_name": "   "},
        {"email": "a@example.test", "password": PASSWORD, "full_name": "A", "preferred_lang": "fr"},
        {"email": "a@example.test", "password": "x" * 129, "full_name": "A"},
    ],
)
async def test_register_validation(client: httpx.AsyncClient, body: dict[str, str]) -> None:
    resp = await client.post("/api/v1/auth/register", json=body)
    assert resp.status_code == 422
    assert resp.json()["code"] == "validation_error"
    assert PASSWORD not in resp.text


async def test_password_is_stored_hashed_with_argon2id(client: httpx.AsyncClient) -> None:
    await register(client)
    async with get_sessionmaker()() as db:
        stored = await db.scalar(select(User.password_hash))
    assert stored is not None and stored.startswith("$argon2id$")
    assert PASSWORD not in stored


# --- login ------------------------------------------------------------------------------------


async def test_login_success(client: httpx.AsyncClient) -> None:
    await register(client)
    resp = await client.post(
        "/api/v1/auth/login", json={"email": "Faadumo@Example.test", "password": PASSWORD}
    )
    assert resp.status_code == 200
    assert resp.json()["user"]["email"] == "faadumo@example.test"
    assert "xm_refresh=" in resp.headers["set-cookie"]


@pytest.mark.parametrize(
    ("email", "password"),
    [("faadumo@example.test", "wrong-password!"), ("nobody@example.test", PASSWORD)],
)
async def test_login_failure_is_generic(
    client: httpx.AsyncClient, email: str, password: str
) -> None:
    await register(client)
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 401
    assert resp.json()["code"] == "invalid_credentials"


@pytest.mark.parametrize(
    "change",
    [{"is_active": False}, {"deleted_at": datetime(2026, 1, 1, tzinfo=UTC)}],
    ids=["inactive", "deleted"],
)
async def test_disabled_accounts_cannot_log_in_or_use_tokens(
    client: httpx.AsyncClient, change: dict[str, object]
) -> None:
    token = (await register(client)).json()["access_token"]
    await set_user("faadumo@example.test", **change)

    login = await client.post(
        "/api/v1/auth/login", json={"email": "faadumo@example.test", "password": PASSWORD}
    )
    assert login.status_code == 401
    assert login.json()["code"] == "invalid_credentials"  # same answer as a wrong password

    me = await client.get("/api/v1/auth/me", headers=bearer(token))
    assert me.status_code == 401

    refresh = await client.post("/api/v1/auth/refresh", headers=CSRF)
    assert refresh.status_code == 401
    assert all(row.revoked_at is not None for row in await token_rows("faadumo@example.test"))


# --- access tokens ----------------------------------------------------------------------------


async def test_me_requires_a_token(client: httpx.AsyncClient) -> None:
    resp = await client.get("/api/v1/auth/me")
    assert resp.status_code == 401
    assert resp.json()["code"] == "not_authenticated"
    assert resp.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("token", ["garbage", "a.b.c", ""])
async def test_me_rejects_malformed_tokens(client: httpx.AsyncClient, token: str) -> None:
    resp = await client.get("/api/v1/auth/me", headers=bearer(token))
    assert resp.status_code == 401


async def test_me_rejects_expired_token(client: httpx.AsyncClient) -> None:
    await register(client)
    async with get_sessionmaker()() as db:
        user_id = await db.scalar(select(User.id))
    assert user_id is not None
    stale = create_access_token(user_id, now=datetime.now(UTC) - timedelta(minutes=16))
    resp = await client.get("/api/v1/auth/me", headers=bearer(stale.token))
    assert resp.status_code == 401
    assert resp.json()["code"] == "invalid_token"


async def test_me_rejects_token_signed_with_another_secret(client: httpx.AsyncClient) -> None:
    import jwt

    await register(client)
    async with get_sessionmaker()() as db:
        user_id = await db.scalar(select(User.id))
    now = int(datetime.now(UTC).timestamp())
    forged = jwt.encode(
        {"sub": str(user_id), "typ": "access", "iat": now, "exp": now + 600},
        "attacker-secret-attacker-secret-attacker",
        algorithm="HS256",
    )
    resp = await client.get("/api/v1/auth/me", headers=bearer(forged))
    assert resp.status_code == 401


# --- refresh ----------------------------------------------------------------------------------


async def test_refresh_rotates_the_token(client: httpx.AsyncClient) -> None:
    await register(client)
    old_cookie = client.cookies.get("xm_refresh")

    resp = await client.post("/api/v1/auth/refresh", headers=CSRF)
    assert resp.status_code == 200, resp.text
    new_cookie = client.cookies.get("xm_refresh")
    assert new_cookie and new_cookie != old_cookie

    rows = await token_rows("faadumo@example.test")
    assert len(rows) == 2
    old = next(r for r in rows if r.revoked_at is not None)
    new = next(r for r in rows if r.revoked_at is None)
    assert old.replaced_by == new.id
    assert old.family_id == new.family_id

    me = await client.get("/api/v1/auth/me", headers=bearer(resp.json()["access_token"]))
    assert me.status_code == 200


async def age_revocations(seconds: int) -> None:
    """Pretend every revocation happened `seconds` ago (past the concurrent-refresh grace)."""
    async with get_sessionmaker()() as db:
        await db.execute(
            update(RefreshToken)
            .where(RefreshToken.revoked_at.is_not(None))
            .values(revoked_at=datetime.now(UTC) - timedelta(seconds=seconds))
        )
        await db.commit()


async def test_concurrent_refresh_within_grace_does_not_log_out(
    client: httpx.AsyncClient,
) -> None:
    """Two tabs refresh at once with the same cookie: the loser gets 401 refresh_superseded, and
    nothing is revoked, so retrying with the shared, updated cookie works."""
    await register(client)
    shared = client.cookies.get("xm_refresh")
    assert (await client.post("/api/v1/auth/refresh", headers=CSRF)).status_code == 200
    winner = client.cookies.get("xm_refresh")

    use_refresh_cookie(client, shared)
    loser = await client.post("/api/v1/auth/refresh", headers=CSRF)
    assert loser.status_code == 401
    assert loser.json()["code"] == "refresh_superseded"
    assert "access_token" not in loser.json()

    use_refresh_cookie(client, winner)
    assert (await client.post("/api/v1/auth/refresh", headers=CSRF)).status_code == 200


async def test_reusing_a_rotated_token_revokes_the_whole_family(
    client: httpx.AsyncClient,
) -> None:
    await register(client)
    stolen = client.cookies.get("xm_refresh")
    assert (await client.post("/api/v1/auth/refresh", headers=CSRF)).status_code == 200
    current = client.cookies.get("xm_refresh")
    await age_revocations(31)

    # An attacker replays the old (already rotated) token.
    use_refresh_cookie(client, stolen)
    replay = await client.post("/api/v1/auth/refresh", headers=CSRF)
    assert replay.status_code == 401
    assert replay.json()["code"] == "refresh_reused"
    assert "xm_refresh=" in replay.headers["set-cookie"]  # told to clear it

    # The legitimate user's newer token is now dead too.
    use_refresh_cookie(client, current)
    after = await client.post("/api/v1/auth/refresh", headers=CSRF)
    assert after.status_code == 401
    assert all(r.revoked_at is not None for r in await token_rows("faadumo@example.test"))


async def test_reuse_only_revokes_that_family(client: httpx.AsyncClient) -> None:
    """A second device's login starts its own family, which survives a replay on the first."""
    await register(client)
    first_device = client.cookies.get("xm_refresh")
    await client.post("/api/v1/auth/refresh", headers=CSRF)
    await age_revocations(31)

    second = httpx.AsyncClient(transport=client._transport, base_url="https://testserver")
    async with second:
        login = await second.post(
            "/api/v1/auth/login", json={"email": "faadumo@example.test", "password": PASSWORD}
        )
        assert login.status_code == 200

        use_refresh_cookie(client, first_device)
        assert (await client.post("/api/v1/auth/refresh", headers=CSRF)).status_code == 401

        assert (await second.post("/api/v1/auth/refresh", headers=CSRF)).status_code == 200


async def test_refresh_requires_csrf_header(client: httpx.AsyncClient) -> None:
    await register(client)
    for headers in ({}, {"X-Requested-With": "XMLHttpRequest"}):
        resp = await client.post("/api/v1/auth/refresh", headers=headers)
        assert resp.status_code == 403
        assert resp.json()["code"] == "csrf_failed"
    # The token was not consumed by the rejected attempts.
    assert (await client.post("/api/v1/auth/refresh", headers=CSRF)).status_code == 200


async def test_refresh_without_cookie_is_401(client: httpx.AsyncClient) -> None:
    resp = await client.post("/api/v1/auth/refresh", headers=CSRF)
    assert resp.status_code == 401
    assert resp.json()["code"] == "refresh_invalid"


async def test_expired_refresh_token_is_rejected(client: httpx.AsyncClient) -> None:
    await register(client)
    async with get_sessionmaker()() as db:
        await db.execute(
            update(RefreshToken).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
        await db.commit()
    resp = await client.post("/api/v1/auth/refresh", headers=CSRF)
    assert resp.status_code == 401
    assert resp.json()["code"] == "refresh_invalid"


# --- logout -----------------------------------------------------------------------------------


async def test_logout_revokes_and_clears_cookie(client: httpx.AsyncClient) -> None:
    await register(client)
    token = client.cookies.get("xm_refresh")

    resp = await client.post("/api/v1/auth/logout", headers=CSRF)
    assert resp.status_code == 204
    assert "xm_refresh=" in resp.headers["set-cookie"]
    assert all(r.revoked_at is not None for r in await token_rows("faadumo@example.test"))

    use_refresh_cookie(client, token)
    assert (await client.post("/api/v1/auth/refresh", headers=CSRF)).status_code == 401


async def test_logout_requires_csrf_header(client: httpx.AsyncClient) -> None:
    await register(client)
    resp = await client.post("/api/v1/auth/logout")
    assert resp.status_code == 403
    assert all(r.revoked_at is None for r in await token_rows("faadumo@example.test"))


async def test_logout_without_cookie_is_harmless(client: httpx.AsyncClient) -> None:
    assert (await client.post("/api/v1/auth/logout", headers=CSRF)).status_code == 204


# --- rate limits ------------------------------------------------------------------------------


async def test_login_is_limited_per_ip_and_email(client: httpx.AsyncClient) -> None:
    await register(client)
    wrong = {"email": "faadumo@example.test", "password": "wrong-password!"}
    for _ in range(5):
        assert (await client.post("/api/v1/auth/login", json=wrong)).status_code == 401

    limited = await client.post("/api/v1/auth/login", json=wrong)
    assert limited.status_code == 429
    assert limited.json()["code"] == "rate_limited"

    # Even the right password is refused until the window passes...
    right = {"email": "FAADUMO@example.test", "password": PASSWORD}
    assert (await client.post("/api/v1/auth/login", json=right)).status_code == 429

    # ...but another email from the same IP is unaffected.
    other = {"email": "someone@example.test", "password": "whatever-password"}
    assert (await client.post("/api/v1/auth/login", json=other)).status_code == 401


async def test_register_is_limited_per_ip(client: httpx.AsyncClient) -> None:
    for i in range(10):
        resp = await register(client, email=f"user{i}@example.test")
        assert resp.status_code == 201
    limited = await register(client, email="user10@example.test")
    assert limited.status_code == 429
    async with get_sessionmaker()() as db:
        assert await db.scalar(select(func.count()).select_from(User)) == 10
