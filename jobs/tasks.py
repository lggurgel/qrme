import logging

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from . import stats
from .decoding import extract_payloads
from .errors import ApiError, message_for
from .inspect import inspect
from .models import Job, QRResult
from .validation import validate_bytes

logger = logging.getLogger(__name__)


@shared_task
def process_upload(job_id: str):
    try:
        job = Job.objects.get(pk=job_id)
    except Job.DoesNotExist:
        logger.warning("process_upload: job %s no longer exists", job_id)
        return
    if job.status in (Job.Status.DONE, Job.Status.ERROR):
        # acks_late can redeliver a finished task after a worker crash.
        return
    Job.objects.filter(pk=job.pk).update(status=Job.Status.PROCESSING)
    try:
        if not job.upload_data:
            raise FileNotFoundError(job_id)
        data = bytes(job.upload_data)
        file_type, page_count = validate_bytes(data)
        found = extract_payloads(data, file_type, settings.MAX_PDF_PAGES)
        if found:
            results = []
            for page, payload in found:
                kind, fields = inspect(payload)
                results.append(
                    QRResult(job=job, page_number=page, payload=payload, kind=kind, fields=fields)
                )
            QRResult.objects.bulk_create(results)
            Job.objects.filter(pk=job.pk).update(
                status=Job.Status.DONE,
                page_count=page_count,
                completed_at=timezone.now(),
            )
            stats.incr(files=1, qr=len(found))
        else:
            _fail(job, "no_qr_found")
    except ApiError as exc:
        _fail(job, exc.code)
    except FileNotFoundError:
        logger.warning("process_upload: upload bytes for job %s already gone", job_id)
        _fail(job, "processing_failed")
    except Exception:
        logger.exception("process_upload: unexpected failure for job %s", job_id)
        _fail(job, "processing_failed")
    finally:
        # The raw file must never outlive processing (spec §6.4).
        Job.objects.filter(pk=job.pk).update(upload_data=None)


def _fail(job: Job, code: str) -> None:
    fmt = {"mb": settings.MAX_UPLOAD_MB, "pages": settings.MAX_PDF_PAGES}
    Job.objects.filter(pk=job.pk).update(
        status=Job.Status.ERROR,
        error_code=code,
        error_message=message_for(code, **fmt),
        completed_at=timezone.now(),
    )
    stats.incr(failed=1)


@shared_task
def flush_stats():
    flushed = stats.flush_to_daily_stat()
    if any(flushed.values()):
        logger.info("flush_stats: %s", flushed)


@shared_task
def purge_expired():
    deleted, _ = Job.objects.filter(expires_at__lt=timezone.now()).delete()
    # Keep DailyStat rows forever (aggregates only, no content) but purge jobs:
    # QR payloads can carry sensitive data (payment codes, credentials) and
    # must not outlive the TTL.
    if deleted:
        logger.info("purge_expired: removed %d expired rows", deleted)
    return deleted
