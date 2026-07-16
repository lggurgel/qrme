"""QR decoding pipeline: pure functions, no Django model imports.

Two-stage detection (spec §5): pyzbar first — fast, handles multiple codes
per image; OpenCV's QRCodeDetector as fallback on pages where zbar found
nothing, since its different algorithm catches low-contrast or skewed codes
zbar sometimes misses. Restricted to QR symbols so 1-D barcodes (ITF, EAN…)
are ignored.
"""

from collections.abc import Iterator
from io import BytesIO

import cv2
import numpy as np
import pymupdf
from PIL import Image, ImageOps
from pyzbar.pyzbar import ZBarSymbol
from pyzbar.pyzbar import decode as zbar_decode

PDF_RENDER_DPI = 200


def pdf_pages_to_images(data: bytes, max_pages: int) -> Iterator[tuple[int, Image.Image]]:
    zoom = PDF_RENDER_DPI / 72
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        for index in range(min(doc.page_count, max_pages)):
            # Grayscale is enough for QR detection and a third of the memory.
            pix = doc[index].get_pixmap(
                matrix=pymupdf.Matrix(zoom, zoom), colorspace=pymupdf.csGRAY
            )
            yield index + 1, Image.frombytes("L", (pix.width, pix.height), pix.samples)


def load_image(data: bytes) -> Image.Image:
    img = Image.open(BytesIO(data))
    return ImageOps.exif_transpose(img)


def _sanitize(payload: str) -> str:
    # Binary QR payloads (e.g. CNH-e) can contain NUL, which PostgreSQL rejects
    # in text and jsonb columns. Map it to the same replacement character that
    # errors="replace" already produces for invalid UTF-8.
    return payload.replace("\x00", "\ufffd")


def decode_qr_codes(img: Image.Image) -> list[str]:
    results = zbar_decode(img, symbols=[ZBarSymbol.QRCODE])
    payloads = [_sanitize(r.data.decode("utf-8", errors="replace")) for r in results if r.data]
    if payloads:
        return payloads
    array = np.asarray(img.convert("L"))
    ok, decoded, _, _ = cv2.QRCodeDetector().detectAndDecodeMulti(array)
    if ok:
        return [_sanitize(text) for text in decoded if text]
    return []


def extract_payloads(data: bytes, file_type: str, max_pages: int) -> list[tuple[int, str]]:
    """Return [(page_number, payload)], deduped keeping the first occurrence."""
    if file_type == "pdf":
        pages = pdf_pages_to_images(data, max_pages)
    else:
        pages = iter([(1, load_image(data))])
    seen: set[str] = set()
    found: list[tuple[int, str]] = []
    for page_number, img in pages:
        for payload in decode_qr_codes(img):
            if payload not in seen:
                seen.add(payload)
                found.append((page_number, payload))
    return found
