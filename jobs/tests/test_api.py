import uuid

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from .conftest import PIX_PAYLOAD, PIX_PAYLOAD_2, blank_pdf

pytestmark = pytest.mark.django_db


@pytest.fixture
def client():
    return APIClient()


def upload(client, content: bytes, name: str = "boleto.pdf", **extra):
    file = SimpleUploadedFile(name, content)
    return client.post("/api/jobs/", {"file": file}, **extra)


def test_missing_file(client):
    response = client.post("/api/jobs/", {})
    assert response.status_code == 400
    assert response.json()["error"] == "missing_file"


def test_extension_does_not_fool_type_sniffing(client):
    response = upload(client, b"apenas texto disfarcado", name="finge-ser.pdf")
    assert response.status_code == 400
    assert response.json()["error"] == "unsupported_file_type"


def test_oversized_file(client, settings):
    blob = b"\0" * (settings.MAX_UPLOAD_MB * 1024 * 1024 + 1)
    response = upload(client, blob)
    assert response.status_code == 400
    assert response.json()["error"] == "file_too_large"


def test_empty_file(client):
    response = upload(client, b"")
    assert response.status_code == 400
    # Django's multipart parser drops zero-byte uploads, so this surfaces as missing_file.
    assert response.json()["error"] in ("empty_file", "missing_file")


def test_password_protected_pdf(client, password_pdf):
    response = upload(client, password_pdf)
    assert response.status_code == 400
    assert response.json()["error"] == "pdf_password_protected"


def test_corrupted_pdf(client, corrupted_pdf):
    response = upload(client, corrupted_pdf)
    assert response.status_code == 400
    assert response.json()["error"] == "corrupted_file"


def test_pdf_over_page_cap(client, settings):
    response = upload(client, blank_pdf(pages=settings.MAX_PDF_PAGES + 1))
    assert response.status_code == 400
    assert response.json()["error"] == "pdf_too_many_pages"


def test_upload_and_poll_happy_path(client, single_qr_png):
    response = upload(client, single_qr_png, name="boleto.png")
    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "pending"
    assert body["poll_url"] == f"/api/jobs/{body['job_id']}/"

    # Celery runs eagerly in tests, so the job is already finished.
    poll = client.get(body["poll_url"])
    assert poll.status_code == 200
    result = poll.json()
    assert result["status"] == "done"
    (entry,) = result["results"]
    assert entry["page"] == 1
    assert entry["payload"] == PIX_PAYLOAD
    assert entry["kind"] == "pix"
    assert entry["fields"]["payee"] == "Fulano de Tal"
    assert entry["fields"]["amount"] == "10.00"


def test_multi_page_results(client, multi_qr_pdf):
    body = upload(client, multi_qr_pdf).json()
    poll = client.get(body["poll_url"]).json()
    assert poll["status"] == "done"
    assert [(r["page"], r["payload"]) for r in poll["results"]] == [
        (1, PIX_PAYLOAD),
        (2, PIX_PAYLOAD_2),
    ]
    assert all(r["kind"] == "pix" for r in poll["results"])


def test_no_qr_yields_user_safe_error(client, no_qr_pdf):
    body = upload(client, no_qr_pdf).json()
    poll = client.get(body["poll_url"]).json()
    assert poll["status"] == "error"
    assert poll["message"] == "Não encontramos nenhum QR code no arquivo."


def test_unknown_job_is_404(client):
    response = client.get(f"/api/jobs/{uuid.uuid4()}/")
    assert response.status_code == 404
    assert response.json()["error"] == "not_found"


def test_upload_rate_limit(client, single_qr_png, monkeypatch):
    from jobs.throttles import UploadRateThrottle

    monkeypatch.setattr(UploadRateThrottle, "rate", "2/min", raising=False)
    ip = {"REMOTE_ADDR": "10.99.99.99"}
    assert upload(client, single_qr_png, name="a.png", **ip).status_code == 202
    assert upload(client, single_qr_png, name="b.png", **ip).status_code == 202
    throttled = upload(client, single_qr_png, name="c.png", **ip)
    assert throttled.status_code == 429
    assert throttled.json()["error"] == "rate_limited"


def test_stats_endpoint_shape(client):
    response = client.get("/api/stats/")
    assert response.status_code == 200
    assert set(response.json()) == {"files_processed", "qr_codes_found", "online_now"}


def test_presence_heartbeat(client):
    response = client.post("/api/presence/", {"session_id": str(uuid.uuid4())}, format="json")
    assert response.status_code == 204
    assert client.get("/api/stats/").json()["online_now"] == 1


def test_presence_rejects_garbage(client):
    response = client.post("/api/presence/", {"session_id": "x"}, format="json")
    assert response.status_code == 400
