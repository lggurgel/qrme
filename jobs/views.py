from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.db import connections
from django.http import HttpResponseRedirect, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET
from rest_framework import status
from rest_framework.exceptions import Throttled
from rest_framework.response import Response
from rest_framework.views import APIView

from . import stats
from .errors import ApiError
from .i18n import COPY
from .models import Job
from .tasks import process_upload
from .throttles import UploadRateThrottle
from .validation import validate_bytes


def index(request):
    # Saved choice wins; otherwise the browser's preferred language decides
    # (pt-anything → pt-BR, the rest of the world → en).
    lang = request.COOKIES.get("lang")
    if lang not in COPY:
        accept = request.headers.get("Accept-Language", "")
        lang = "pt" if accept.strip().lower().startswith("pt") else "en"
    t = COPY[lang]
    js = {
        **t["js"],
        "limits": {"mb": settings.MAX_UPLOAD_MB, "pages": settings.MAX_PDF_PAGES},
    }
    return render(request, "index.html", {"lang": lang, "t": t, "js": js})


def _create_job(upload) -> Job:
    if upload is None:
        raise ApiError("missing_file")
    if upload.size > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise ApiError("file_too_large", mb=settings.MAX_UPLOAD_MB)
    data = upload.read()
    file_type, page_count = validate_bytes(data)
    job = Job.objects.create(
        original_name=Path(upload.name or "arquivo").name[:255],
        file_type=file_type,
        page_count=page_count,
        expires_at=timezone.now() + timedelta(seconds=settings.RESULT_TTL_SECONDS),
        upload_data=data,
    )
    process_upload.delay(str(job.id))
    return job


def _see_other(url: str) -> HttpResponseRedirect:
    response = HttpResponseRedirect(url)
    response.status_code = 303  # POST → GET
    return response


class JobCreateView(APIView):
    throttle_classes = [UploadRateThrottle]

    def post(self, request):
        job = _create_job(request.FILES.get("file"))
        return Response(
            {"job_id": str(job.id), "status": job.status, "poll_url": f"/api/jobs/{job.id}/"},
            status=status.HTTP_202_ACCEPTED,
        )


class ShareView(APIView):
    """Web Share Target endpoint (root_static/manifest.webmanifest).

    The OS posts the shared file here as a plain form submission with the page
    as the response context, so outcomes are redirects the frontend understands
    (`/?job=<id>` to resume polling, `/?share_error=<code>` to localize), never
    JSON.
    """

    throttle_classes = [UploadRateThrottle]

    def post(self, request):
        try:
            job = _create_job(request.FILES.get("file"))
        except ApiError as exc:
            return _see_other(f"/?share_error={exc.code}")
        return _see_other(f"/?job={job.id}")

    def handle_exception(self, exc):
        if isinstance(exc, Throttled):
            return _see_other("/?share_error=rate_limited")
        return super().handle_exception(exc)


class JobDetailView(APIView):
    def get(self, request, pk):
        try:
            job = Job.objects.get(pk=pk)
        except Job.DoesNotExist:
            raise ApiError("not_found", status_code=404) from None
        if job.status == Job.Status.DONE:
            return Response(
                {
                    "status": job.status,
                    "results": [
                        {
                            "page": r.page_number,
                            "payload": r.payload,
                            "kind": r.kind,
                            "fields": r.fields,
                        }
                        for r in job.results.all()
                    ],
                }
            )
        if job.status == Job.Status.ERROR:
            return Response(
                {"status": job.status, "error": job.error_code, "message": job.error_message}
            )
        return Response({"status": job.status})


class StatsView(APIView):
    def get(self, request):
        return Response(stats.totals())


class PresenceView(APIView):
    def post(self, request):
        session_id = request.data.get("session_id", "")
        if not isinstance(session_id, str) or not (8 <= len(session_id) <= 64):
            raise ApiError("invalid_request")
        stats.heartbeat(session_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


@require_GET
def healthz(request):
    failing = []
    try:
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        failing.append("db")
    try:
        stats.client().ping()
    except Exception:
        failing.append("redis")
    return JsonResponse(
        {"status": "ok" if not failing else "degraded", "failing": failing},
        status=200 if not failing else 503,
    )
