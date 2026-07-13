"""Live counters and presence, backed by Redis; durable totals in DailyStat.

Counters are written as deltas (stats:delta:*) and periodically flushed into
the DailyStat table by a beat task, so totals survive a Redis restart while
the UI still updates instantly.

Presence is a single sorted set: score = last-heartbeat unix time. Counting
"online now" is ZREMRANGEBYSCORE + ZCARD on one key — no keyspace scans.
"""

import time

import redis
from django.conf import settings
from django.db.models import F, Sum
from django.utils import timezone

DELTA_KEYS = {
    "files_processed": "stats:delta:files",
    "qr_codes_found": "stats:delta:qr",
    "files_failed": "stats:delta:failed",
}
PRESENCE_KEY = "presence"
PRESENCE_WINDOW_SECONDS = 30

_client = None


def client() -> redis.Redis:
    global _client
    if _client is None:
        _client = redis.Redis.from_url(settings.STATS_REDIS_URL, decode_responses=True)
    return _client


def incr(files: int = 0, qr: int = 0, failed: int = 0) -> None:
    values = {"files_processed": files, "qr_codes_found": qr, "files_failed": failed}
    pipe = client().pipeline()
    for field, amount in values.items():
        if amount:
            pipe.incrby(DELTA_KEYS[field], amount)
    pipe.execute()


def pending_deltas() -> dict:
    raw = client().mget(DELTA_KEYS.values())
    return {field: int(value or 0) for field, value in zip(DELTA_KEYS, raw, strict=True)}


def flush_to_daily_stat() -> dict:
    from .models import DailyStat

    deltas = {field: int(client().getdel(key) or 0) for field, key in DELTA_KEYS.items()}
    if any(deltas.values()):
        DailyStat.objects.get_or_create(date=timezone.localdate())
        DailyStat.objects.filter(date=timezone.localdate()).update(
            **{field: F(field) + amount for field, amount in deltas.items() if amount}
        )
    return deltas


def heartbeat(session_id: str) -> None:
    now = time.time()
    pipe = client().pipeline()
    pipe.zadd(PRESENCE_KEY, {session_id: now})
    pipe.zremrangebyscore(PRESENCE_KEY, "-inf", now - PRESENCE_WINDOW_SECONDS)
    pipe.expire(PRESENCE_KEY, PRESENCE_WINDOW_SECONDS * 10)
    pipe.execute()


def online_now() -> int:
    now = time.time()
    pipe = client().pipeline()
    pipe.zremrangebyscore(PRESENCE_KEY, "-inf", now - PRESENCE_WINDOW_SECONDS)
    pipe.zcard(PRESENCE_KEY)
    return int(pipe.execute()[-1])


def totals() -> dict:
    from .models import DailyStat

    durable = DailyStat.objects.aggregate(
        files_processed=Sum("files_processed"),
        qr_codes_found=Sum("qr_codes_found"),
    )
    deltas = pending_deltas()
    return {
        "files_processed": (durable["files_processed"] or 0) + deltas["files_processed"],
        "qr_codes_found": (durable["qr_codes_found"] or 0) + deltas["qr_codes_found"],
        "online_now": online_now(),
    }
