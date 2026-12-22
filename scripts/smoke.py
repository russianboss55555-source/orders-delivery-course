"""HTTP checks through the gateway or against two local API processes."""
import argparse
import json
import time
import urllib.error
import urllib.request
from uuid import uuid4


def request(base, path, method="GET", payload=None):
    body = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(base + path, data=body, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as exc:
        return exc.code, json.load(exc)


def wait_for(base, path, condition, timeout=180):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            code, result = request(base, path)
            if code == 200 and condition(result):
                return result
        except (OSError, ValueError):
            pass
        time.sleep(0.6)
    raise RuntimeError(f"Timeout: {base}{path}")


def expect(base, path, expected, method="GET", payload=None):
    code, body = request(base, path, method, payload)
    if code != expected:
        raise AssertionError(f"{method} {path}: expected {expected}, got {code}: {body}")
    return body


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--gateway", default="http://127.0.0.1:8080")
    parser.add_argument("--orders")
    parser.add_argument("--delivery")
    args = parser.parse_args()
    if bool(args.orders) != bool(args.delivery):
        parser.error("--orders and --delivery must be supplied together")
    if args.orders:
        orders, delivery = args.orders, args.delivery
        health = "/health", "/health"
    else:
        orders = delivery = args.gateway + "/api"
        health = "/health/orders", "/health/delivery"

    wait_for(orders, health[0], lambda result: result.get("ready") is True)
    wait_for(delivery, health[1], lambda result: result.get("ready") is True)
    print("01  Dependencies ready: PostgreSQL and Redis")

    data = {"external_ref": f"COURSE-{uuid4().hex[:10]}",
            "destination": "Moscow, demo address", "item_count": 2}
    order = expect(orders, "/orders", 201, "POST", data)
    order_id = order["id"]
    print(f"02  POST /orders: 201, id={order_id}")

    duplicate = expect(orders, "/orders", 200, "POST", data)
    assert duplicate["id"] == order_id
    expect(orders, "/orders", 409, "POST", dict(data, item_count=3))
    print("03  Duplicate: 200 with same id. Conflicting data: 409")

    order_path = f"/orders/{order_id}"
    delivery_path = f"/deliveries/{order_id}"
    wait_for(orders, order_path, lambda result: result.get("status") == "assigned", timeout=90)
    print("04  Redis event processed: assigned")

    expect(delivery, delivery_path, 409, "PATCH", {"status": "delivered"})
    expect(delivery, delivery_path, 200, "PATCH", {"status": "in_transit"})
    assert expect(orders, order_path, 200)["status"] == "in_transit"
    expect(delivery, delivery_path, 200, "PATCH", {"status": "delivered"})
    expect(delivery, delivery_path, 200, "PATCH", {"status": "delivered"})
    assert expect(orders, order_path, 200)["status"] == "delivered"
    print("05  Invalid transition: 409. Valid transitions: in_transit -> delivered")

    expect(orders, f"/orders/{uuid4()}", 404)
    expect(orders, "/orders", 422, "POST", dict(data, item_count=0))
    print("06  Unknown order: 404. Invalid quantity: 422")


    rows = expect(orders, "/orders", 200)
    assert any(r["id"] == order_id and r["status"] == "delivered" for r in rows)
    print("07  Completed order is visible in the registry")
    expect(delivery, delivery_path, 409, "PATCH", {"status": "in_transit"})
    expect(delivery, delivery_path, 422, "PATCH", {"status": "lost"})
    expect(delivery, f"/deliveries/{uuid4()}", 404, "PATCH", {"status": "delivered"})
    print("08  Reverse transition: 409. Unknown status: 422. Missing delivery: 404")
    from concurrent.futures import ThreadPoolExecutor
    batch = dict(data, external_ref="RACE-" + uuid4().hex[:8])
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: request(orders, "/orders", "POST", batch), range(4)))
    assert sorted(code for code, _ in results) == [200, 200, 200, 201], results
    ids = {row["id"] for _, row in results}
    assert len(ids) == 1
    wait_for(orders, "/orders/" + ids.pop(), lambda r: r["status"] == "assigned")
    print("09  Four concurrent requests: one 201, three 200, one order ID")
    for value in (1001, -1, True, 2.5):
        expect(orders, "/orders", 422, "POST", dict(data, item_count=value))
    expect(orders, "/orders", 422, "POST", dict(data, destination="  "))
    print("10  Out-of-range values, boolean, fraction and blank address: 422")


if __name__ == "__main__":
    main()
