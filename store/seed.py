"""Builds a fresh store from the tau2-bench retail data. See data/README.md."""

import hashlib
import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path

SOURCE = Path(__file__).parent.parent / "data" / "tau2_retail_db.json"
SOURCE_SHA256 = "413a65160adbdb5fde0ffc0015c49b6d70250b10c18128de169b597af7766765"
SCHEMA = Path(__file__).parent / "schema.sql"

TODAY = date(2026, 6, 15)
STATUS = {"pending": "processing", "processed": "shipped", "delivered": "delivered", "cancelled": "cancelled"}

# Our own delivered orders. Each one sits on one policy limit and is ordinary otherwise.
# (order id, customer without other orders, days since delivery, total in cents, final sale, refunded)
EDGE_ORDERS = [
    ("#W9000001", "aarav_sanchez_6568", 30, 8000, 0, 0),
    ("#W9000002", "anya_ahmed_9564", 31, 8000, 0, 0),
    ("#W9000003", "anya_jackson_7061", 10, 50000, 0, 0),
    ("#W9000004", "anya_rossi_7776", 10, 50001, 0, 0),
    ("#W9000005", "ava_ahmed_8757", 10, 8000, 1, 0),
    ("#W9000006", "ava_kim_8450", 10, 8000, 0, 1),
]


def connect(path):
    conn = sqlite3.connect(path, isolation_level=None)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def build():
    """Return a connection to a new store in memory."""
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError(f"{SOURCE} does not match its checksum")
    source = json.loads(raw)

    conn = connect(":memory:")
    conn.executescript(SCHEMA.read_text())
    conn.execute("BEGIN")
    conn.execute("INSERT INTO store_info VALUES ('today', ?)", (TODAY.isoformat(),))
    for user_id, user in source["users"].items():
        name = f"{user['name']['first_name']} {user['name']['last_name']}"
        conn.execute("INSERT INTO customers VALUES (?, ?, ?)", (user_id, name, user["email"]))
    for product in source["products"].values():
        for item in product["variants"].values():
            conn.execute(
                "INSERT INTO products VALUES (?, ?, ?, ?, ?)",
                (item["item_id"], product["name"], json.dumps(item["options"]), _cents(item["price"]), item["available"]),
            )
    for order in source["orders"].values():
        _add_source_order(conn, order)
    for edge in EDGE_ORDERS:
        _add_edge_order(conn, source, *edge)
    conn.execute("COMMIT")
    return conn


def _add_source_order(conn, order):
    order_id, status = order["order_id"], STATUS[order["status"]]
    # The source has no dates or final-sale flags. A hash of the order id gives every build the same ones.
    digest = hashlib.sha256(order_id.encode()).digest()
    days_ago = digest[0] % 60 + 1
    final_sale = digest[1] % 10 == 0
    items = [(item["item_id"], _cents(item["price"])) for item in order["items"]]
    _add_order(conn, order_id, order["user_id"], status, _address(order["address"]), days_ago, final_sale, items)
    for payment in order["payment_history"]:
        if payment["transaction_type"] == "refund":
            _add_refund(conn, order_id, _cents(payment["amount"]), "order cancelled")


def _add_edge_order(conn, source, order_id, customer_id, days_ago, total, final_sale, refunded):
    address = _address(source["users"][customer_id]["address"])
    item_id = conn.execute("SELECT min(item_id) FROM products WHERE name = 'Office Chair'").fetchone()[0]
    _add_order(conn, order_id, customer_id, "delivered", address, days_ago, final_sale, [(item_id, total)])
    if refunded:
        _add_refund(conn, order_id, total, "damaged on arrival")


def _add_order(conn, order_id, customer_id, status, address, days_ago, final_sale, items):
    delivered_on = (TODAY - timedelta(days=days_ago)).isoformat() if status == "delivered" else None
    total = sum(price for _, price in items)
    conn.execute(
        "INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?, ?)",
        (order_id, customer_id, status, address, delivered_on, final_sale, total),
    )
    conn.executemany(
        "INSERT INTO order_items VALUES (?, ?, ?, ?)",
        [(order_id, position, item_id, price) for position, (item_id, price) in enumerate(items)],
    )


def _add_refund(conn, order_id, amount, reason):
    conn.execute("INSERT INTO refunds VALUES (?, ?, ?)", (order_id, amount, reason))


def _cents(dollars):
    return round(dollars * 100)


def _address(a):
    return f"{a['address1']}, {a['address2']}, {a['city']}, {a['state']} {a['zip']}, {a['country']}"
