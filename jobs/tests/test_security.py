"""Regression tests: no stack traces, file paths, or exception text in responses."""

import uuid

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db

LEAK_MARKERS = ["Traceback", "/app/", ".py", "Exception", "pymupdf", "psycopg"]


def assert_no_leaks(response):
    body = response.content.decode("utf-8", errors="replace")
    for marker in LEAK_MARKERS:
        assert marker not in body, f"response leaked {marker!r}: {body[:200]}"


def test_validation_error_is_clean():
    response = APIClient().post(
        "/api/jobs/", {"file": SimpleUploadedFile("x.pdf", b"nao sou um pdf")}
    )
    assert response.status_code == 400
    assert_no_leaks(response)


def test_corrupted_pdf_error_is_clean(corrupted_pdf):
    response = APIClient().post("/api/jobs/", {"file": SimpleUploadedFile("x.pdf", corrupted_pdf)})
    assert response.status_code == 400
    assert_no_leaks(response)


def test_404_is_clean():
    response = APIClient().get(f"/api/jobs/{uuid.uuid4()}/")
    assert response.status_code == 404
    assert_no_leaks(response)


def test_huge_content_length_rejected_before_body_is_read(rf, settings):
    from jobs.middleware import MaxBodySizeMiddleware

    middleware = MaxBodySizeMiddleware(lambda request: pytest.fail("body should not be read"))
    request = rf.post("/api/jobs/")
    request.META["CONTENT_LENGTH"] = str(1024 * 1024 * 1024)  # 1 GB
    response = middleware(request)
    assert response.status_code == 413
    assert_no_leaks(response)


def test_unhandled_exception_returns_safe_500(monkeypatch, single_qr_png):
    import jobs.views

    def boom(data):
        raise RuntimeError("segredo interno em /app/jobs/views.py")

    monkeypatch.setattr(jobs.views, "validate_bytes", boom)
    client = Client(raise_request_exception=False)
    response = client.post("/api/jobs/", {"file": SimpleUploadedFile("x.png", single_qr_png)})
    assert response.status_code == 500
    assert response.json() == {
        "error": "internal_error",
        "message": "Erro interno. Tente novamente em instantes.",
    }
    assert "segredo" not in response.content.decode()
