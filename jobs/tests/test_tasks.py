from datetime import timedelta

import pytest
from django.utils import timezone

from jobs import stats
from jobs.models import DailyStat, Job
from jobs.tasks import flush_stats, process_upload, purge_expired

from .conftest import PIX_PAYLOAD

pytestmark = pytest.mark.django_db


def make_job(content: bytes | None, file_type: str = "image", **overrides) -> Job:
    return Job.objects.create(
        original_name="boleto.png",
        file_type=file_type,
        expires_at=overrides.pop("expires_at", timezone.now() + timedelta(hours=1)),
        upload_data=content,
        **overrides,
    )


def test_process_upload_success(single_qr_png):
    job = make_job(single_qr_png)
    process_upload(str(job.id))
    job.refresh_from_db()
    assert job.status == Job.Status.DONE
    assert job.completed_at is not None
    assert [(r.page_number, r.payload) for r in job.results.all()] == [(1, PIX_PAYLOAD)]
    assert job.upload_data is None, "upload bytes must be cleared after processing"
    deltas = stats.pending_deltas()
    assert deltas["files_processed"] == 1
    assert deltas["qr_codes_found"] == 1


def test_process_upload_binary_payload_with_nul(binary_qr_png):
    # Regression: CNH-e QR codes carry binary blobs whose NUL bytes Postgres
    # rejects in text columns; they must be sanitized before insert.
    job = make_job(binary_qr_png)
    process_upload(str(job.id))
    job.refresh_from_db()
    assert job.status == Job.Status.DONE
    payload = job.results.get().payload
    assert "\x00" not in payload
    assert "\ufffd" in payload


def test_process_upload_no_qr(no_qr_pdf):
    job = make_job(no_qr_pdf, file_type="pdf")
    process_upload(str(job.id))
    job.refresh_from_db()
    assert job.status == Job.Status.ERROR
    assert job.error_message == "Não encontramos nenhum QR code no arquivo."
    assert job.upload_data is None
    assert stats.pending_deltas()["files_failed"] == 1


def test_process_upload_missing_upload_data():
    job = make_job(None)
    process_upload(str(job.id))
    job.refresh_from_db()
    assert job.status == Job.Status.ERROR
    assert job.error_message == "Algo deu errado ao processar o arquivo. Tente novamente."


def test_process_upload_is_idempotent_after_done(single_qr_png):
    job = make_job(single_qr_png)
    process_upload(str(job.id))
    process_upload(str(job.id))  # acks_late redelivery must not duplicate results
    job.refresh_from_db()
    assert job.results.count() == 1
    assert stats.pending_deltas()["files_processed"] == 1


def test_flush_stats_moves_deltas_to_daily_stat():
    stats.incr(files=3, qr=5, failed=1)
    flush_stats()
    row = DailyStat.objects.get(date=timezone.localdate())
    assert (row.files_processed, row.qr_codes_found, row.files_failed) == (3, 5, 1)
    assert stats.pending_deltas() == {
        "files_processed": 0,
        "qr_codes_found": 0,
        "files_failed": 0,
    }
    # totals combine durable rows with live deltas
    stats.incr(files=2)
    totals = stats.totals()
    assert totals["files_processed"] == 5
    assert totals["qr_codes_found"] == 5


def test_purge_expired_deletes_payloads(single_qr_png):
    expired = make_job(single_qr_png, expires_at=timezone.now() - timedelta(minutes=1))
    process_upload(str(expired.id))
    fresh = make_job(single_qr_png)
    process_upload(str(fresh.id))

    purge_expired()

    assert not Job.objects.filter(pk=expired.pk).exists()
    assert Job.objects.filter(pk=fresh.pk).exists()
    assert fresh.results.count() == 1
