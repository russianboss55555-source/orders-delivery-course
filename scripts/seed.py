"""Populate a private, empty demo with three orders in different states."""
from smoke import expect, request, wait_for
from uuid import uuid4

base = "http://127.0.0.1:8080/api"
wait_for(base, "/health/delivery", lambda r: r["ready"])
prefix = uuid4().hex[:4].upper()
for number, quantity, address, steps in [
    (28, 1, "Москва, Тестовый пр., 7", 2),
    (29, 2, "Химки, Учебная ул., 11", 1),
    (30, 5, "Мытищи, Примерный пер., 4", 0),
]:
    data = {"external_ref":f"МГ-{prefix}-{number}", "destination":address, "item_count":quantity}
    order = expect(base, "/orders", 201, "POST", data)
    order_id = order["id"]
    wait_for(base, "/orders/"+order_id, lambda r: r["status"] == "assigned")
    for status in ("in_transit", "delivered")[:steps]:
        expect(base, "/deliveries/"+order_id, 200, "PATCH", {"status":status})
    print(order["external_ref"], expect(base, "/orders/"+order_id, 200)["status"])
