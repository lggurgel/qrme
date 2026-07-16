"""Synthetic fixtures only — no real bank data is ever committed (spec §11)."""

import io

import pymupdf
import pytest
import qrcode
from PIL import Image

PIX_PAYLOAD = (
    "00020126580014br.gov.bcb.pix0136123e4567-e12b-12d1-a456-426655440000"
    "520400005303986540510.005802BR5913Fulano de Tal6008BRASILIA62070503***63041D3D"
)
PIX_PAYLOAD_2 = (
    "00020126580014br.gov.bcb.pix0136aaaa1111-bb22-cc33-dd44-eeee55556666"
    "520400005303986540523.455802BR5910Loja do Ze6009SAO PAULO62070503***6304ABCD"
)


def qr_image(payload: str, box_size: int = 6) -> Image.Image:
    return qrcode.make(payload, box_size=box_size).convert("L")


def image_bytes(img: Image.Image, fmt: str = "PNG") -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, fmt)
    return buf.getvalue()


def pdf_with_qr(payloads_by_page: list[list[str]], **save_kwargs) -> bytes:
    doc = pymupdf.open()
    for payloads in payloads_by_page:
        page = doc.new_page(width=595, height=842)
        x = 60
        for payload in payloads:
            page.insert_image(
                pymupdf.Rect(x, 60, x + 200, 260), stream=image_bytes(qr_image(payload))
            )
            x += 230
    data = doc.tobytes(**save_kwargs)
    doc.close()
    return data


def blank_pdf(pages: int = 1) -> bytes:
    doc = pymupdf.open()
    for _ in range(pages):
        page = doc.new_page()
        page.insert_text((72, 72), "boleto sem qr code")
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture
def single_qr_png() -> bytes:
    return image_bytes(qr_image(PIX_PAYLOAD))


@pytest.fixture
def binary_qr_png() -> bytes:
    """QR with a binary payload containing NUL bytes, like a CNH-e's signed blob."""
    img = qrcode.make(b"CNH\x00\x01\xff-e\x00dados", box_size=6).convert("L")
    return image_bytes(img)


@pytest.fixture
def multi_qr_pdf() -> bytes:
    return pdf_with_qr([[PIX_PAYLOAD], [PIX_PAYLOAD_2]])


@pytest.fixture
def rotated_jpeg() -> bytes:
    img = qr_image(PIX_PAYLOAD).rotate(25, expand=True, fillcolor=255)
    return image_bytes(img, "JPEG")


@pytest.fixture
def low_dpi_png() -> bytes:
    return image_bytes(qr_image(PIX_PAYLOAD, box_size=2))


@pytest.fixture
def no_qr_pdf() -> bytes:
    return blank_pdf()


@pytest.fixture
def corrupted_pdf() -> bytes:
    return b"%PDF-1.4\nthis is not really a pdf body at all\n%%EOF"


@pytest.fixture
def password_pdf() -> bytes:
    return pdf_with_qr(
        [[PIX_PAYLOAD]],
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        user_pw="segredo",
        owner_pw="segredo",
    )


# ---------- environment isolation ----------


@pytest.fixture(autouse=True)
def _stats_redis(settings):
    """Point counters/presence at a scratch Redis DB and wipe it afterwards."""
    from jobs import stats

    settings.STATS_REDIS_URL = f"{settings.REDIS_URL}/3"
    stats._client = None
    yield
    stats.client().flushdb()
    stats._client = None


@pytest.fixture(autouse=True)
def _eager_celery():
    from config.celery import app

    previous = (app.conf.task_always_eager, app.conf.task_eager_propagates)
    app.conf.task_always_eager = True
    app.conf.task_eager_propagates = True
    yield
    app.conf.task_always_eager, app.conf.task_eager_propagates = previous


@pytest.fixture(autouse=True)
def _relaxed_throttle(monkeypatch):
    from jobs.throttles import UploadRateThrottle

    monkeypatch.setattr(UploadRateThrottle, "rate", "10000/min", raising=False)
