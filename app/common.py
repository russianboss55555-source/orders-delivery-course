import logging
import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from redis import Redis
from redis.exceptions import RedisError

STREAM = "order_events"
GROUP = "delivery"
LOG = logging.getLogger("uvicorn.error")


def database():
    return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row, connect_timeout=3)


def event_store():
    return Redis.from_url(
        os.environ["REDIS_URL"],
        decode_responses=True,
        socket_connect_timeout=3,
        socket_timeout=3,
    )


def initialize_database():
    with database() as conn:
        # Both API processes may start at the same time.
        conn.execute("SELECT pg_advisory_xact_lock(701442)")
        conn.execute(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))


def ready():
    with database() as conn:
        conn.execute("SELECT 1 FROM deliveries LIMIT 1")
    with event_store() as redis:
        redis.ping()


TRANSIENT_ERRORS = (psycopg.Error, RedisError, OSError)
