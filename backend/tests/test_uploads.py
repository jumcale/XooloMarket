"""SPEC §6 uploads: magic bytes, 8 MB cap, EXIF/GPS stripped by re-encoding, 1600/400 px."""

import io

import httpx
import pytest
from PIL import Image

from app.core.config import get_settings
from app.integrations.storage import LocalStorage
from app.services.uploads import owns_upload, sniff_format
from tests import api_helpers as h

pytestmark = pytest.mark.usefixtures("clean_db")

URL = "/api/v1/uploads/images"
GPS_IFD = 0x8825


def jpeg_with_gps(size: tuple[int, int] = (3000, 2000)) -> bytes:
    img = Image.new("RGB", size, (120, 90, 40))
    exif = Image.Exif()
    exif[0x010F] = "Phone Maker"  # Make
    exif[0x0110] = "Model X"  # Model
    exif[0x0132] = "2026:12:20 10:00:00"  # DateTime
    gps = exif.get_ifd(GPS_IFD)
    gps[1] = "N"
    gps[2] = (9.0, 33.0, 36.0)  # Hargeisa-ish latitude
    gps[3] = "E"
    gps[4] = (44.0, 3.0, 54.0)
    out = io.BytesIO()
    img.save(out, "JPEG", exif=exif, quality=90)
    data = out.getvalue()
    with Image.open(io.BytesIO(data)) as check:  # sanity: the fixture really carries GPS
        assert check.getexif().get_ifd(GPS_IFD)
    return data


def files(data: bytes, name: str = "photo.jpg", ctype: str = "image/jpeg") -> dict[str, object]:
    return {"file": (name, data, ctype)}


async def test_upload_strips_exif_and_gps_and_resizes(
    client: httpx.AsyncClient, media_storage: LocalStorage
) -> None:
    user = await h.member()
    resp = await client.post(URL, files=files(jpeg_with_gps()), headers=user.headers)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["storage_key"].startswith(f"uploads/{user.id}/")
    assert (body["width"], body["height"]) == (1600, 1067)
    assert body["url"].endswith(".webp") and body["thumb_url"].endswith("_thumb.webp")

    for name, max_side in ((f"{body['storage_key']}.webp", 1600),
                           (f"{body['storage_key']}_thumb.webp", 400)):  # fmt: skip
        stored = await media_storage.get(name)
        assert stored is not None
        with Image.open(io.BytesIO(stored)) as img:
            assert img.format == "WEBP"
            assert max(img.size) <= max_side
            exif = img.getexif()
            assert len(exif) == 0
            assert not exif.get_ifd(GPS_IFD)
            assert "exif" not in img.info and "xmp" not in img.info
        assert b"Phone Maker" not in stored and b"Model X" not in stored


async def test_exif_orientation_is_applied_before_stripping(client: httpx.AsyncClient) -> None:
    img = Image.new("RGB", (400, 200), (0, 0, 0))
    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 90° on display
    out = io.BytesIO()
    img.save(out, "JPEG", exif=exif)
    resp = await client.post(URL, files=files(out.getvalue()), headers=(await h.member()).headers)
    assert resp.status_code == 201
    assert (resp.json()["width"], resp.json()["height"]) == (200, 400)


@pytest.mark.parametrize(("fmt", "ctype"), [("PNG", "image/png"), ("WEBP", "image/webp")])
async def test_png_and_webp_are_accepted(client: httpx.AsyncClient, fmt: str, ctype: str) -> None:
    out = io.BytesIO()
    Image.new("RGBA", (50, 40), (10, 200, 10, 128)).save(out, fmt)
    resp = await client.post(URL, files=files(out.getvalue(), "x", ctype),
                             headers=(await h.member()).headers)  # fmt: skip
    assert resp.status_code == 201
    assert (resp.json()["width"], resp.json()["height"]) == (50, 40)


async def test_wrong_magic_bytes_rejected_whatever_the_filename(client: httpx.AsyncClient) -> None:
    user = await h.member()
    fake = b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>"
    resp = await client.post(URL, files=files(fake, "cat.jpg", "image/jpeg"), headers=user.headers)
    assert (resp.status_code, h.code(resp)) == (415, "unsupported_image_type")
    gif = b"GIF89a" + b"\x00" * 50
    resp = await client.post(URL, files=files(gif, "a.gif", "image/gif"), headers=user.headers)
    assert resp.status_code == 415


async def test_corrupt_image_with_valid_magic_rejected(client: httpx.AsyncClient) -> None:
    resp = await client.post(URL, files=files(b"\xff\xd8\xff" + b"garbage" * 20),
                             headers=(await h.member()).headers)  # fmt: skip
    assert (resp.status_code, h.code(resp)) == (422, "invalid_image")


async def test_over_8mb_rejected(client: httpx.AsyncClient) -> None:
    big = b"\xff\xd8\xff" + b"\x00" * (8 * 1024 * 1024)
    resp = await client.post(URL, files=files(big), headers=(await h.member()).headers)
    assert (resp.status_code, h.code(resp)) == (413, "file_too_large")


async def test_guest_cannot_upload(client: httpx.AsyncClient) -> None:
    resp = await client.post(URL, files=files(jpeg_with_gps((10, 10))))
    assert resp.status_code == 401


async def test_sniffing_and_ownership_helpers() -> None:
    assert sniff_format(b"\x89PNG\r\n\x1a\n....") == "png"
    assert sniff_format(b"RIFF\x00\x00\x00\x00WEBPVP8 ") == "webp"
    assert sniff_format(b"\xff\xd8\xff\xe0") == "jpeg"
    assert sniff_format(b"%PDF-1.7") is None

    class U:
        id = "abc"

    assert owns_upload(U(), "uploads/abc/" + "a" * 32)  # type: ignore[arg-type]
    assert not owns_upload(U(), "uploads/xyz/" + "a" * 32)  # type: ignore[arg-type]
    assert not owns_upload(U(), "uploads/abc/../xyz/" + "a" * 20)  # type: ignore[arg-type]
    assert not owns_upload(U(), "seed/camel-1")  # type: ignore[arg-type]


async def test_uploaded_image_is_served_as_webp(
    client: httpx.AsyncClient,
    app: object,
    media_storage: LocalStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resp = await client.post(URL, files=files(jpeg_with_gps((40, 30))),
                             headers=(await h.member()).headers)  # fmt: skip
    from app.main import create_app

    monkeypatch.setattr(get_settings(), "media_root", str(media_storage.root))
    fresh = create_app()  # mounts /media at the test's storage folder
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=fresh),
                                 base_url="https://testserver") as c:  # fmt: skip
        served = await c.get(resp.json()["thumb_url"])
    assert served.status_code == 200
    assert served.headers["content-type"] == "image/webp"
