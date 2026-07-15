"""UI copy for both languages, keyed by the two-letter code the view picks.

The server chooses the language (cookie first, Accept-Language otherwise) and
renders the page fully translated — no flash of the wrong language, no client
detection. Each language's `js` sub-dict is embedded in the page via
`json_script` for the strings the frontend builds at runtime.

`js.errors` maps the API's machine-readable error codes (jobs.errors.MESSAGES
keys) to display strings: the API itself stays pt-BR-only, and the frontend
translates by code. For pt the API vocabulary is reused verbatim.
"""

from .errors import MESSAGES

COPY = {
    "pt": {
        "lang": "pt-BR",
        "title": "qrme — leia QR codes de PDFs e imagens",
        "description": (
            "Envie um PDF ou imagem e copie o conteúdo de cada QR code. "
            "Sem cadastro — o arquivo é apagado logo após a leitura."
        ),
        "tagline": "> arquivo entra, código sai",
        "dz_aria": "Enviar PDF ou imagem com QR code",
        "dz_title": "arraste o pdf ou a imagem aqui",
        "dz_or": "ou",
        "dz_browse": "escolha um arquivo",
        "dz_hint": "pdf · jpg · png — máx. 15 mb",
        "dz_paste": "ou cole um print direto aqui (ctrl+v)",
        "connecting": "> conectando…",
        "fineprint": "seu arquivo é apagado do servidor logo após a leitura ·",
        "source": "código aberto",
        "js": {
            "locale": "pt-BR",
            "scanning": "escaneando {name}…",
            "scanning_shared": "lendo arquivo compartilhado…",
            "upload_failed": "Falha no envio. Tente novamente.",
            "job_missing": "Não encontramos esse trabalho.",
            "job_failed": "Não foi possível processar o arquivo.",
            "still_processing": "Ainda processando… aguarde alguns segundos e recarregue a página.",
            "found_one": "1 código encontrado",
            "found_many": "{n} códigos encontrados",
            "copy_hint": " — toque em copiar e cole onde precisar.",
            "page": "página {n}",
            "copy": "copiar",
            "copied": "copiado ✓",
            "copy_failed": "erro :(",
            "again": "escanear outro arquivo",
            "stats_files": "arquivos escaneados",
            "stats_qr": "qr codes decodificados",
            "one_online": "pessoa on-line agora",
            "many_online": "pessoas on-line agora",
            "stats_offline": "> contadores indisponíveis no momento",
            "errors": MESSAGES,
        },
    },
    "en": {
        "lang": "en",
        "title": "qrme — read QR codes from PDFs and images",
        "description": (
            "Upload a PDF or image and copy what's inside every QR code. "
            "No sign-up — files are deleted right after scanning."
        ),
        "tagline": "> file in, code out",
        "dz_aria": "Upload a PDF or image containing a QR code",
        "dz_title": "drag your pdf or image here",
        "dz_or": "or",
        "dz_browse": "browse for a file",
        "dz_hint": "pdf · jpg · png — max 15 mb",
        "dz_paste": "or paste a screenshot right here (ctrl+v)",
        "connecting": "> connecting…",
        "fineprint": "your file is deleted from the server right after scanning ·",
        "source": "open source",
        "js": {
            "locale": "en",
            "scanning": "scanning {name}…",
            "scanning_shared": "reading the shared file…",
            "upload_failed": "Upload failed. Please try again.",
            "job_missing": "We couldn't find that job.",
            "job_failed": "We couldn't process the file.",
            "still_processing": "Still processing… wait a few seconds and reload the page.",
            "found_one": "1 code found",
            "found_many": "{n} codes found",
            "copy_hint": " — tap copy and paste it anywhere.",
            "page": "page {n}",
            "copy": "copy",
            "copied": "copied ✓",
            "copy_failed": "error :(",
            "again": "scan another file",
            "stats_files": "files scanned",
            "stats_qr": "qr codes decoded",
            "one_online": "person online now",
            "many_online": "people online now",
            "stats_offline": "> counters unavailable right now",
            "errors": {
                "missing_file": "Send a file in the 'file' field.",
                "empty_file": "The file is empty.",
                "file_too_large": "File too large (max {mb} MB).",
                "unsupported_file_type": "Please send a PDF, JPG or PNG.",
                "corrupted_file": "We couldn't read the file. It may be corrupted.",
                "pdf_password_protected": "Password-protected PDFs are not accepted.",
                "pdf_too_many_pages": "PDF has too many pages (max {pages}).",
                "image_too_large": "Image too large to process.",
                "no_qr_found": "No QR code found in the file.",
                "processing_failed": (
                    "Something went wrong while processing the file. Please try again."
                ),
                "not_found": "We couldn't find that job. It may have expired.",
                "rate_limited": "Too many uploads in a short time. Wait a minute and try again.",
                "invalid_request": "Invalid request.",
                "internal_error": "Internal error. Please try again shortly.",
            },
        },
    },
}
