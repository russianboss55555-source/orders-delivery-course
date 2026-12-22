import asyncio
import os
import socket
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from redis.exceptions import ResponseError

from .common import GROUP, LOG, STREAM, TRANSIENT_ERRORS, database, event_store
from .common import initialize_database, ready

ROLE = os.environ.get("APP_ROLE", "orders")
CONSUMER = socket.gethostname()


class NewOrder(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    external_ref: str = Field(min_length=1, max_length=64)
    destination: str = Field(min_length=3, max_length=180)
    item_count: int = Field(ge=1, le=1000, strict=True)


class DeliveryUpdate(BaseModel):
    status: str


def send_orders():
    with database() as conn, event_store() as redis:
        due = conn.execute("""
            SELECT id FROM orders o
            WHERE next_dispatch_at <= now()
              AND NOT EXISTS (SELECT 1 FROM deliveries d WHERE d.order_id = o.id)
            ORDER BY next_dispatch_at, id LIMIT 20
            FOR UPDATE OF o SKIP LOCKED
        """).fetchall()
        for order in due:
            redis.xadd(STREAM, {"order_id": str(order["id"])})
            conn.execute("""
                UPDATE orders SET next_dispatch_at = now() + interval '10 seconds'
                WHERE id = %s
            """, (order["id"],))


def receive_orders():
    with event_store() as redis:
        try:
            redis.xgroup_create(STREAM, GROUP, id="0-0", mkstream=True)
        except ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

        claimed = redis.xautoclaim(STREAM, GROUP, CONSUMER, 10000, count=10)[1]
        fresh = redis.xreadgroup(GROUP, CONSUMER, {STREAM: ">"}, count=10, block=600)
        messages = claimed + [message for _, batch in fresh for message in batch]
        for message_id, payload in messages:
            with database() as conn:
                conn.execute("""
                    INSERT INTO deliveries (order_id, status)
                    SELECT id, 'assigned' FROM orders WHERE id = %s
                    ON CONFLICT (order_id) DO NOTHING
                """, (UUID(payload["order_id"]),))
            redis.xack(STREAM, GROUP, message_id)
            redis.xdel(STREAM, message_id)


async def work():
    operation = send_orders if ROLE == "orders" else receive_orders
    initialized = False
    while True:
        try:
            if not initialized:
                await asyncio.to_thread(initialize_database)
                initialized = True
            await asyncio.to_thread(operation)
        except TRANSIENT_ERRORS as exc:
            LOG.warning("%s dependency unavailable (%s)", ROLE, type(exc).__name__)
        await asyncio.sleep(0.6)


@asynccontextmanager
async def lifespan(_app):
    background = asyncio.create_task(work())
    try:
        yield
    finally:
        background.cancel()
        await asyncio.gather(background, return_exceptions=True)


app = FastAPI(title=f"Order delivery demo ({ROLE})", lifespan=lifespan)


@app.get("/live")
def live():
    return {"service": ROLE}


@app.get("/health")
def health():
    try:
        ready()
    except TRANSIENT_ERRORS as exc:
        raise HTTPException(503, "Dependencies unavailable") from exc
    return {"service": ROLE, "ready": True}


if ROLE == "orders":
    @app.post("/orders", status_code=201)
    def create_order(order: NewOrder, response: Response):
        with database() as conn:
            result = conn.execute("""
                INSERT INTO orders (id, external_ref, destination, item_count)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (external_ref) DO NOTHING
                RETURNING id, external_ref, destination, item_count
            """, (uuid4(), order.external_ref, order.destination, order.item_count)).fetchone()
            if result is None:
                result = conn.execute("""
                    SELECT id, external_ref, destination, item_count
                    FROM orders WHERE external_ref = %s
                """, (order.external_ref,)).fetchone()
                if (result["destination"], result["item_count"]) != (order.destination, order.item_count):
                    raise HTTPException(409, "Order reference already uses different data")
                response.status_code = 200
        return result


    @app.get("/orders")
    def list_orders():
        with database() as conn:
            return conn.execute("""
                SELECT o.id, o.external_ref, o.destination, o.item_count,
                       o.created_at, coalesce(d.status, 'new') AS status
                FROM orders o LEFT JOIN deliveries d ON d.order_id = o.id
                ORDER BY o.created_at DESC, o.id DESC LIMIT 100
            """).fetchall()

    @app.get("/orders/{order_id}")
    def get_order(order_id: UUID):
        with database() as conn:
            result = conn.execute("""
                SELECT o.id, o.external_ref, o.destination, o.item_count,
                       coalesce(d.status, 'new') AS status
                FROM orders o LEFT JOIN deliveries d ON d.order_id = o.id
                WHERE o.id = %s
            """, (order_id,)).fetchone()
        if result is None:
            raise HTTPException(404, "Order not found")
        return result


if ROLE == "delivery":
    @app.patch("/deliveries/{order_id}")
    def update_delivery(order_id: UUID, update: DeliveryUpdate):
        previous = {"in_transit": "assigned", "delivered": "in_transit"}
        if update.status not in previous:
            raise HTTPException(422, "Unsupported delivery status")
        with database() as conn:
            current = conn.execute("""
                SELECT status FROM deliveries WHERE order_id = %s FOR UPDATE
            """, (order_id,)).fetchone()
            if current is None:
                raise HTTPException(404, "Delivery not assigned")
            if current["status"] not in (previous[update.status], update.status):
                raise HTTPException(409, "Invalid status transition")
            if current["status"] != update.status:
                conn.execute("""
                    UPDATE deliveries SET status = %s, updated_at = now() WHERE order_id = %s
                """, (update.status, order_id))
        return {"order_id": order_id, "status": update.status}
