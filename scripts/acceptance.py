"""Reproduce the delay and recovery checks on a private Compose demo stack."""
import subprocess
import time
from uuid import uuid4
from smoke import expect, wait_for

BASE = "http://127.0.0.1:8080/api"


def compose(*args):
    return subprocess.check_output(["docker", "compose", *args], text=True)


def sql(query):
    return compose("exec", "-T", "db", "psql", "-U", "course", "-d", "orders",
                   "-At", "-v", "ON_ERROR_STOP=1", "-c", query).strip()


def main():
    wait_for(BASE, "/health/delivery", lambda r: r["ready"])
    ref = "RETRY-" + uuid4().hex[:12]
    print("Pausing delivery in this Compose project only.")
    try:
        compose("stop", "delivery")
        order = expect(BASE, "/orders", 201, "POST", {
            "external_ref": ref, "destination": "Demo address", "item_count": 4
        })
        path = "/orders/" + order["id"]
        time.sleep(11.5)
        assert expect(BASE, path, 200)["status"] == "new"
        print("Order retained while delivery is stopped:", ref)
    finally:
        compose("start", "delivery")
        # Reload static upstream DNS entries after a container restart.
        compose("exec", "-T", "gateway", "nginx", "-s", "reload")
    wait_for(BASE, path, lambda r: r["status"] == "assigned")
    total = sql("SELECT count(*) FROM deliveries d JOIN orders o ON o.id=d.order_id "
                f"WHERE o.external_ref='{ref}'")
    if total != "1":
        raise RuntimeError(f"Expected one delivery, found {total}")
    print("One delivery confirmed in PostgreSQL for", ref)


if __name__ == "__main__":
    main()
