"""Web Share Target endpoint and PWA root files."""

import uuid

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from jobs.models import Job

pytestmark = pytest.mark.django_db


@pytest.fixture
def client():
    return APIClient()


def share(client, content: bytes, name: str = "shared.png"):
    return client.post("/share", {"file": SimpleUploadedFile(name, content)})


def test_share_creates_job_and_redirects(client, single_qr_png):
    response = share(client, single_qr_png)
    assert response.status_code == 303
    prefix = "/?job="
    assert response["Location"].startswith(prefix)
    job_id = uuid.UUID(response["Location"].removeprefix(prefix))
    assert Job.objects.filter(pk=job_id).exists()


def test_share_rejected_file_redirects_with_code(client, corrupted_pdf):
    response = share(client, corrupted_pdf, name="broken.pdf")
    assert response.status_code == 303
    assert response["Location"] == "/?share_error=corrupted_file"


def test_share_missing_file_redirects_with_code(client):
    response = client.post("/share", {})
    assert response.status_code == 303
    assert response["Location"] == "/?share_error=missing_file"


def test_share_requires_post(client):
    assert client.get("/share").status_code == 405


def test_manifest_served_at_root(client):
    response = client.get("/manifest.webmanifest")
    assert response.status_code == 200
    body = b"".join(response.streaming_content if response.streaming else [response.content])
    assert b'"share_target"' in body


def test_service_worker_served_at_root_scope(client):
    response = client.get("/sw.js")
    assert response.status_code == 200
    assert "javascript" in response.headers["Content-Type"]
