"""Image uploads (SPEC §6): magic-byte check, size limit, re-encode, EXIF/GPS strip, resize, thumb.

Every image is decoded and re-encoded as WebP from its pixels, so no metadata from the original
file (EXIF, GPS, XMP, ICC comments, trailing data) survives (CLAUDE.md rule 5).
"""

import asyncio
import io
import uuid
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.errors import AppError
from app.core.ratelimit import UPLOAD_LIMIT, enforce
from app.integrations.storage import full_name, get_storage, image_urls, thumb_name
from app.models import User

MAX_UPLOAD_BYTES = 8 * 1024 * 1024
IMAGE_FORMATS = ("JPEG", "PNG", "WEBP")
MAX_SIDE = 1600
THUMB_SIDE = 400
MAX_PHOTOS_PER_LISTING = 8
# Reject decompression bombs: a tiny file that expands to gigabytes of pixels.
MAX_PIXELS = 40_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS


@dataclass(frozen=True)
class StoredImage:
    storage_key: str
    url: str
    thumb_url: str
    width: int
    height: int


def sniff_format(head: bytes) -> str | None:
    """Identify JPEG, PNG or WebP from the first bytes. Filename and Content-Type are ignored."""
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


def _reencode(data: bytes, max_side: int) -> tuple[bytes, int, int]:
    # Only the decoders we need: Pillow supports dozens of formats, each one attack surface.
    with Image.open(io.BytesIO(data), formats=IMAGE_FORMATS) as src:
        src.load()
        img = ImageOps.exif_transpose(src)  # apply camera rotation before the EXIF is dropped
        img = img.convert("RGBA" if img.mode in ("RGBA", "LA", "P") else "RGB")
        img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        img.save(out, "WEBP", quality=82, method=4)  # no exif= / icc_profile= / xmp= passed
        return out.getvalue(), img.width, img.height


def process_image(data: bytes) -> tuple[tuple[bytes, int, int], tuple[bytes, int, int]]:
    if len(data) > MAX_UPLOAD_BYTES:
        raise AppError("file_too_large", "Images must be 8 MB or smaller", 413)
    if sniff_format(data[:16]) is None:
        raise AppError("unsupported_image_type", "Upload a JPEG, PNG or WebP image", 415)
    try:
        full = _reencode(data, MAX_SIDE)
        thumb = _reencode(full[0], THUMB_SIDE)
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise AppError("image_too_large", "Image dimensions are too large", 413) from exc
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as exc:
        raise AppError("invalid_image", "The image could not be read", 422) from exc
    return full, thumb


async def store_image(actor: User, data: bytes) -> StoredImage:
    """Process and store one image under the uploader's prefix (PLAN D5)."""
    enforce(UPLOAD_LIMIT, "upload", str(actor.id))
    full, thumb = await asyncio.to_thread(process_image, data)
    key = f"uploads/{actor.id}/{uuid.uuid4().hex}"
    storage = get_storage()
    await storage.put(full_name(key), full[0], "image/webp")
    await storage.put(thumb_name(key), thumb[0], "image/webp")
    url, thumb_url = image_urls(key)
    return StoredImage(key, url, thumb_url, full[1], full[2])


def owns_upload(actor: User, storage_key: str) -> bool:
    """An uploaded key may only be attached to a listing by the user who uploaded it."""
    prefix = f"uploads/{actor.id}/"
    rest = storage_key.removeprefix(prefix)
    return storage_key.startswith(prefix) and len(rest) == 32 and rest.isalnum()


async def image_size(storage_key: str) -> tuple[int, int] | None:
    data = await get_storage().get(full_name(storage_key))
    if data is None:
        return None
    with Image.open(io.BytesIO(data), formats=IMAGE_FORMATS) as img:
        return img.width, img.height
