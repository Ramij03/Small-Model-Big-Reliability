"""Fill the empty WooCommerce shop with part of the benchmark's made-up data, with its dates moved to today.

    docker compose -f live/compose.yaml up -d
    uv run python -m live.fill_shop
"""

import json
import subprocess
from datetime import date
from pathlib import Path

from live import refunds
from live.shop import split_address
from store import seed

PRODUCTS, ORDERS = 15, 40
WP = ("docker", "compose", "-f", str(Path(__file__).parent / "compose.yaml"), "run", "--rm", "-T", "--pull", "never", "wp", "wp")


def choose(conn, today):
    """The orders made to test the refund rules, and others that contain only the chosen products."""
    shift = f"{(today - seed.TODAY).days} days"
    special = "o.id LIKE '#W900000%'"
    names = [n for n, in conn.execute(
        f"""SELECT name FROM products p LEFT JOIN order_items i ON i.item_id = p.item_id
            LEFT JOIN orders o ON o.id = i.order_id GROUP BY name ORDER BY max({special}) DESC, count(o.id) DESC, name LIMIT ?""",
        (PRODUCTS,))]  # fmt: skip
    marks = ",".join("?" * len(names))
    products = [
        {"item_id": i, "name": n, "options": json.loads(o), "cents": c, "available": bool(a)}
        for i, n, o, c, a in conn.execute(f"SELECT * FROM products WHERE name IN ({marks}) ORDER BY name, item_id", names)
    ]
    rows = conn.execute(
        f"""SELECT o.id, o.status, c.name, c.email, o.address, date(o.delivered_on, ?), o.final_sale,
                   EXISTS (SELECT 1 FROM refunds r WHERE r.order_id = o.id)
            FROM orders o JOIN customers c ON c.id = o.customer_id
            WHERE o.status != 'shipped' AND NOT EXISTS (SELECT 1 FROM order_items i JOIN products p ON p.item_id = i.item_id
                              WHERE i.order_id = o.id AND p.name NOT IN ({marks}))
            ORDER BY {special} DESC, o.id LIMIT ?""", (shift, *names, ORDERS))  # fmt: skip
    keys = ("test_id", "status", "customer", "email", "address", "delivered_on", "final_sale", "refunded")
    orders = [dict(zip(keys, row)) for row in rows]
    for order in orders:
        order["address"] = split_address(order["address"])
        order["items"] = conn.execute(
            "SELECT item_id, price_cents FROM order_items WHERE order_id = ? ORDER BY position", (order["test_id"],)
        ).fetchall()
    return {"products": products, "orders": orders}


if __name__ == "__main__":
    data = choose(seed.build(), date.today())
    subprocess.run([*WP, "eval-file", "/live/fill_shop.php"], input=json.dumps(data), text=True, check=True)
    refunds.PATH.unlink(missing_ok=True)  # a new shop starts its order numbers again
