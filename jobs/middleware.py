from django.conf import settings
from django.http import JsonResponse

from .errors import message_for


class MaxBodySizeMiddleware:
    """Reject oversized requests by Content-Length before the body is read.

    Locally nginx enforces this at the edge; on platforms that front the app
    with their own proxy (e.g. Railway) this is the only cap standing between
    a multi-gigabyte POST and the upload handlers.
    """

    # Multipart framing adds overhead beyond the file itself.
    SLACK_BYTES = 1024 * 1024

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            content_length = int(request.META.get("CONTENT_LENGTH") or 0)
        except (TypeError, ValueError):
            content_length = 0
        limit = settings.MAX_UPLOAD_MB * 1024 * 1024 + self.SLACK_BYTES
        if content_length > limit:
            return JsonResponse(
                {
                    "error": "file_too_large",
                    "message": message_for("file_too_large", mb=settings.MAX_UPLOAD_MB),
                },
                status=413,
            )
        return self.get_response(request)
