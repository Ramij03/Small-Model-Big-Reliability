"""The shop, WooCommerce, through WordPress's official MCP server.

The agent keeps the tools and layers that the benchmark measured. An order is copied from the shop into a
database that lasts as long as the conversation. A change is made in the shop first.
"""

import asyncio
import json
import re
import sqlite3
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import httpx2
from mcp import Client

SCHEMA = Path(__file__).parent.parent / "store" / "schema.sql"
SERVER = "/wp-json/mcp/mcp-adapter-default-server"
TIMEOUT = 30
FINAL_SALE = "final-sale"  # the shop's rule: what is bought with this coupon cannot be returned
ORDER_ID = re.compile(r"#[1-9][0-9]{0,14}")  # one spelling per order, so a refund cannot be asked twice as #0284
ADDRESS = re.compile(
    r"(?P<address_1>[^,]+), (?:(?P<address_2>[^,]+), )?(?P<city>[^,]+), (?P<state>[A-Z]{2}) (?P<postcode>[0-9]{5}(?:-[0-9]{4})?)(?:, USA)?"
)


class ShopError(Exception):
    """The shop refused, or its answer is one that the agent has no rule for. A person gets the chat."""


def split_address(text):
    """The parts WooCommerce wants, or None when the text is not a complete US address."""
    match = ADDRESS.fullmatch(" ".join(text.split()))
    return match and {**{key: value or "" for key, value in match.groupdict().items()}, "country": "US"}


class WooCommerce:
    def __init__(self, url, user, key):
        self.url, self.auth = url + SERVER, httpx2.BasicAuth(user, key)

    def ask(self, ability, **inputs):
        """Run one of WooCommerce's abilities. Every failure is an error, so that it is never taken for an answer."""

        async def run():
            async with Client(self.url, auth=self.auth, read_timeout_seconds=TIMEOUT) as client:
                call = {"ability_name": f"woocommerce/{ability}", "parameters": inputs}
                return await client.call_tool("mcp-adapter-execute-ability", call)

        result = asyncio.run(run())
        if result.is_error:
            raise ShopError(result.content[0].text)
        return json.loads(result.content[0].text)["data"]

    def products(self):
        """Every variant that is for sale, as rows of the store's table."""
        parents, simple, variants = (self._all_products(kind) for kind in ("variable", "simple", "variation"))
        names = {p["id"]: p["name"] for p in parents}
        found = [(p, names[p["parent_id"]]) for p in variants if p["parent_id"] in names] + [(p, p["name"]) for p in simple]
        return [
            (
                p["id"], name, json.dumps({a["name"]: a["option"] for a in p["attributes"] if "option" in a}),
                _cents(p["price"]), p["stock_status"] != "outofstock",
            )
            for p, name in found if p["price"]
        ]  # fmt: skip

    def _all_products(self, kind):
        found, page, pages = [], 1, 1
        while page <= pages:
            answer = self.ask("products-query", type=kind, status="publish", page=page, per_page=100)
            found, page, pages = found + answer["products"], page + 1, answer["total_pages"]
        return found

    def order(self, order_id):
        """One order in the store's words, or None. Its status is None when the store has no word for it."""
        if not ORDER_ID.fullmatch(order_id):
            return None
        number = int(order_id[1:])
        found = self.ask("orders-query", include=[number], include_lines=True, include_line_items=True)["orders"]
        if not found:
            return None
        order, total = found[0], _cents(found[0]["total"])
        paid_back = [_cents(r["amount"]) for r in self.ask("order-refunds-query", id=number)["refunds"]]
        completed = order.get("date_completed")
        if completed:  # the day on this computer's clock, like the agent's "today"
            completed = datetime.fromisoformat(completed).astimezone().date().isoformat()
        status = {
            "processing": "processing",
            "cancelled": "cancelled",
            "completed": "delivered" if completed else None,  # WooCommerce has no "delivered"
            "refunded": "delivered" if completed else "cancelled",
        }.get(order["status"])
        if paid_back and sum(paid_back) != total:
            status = None
        to = order["shipping"]
        place = to["address_1"], to["address_2"], to["city"], f"{to['state']} {to['postcode']}", "USA" if to["country"] == "US" else to["country"]
        return {
            "order_id": order_id,
            "email": order.get("billing_email", ""),
            "name": f"{to['first_name']} {to['last_name']}",
            "status": status,
            "shop_status": order["status"],
            "address": ", ".join(part for part in place if part.strip()),
            "delivered_on": completed if status == "delivered" else None,
            "final_sale": any(line["code"] == FINAL_SALE for line in order["coupon_lines"]),
            "total_cents": total,
            "refunded": bool(paid_back) and sum(paid_back) == total,
            "items": [
                (line.get("variation_id") or line.get("product_id") or line["name"], line["name"], _cents(line["price"]))
                for line in order["line_items"] for _ in range(int(line["quantity"]))
            ],
        }  # fmt: skip

    def change_address(self, order_id, parts):
        self.ask("order-update", id=int(order_id[1:]), shipping=parts)

    def refund(self, order_id, cents, reason):
        """Record a refund of the whole order. No payment company is connected, so this moves no money."""
        amount = f"{cents // 100}.{cents % 100:02d}"
        self.ask("order-refund-create", id=int(order_id[1:]), amount=amount, reason=reason, refund_payment=False, restock_items=False)

    def connect(self):
        """An empty store for one conversation, with only the products in it."""
        # shortcut: the products are read once per conversation, read them in check_stock if chats get long.
        products = self.products()
        conn = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
        conn.executescript(SCHEMA.read_text(encoding="utf-8"))
        conn.executemany("INSERT INTO products VALUES (?, ?, ?, ?, ?)", products)
        return conn


def copy_order(conn, order):
    """Put an order from the shop in the conversation's store, or bring it up to date."""
    id, customer = order["order_id"], order["email"].lower()
    conn.execute(
        "INSERT INTO customers VALUES (?, ?, ?) ON CONFLICT (id) DO UPDATE SET name = excluded.name", (customer, order["name"], customer)
    )
    conn.execute(
        """INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (id) DO UPDATE SET customer_id = excluded.customer_id,
           status = excluded.status, address = excluded.address, delivered_on = excluded.delivered_on,
           final_sale = excluded.final_sale, total_cents = excluded.total_cents""",
        (id, customer, order["status"], order["address"], order["delivered_on"], order["final_sale"], order["total_cents"]),
    )
    conn.execute("DELETE FROM order_items WHERE order_id = ?", (id,))
    for position, (item_id, name, cents) in enumerate(order["items"]):
        conn.execute("INSERT INTO products VALUES (?, ?, '{}', ?, 0) ON CONFLICT DO NOTHING", (item_id, name, cents))  # no longer sold
        conn.execute("INSERT INTO order_items VALUES (?, ?, ?, ?)", (id, position, item_id, cents))
    if order["refunded"]:
        conn.execute("INSERT INTO refunds VALUES (?, ?, 'in the shop') ON CONFLICT DO NOTHING", (id, order["total_cents"]))


def _cents(amount):
    return round(Decimal(amount) * 100)
