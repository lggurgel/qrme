"""User-safe error vocabulary.

Every error body served by the API is built from this fixed enum of pt-BR
strings — raw exception text, stack traces, and file paths must never reach
a response (spec §6.5).
"""

from django.http import JsonResponse
from rest_framework.exceptions import APIException, Throttled
from rest_framework.views import exception_handler as drf_exception_handler

MESSAGES = {
    "missing_file": "Envie um arquivo no campo 'file'.",
    "empty_file": "O arquivo está vazio.",
    "file_too_large": "Arquivo muito grande (máx. {mb} MB).",
    "unsupported_file_type": "Envie um PDF, JPG ou PNG.",
    "corrupted_file": "Não conseguimos ler o arquivo. Ele pode estar corrompido.",
    "pdf_password_protected": "PDF protegido por senha não é aceito.",
    "pdf_too_many_pages": "PDF com páginas demais (máx. {pages}).",
    "image_too_large": "Imagem grande demais para processar.",
    "no_qr_found": "Não encontramos nenhum QR code no arquivo.",
    "processing_failed": "Algo deu errado ao processar o arquivo. Tente novamente.",
    "not_found": "Não encontramos esse trabalho. Ele pode ter expirado.",
    "rate_limited": "Muitos envios em pouco tempo. Aguarde um minuto e tente de novo.",
    "invalid_request": "Requisição inválida.",
    "internal_error": "Erro interno. Tente novamente em instantes.",
}


def message_for(code: str, **fmt) -> str:
    return MESSAGES[code].format(**fmt)


class ApiError(APIException):
    """An error from the fixed vocabulary above, safe to serialize as-is."""

    def __init__(self, code: str, status_code: int = 400, **fmt):
        self.code = code
        self.status_code = status_code
        super().__init__(message_for(code, **fmt))


def api_exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    if response is None:
        # Non-API exception: let Django's 500 path (our handler500) deal with it.
        return None
    if isinstance(exc, ApiError):
        payload = {"error": exc.code, "message": str(exc.detail)}
    elif isinstance(exc, Throttled):
        payload = {"error": "rate_limited", "message": MESSAGES["rate_limited"]}
    elif response.status_code == 404:
        payload = {"error": "not_found", "message": MESSAGES["not_found"]}
    else:
        payload = {"error": "invalid_request", "message": MESSAGES["invalid_request"]}
    response.data = payload
    return response


def server_error(request, *args, **kwargs):
    return JsonResponse(
        {"error": "internal_error", "message": MESSAGES["internal_error"]}, status=500
    )
