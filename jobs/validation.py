"""Upload validation by content, never by extension or client Content-Type.

Runs in the view before a job is created and again inside the worker task
(defense in depth — the task never trusts what already passed the view).
"""

from io import BytesIO

import magic
import pymupdf
from django.conf import settings
from PIL import Image

from .errors import ApiError

MIME_TO_TYPE = {
    "application/pdf": "pdf",
    "image/jpeg": "image",
    "image/png": "image",
}

# Decompression-bomb guard: reject before Pillow ever decodes pixel data.
MAX_IMAGE_PIXELS = 36_000_000  # ~6000x6000
MAX_IMAGE_SIDE = 12_000
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS


def validate_bytes(data: bytes) -> tuple[str, int | None]:
    """Return (file_type, page_count) or raise ApiError with a user-safe code."""
    if not data:
        raise ApiError("empty_file")
    if len(data) > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise ApiError("file_too_large", mb=settings.MAX_UPLOAD_MB)
    mime = magic.from_buffer(data[:4096], mime=True)
    file_type = MIME_TO_TYPE.get(mime)
    if file_type is None:
        raise ApiError("unsupported_file_type")
    if file_type == "pdf":
        return "pdf", _check_pdf(data)
    _check_image(data)
    return "image", None


def _check_pdf(data: bytes) -> int:
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception:
        raise ApiError("corrupted_file") from None
    with doc:
        if doc.needs_pass or doc.is_encrypted:
            raise ApiError("pdf_password_protected")
        if doc.page_count == 0:
            raise ApiError("corrupted_file")
        if doc.page_count > settings.MAX_PDF_PAGES:
            raise ApiError("pdf_too_many_pages", pages=settings.MAX_PDF_PAGES)
        return doc.page_count


def _check_image(data: bytes) -> None:
    try:
        with Image.open(BytesIO(data)) as img:
            width, height = img.size  # header-only read, no pixel decode yet
    except Image.DecompressionBombError:
        raise ApiError("image_too_large") from None
    except Exception:
        raise ApiError("corrupted_file") from None
    if width * height > MAX_IMAGE_PIXELS or max(width, height) > MAX_IMAGE_SIDE:
        raise ApiError("image_too_large")
