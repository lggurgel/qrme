# qrme — file in, code out

Upload a PDF or photo, get back the decoded content of every QR code in it, ready to copy. No signup, no camera gymnastics, and the file is deleted from the server right after decoding.

Results aren't just strings: payloads are classified and dissected — Pix codes show payee, amount and a tamper check (CRC); links show the real domain with http/shortener/lookalike warnings; Wi-Fi, contacts, 2FA secrets and more get typed fields.

**Why this exists:** when a QR code arrives inside a PDF or screenshot *on your phone*, you can't point the phone's camera at its own screen to scan it. qrme decodes it server-side and hands you the payload as text.

**Use it like an app:** qrme is a PWA — install it from the browser and, on Android, it registers in the system share sheet, so a PDF received in a messenger goes *Share → qrme → decoded*. On desktop you can paste a screenshot straight onto the page (Ctrl+V).

## Quickstart

Requirements: Docker + Docker Compose.

```sh
git clone <this-repo> && cd qrme
make up
open http://localhost:8080
```

`make up` copies `.env.example` to `.env` on first run, builds the image, applies migrations, and starts everything.

## Architecture

```
┌──────────────┐    1. POST /api/jobs (file)   ┌──────────────────┐
│   Browser    │ ────────────────────────────▶ │   Django + DRF   │
│ (mobile-first│ ◀──────────────────────────── │    (gunicorn)    │
│   retro UI)  │    2. 202 {job_id, poll_url}  └────────┬─────────┘
└──────────────┘    4. GET /api/jobs/{id}               │ 3. validate,
                       (poll with backoff)              │    store file,
                                                        │    enqueue
┌──────────────┐                               ┌────────▼─────────┐
│    Redis     │ ◀─ broker · cache · counters ─│  Celery workers  │
└──────┬───────┘                               │ pdf→img→QR scan  │
       │                                       └────────┬─────────┘
       │ periodic flush of counters                     │ 5. write result,
       │                                                │    delete upload
       └───────────────────┬────────────────────────────┘
                           ▼
                  ┌──────────────┐
                  │ Postgres 16  │
                  └──────────────┘
```

Locally, nginx fronts everything (static files + upload body-size limit at the edge); in production the platform proxy terminates TLS, WhiteNoise serves static files, and an app middleware enforces the body cap. Uploaded bytes are held in Postgres only between enqueue and decode (no shared filesystem needed) and cleared the moment processing ends. Decoding is two-stage for reliability — [pyzbar](https://github.com/NaturalHistoryMuseum/pyzbar) first (fast, multi-code), OpenCV's `QRCodeDetector` as fallback on pages where zbar finds nothing (catches low-contrast/skewed codes). PDFs are rasterized at ~200 DPI with PyMuPDF.

## API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/jobs/` | Upload a file (`multipart/form-data`, field `file`); returns `202` with `job_id` and `poll_url` |
| `GET` | `/api/jobs/{id}/` | Poll status: `pending` / `processing` / `done` / `error` |
| `GET` | `/api/stats/` | Public counters: files processed, QR codes found, people online |
| `POST` | `/api/presence/` | Anonymous presence heartbeat (`{"session_id": "<random>"}`) |
| `POST` | `/share` | Web Share Target (browser form POST); redirects to `/?job=…` or `/?share_error=<code>` |
| `GET` | `/healthz` | Liveness check (DB + Redis) |

```jsonc
// GET /api/jobs/{id}/ when done
{
  "status": "done",
  "results": [
    {
      "page": 1,
      "payload": "https://example.com/t/9f2c…",
      "kind": "url", // pix · url · wifi · contact · phone · email · geo · otp · text
      "fields": { "domain": "example.com", "https": true, "shortener": false, "punycode": false }
    }
  ]
}
```

## Configuration

All via environment (`.env`):

| Variable | Default | Meaning |
|---|---|---|
| `SECRET_KEY` | — | Django secret key |
| `DEBUG` | `false` | Never `true` in production |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated |
| `DATABASE_URL` | — | e.g. `postgres://qrme:qrme@db:5432/qrme` |
| `REDIS_URL` | `redis://redis:6379` | DB 0 = broker, 1 = cache, 2 = counters |
| `MAX_UPLOAD_MB` | `15` | Enforced at nginx **and** in the API |
| `MAX_PDF_PAGES` | `10` | PDFs with more pages are rejected |
| `RESULT_TTL_SECONDS` | `3600` | How long results stay queryable |
| `UPLOAD_RATE_PER_MIN` | `10` | Per-IP upload throttle |
| `WORKER_CONCURRENCY` | `4` | Celery prefork pool size |
| `WEB_CONCURRENCY` | `2` | gunicorn workers (image default CMD) |
| `SECURE_SSL_REDIRECT` | `false` | Enable behind TLS (production) |
| `SECURE_HSTS_SECONDS` | `0` | Enable (e.g. `31536000`) in production |

## Deployment

[DEPLOYMENT.md](DEPLOYMENT.md) walks through going live on Railway: managed Postgres + Redis plus three services (web/worker/beat) from this repo's Dockerfile, wired by the `railway.*.json` config files.

## Development

```sh
make up      # build + start everything
make test    # pytest inside the container
make lint    # ruff check + format check
make format  # apply formatting/fixes
make logs    # tail all services       (worker-logs for just celery)
make shell   # django shell
make flower  # celery monitoring UI on :5555
make clean   # stop and wipe volumes
```

Tests generate all QR/PDF fixtures synthetically (no real-world data in the repo) and cover the decode pipeline, upload validation edge cases, task behavior, and a security regression suite asserting error responses never leak paths or stack traces.

## Security & privacy notes

- Files are validated by **content sniffing** (magic bytes), never by extension; encrypted PDFs, page-count bombs, and decompression-bomb images are rejected before decoding.
- Decoding runs in Celery workers, not the web process — a hostile file can at worst crash a worker, which is restarted.
- The uploaded file is **deleted immediately** after processing (success or failure). Decoded payloads (which can carry sensitive data — payment codes, tickets, credentials) are purged hourly after `RESULT_TTL_SECONDS`.
- Only aggregate daily counters are kept long-term. Presence uses a random in-memory session ID — no cookies, no persistent identifiers.
- Error responses come from a fixed vocabulary of friendly strings (pt-BR at the API; the UI localizes by error code); exception detail goes to server logs only.

## Contributing

PRs welcome. Style is enforced by ruff (`make lint`); please add tests for behavior changes.

## License

[MIT](LICENSE)

## Roadmap

- WebSocket/SSE status push (replace polling)
- Batch upload (multiple files at once)
- Browser extension
- Prebuilt Docker image on Docker Hub
