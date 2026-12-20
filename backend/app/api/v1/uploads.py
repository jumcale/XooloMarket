from fastapi import APIRouter, File, Request, UploadFile, status

from app.api.deps import CurrentUser
from app.core.errors import AppError
from app.schemas.listing import UploadOut
from app.services import uploads as svc

router = APIRouter(prefix="/uploads", tags=["uploads"])


@router.post("/images", status_code=status.HTTP_201_CREATED)
async def upload_image(request: Request, user: CurrentUser, file: UploadFile = File()) -> UploadOut:
    # Read one byte past the limit so an oversized file is detected without buffering all of it.
    data = await file.read(svc.MAX_UPLOAD_BYTES + 1)
    if len(data) > svc.MAX_UPLOAD_BYTES:
        raise AppError("file_too_large", "Images must be 8 MB or smaller", 413)
    stored = await svc.store_image(user, data)
    return UploadOut(**stored.__dict__)
