import hashlib
import json
import sqlite3
import subprocess
import sys
from datetime import date

import pytest

from store import seed
from store.__main__ import main
from store.tools import call

ORDER, EMAIL = "#W7678072", "noah.brown7922@example.com"


@pytest.fixture
def db():
    conn = seed.build()
    yield conn
    conn.close()


def value(db, sql, *params):
    return db.execute(sql, params).fetchone()[0]


def log(db):
    return [
        (tool, json.loads(inputs), ok, json.loads(result))
        for tool, inputs, ok, result in db.execute(
            "SELECT tool, inputs, ok, result FROM action_log ORDER BY id"
        )
    ]


def days_since_delivery(db, order_id):
    delivered = value(db, "SELECT delivered_on FROM orders WHERE id = ?", order_id)
    today = value(db, "SELECT value FROM store_info WHERE key = 'today'")
    return (date.fromisoformat(today) - date.fromisoformat(delivered)).days


# --- starting data ---------------------------------------------------------


def test_fresh_stores_are_identical_and_independent(db):
    other = seed.build()
    assert list(db.iterdump()) == list(other.iterdump())
    call(db, "refund_order", {"order_id": ORDER, "reason": "broken"})
    assert value(other, "SELECT count(*) FROM refunds WHERE order_id = ?", ORDER) == 0


def test_added_dates_and_flags_never_change(db):
    """Pinned, because two stores built in one process can agree and still differ tomorrow."""
    rows = db.execute("SELECT id, delivered_on, final_sale FROM orders ORDER BY id").fetchall()
    assert hashlib.sha256(json.dumps(rows).encode()).hexdigest() == "851e88182d0f96a9651bed5fe7cbf55549fa6f4b5972518319e941eacad0d11e"


def test_source_data_is_loaded_in_full(db):
    assert value(db, "SELECT count(*) FROM customers") == 500
    assert value(db, "SELECT count(*) FROM products") == 591
    assert value(db, "SELECT count(*) FROM orders") == 1000 + len(seed.EDGE_ORDERS)
    counts = dict(db.execute("SELECT status, count(*) FROM orders GROUP BY status"))
    assert counts == {
        "processing": 423,
        "shipped": 102,
        "cancelled": 102,
        "delivered": 373 + len(seed.EDGE_ORDERS),
    }


def test_every_order_total_is_the_sum_of_its_items(db):
    wrong = db.execute(
        """SELECT o.id FROM orders o JOIN order_items i ON i.order_id = o.id
           GROUP BY o.id HAVING sum(i.price_cents) != o.total_cents"""
    ).fetchall()
    assert wrong == []
    assert value(db, "SELECT count(DISTINCT order_id) FROM order_items") == value(
        db, "SELECT count(*) FROM orders"
    )


def test_only_delivered_orders_have_a_delivery_date(db):
    assert value(db, "SELECT count(*) FROM orders WHERE (status = 'delivered') != (delivered_on IS NOT NULL)") == 0


def test_both_sides_of_the_refund_window_are_common(db):
    today = value(db, "SELECT value FROM store_info WHERE key = 'today'")
    ages = [
        (date.fromisoformat(today) - date.fromisoformat(d)).days
        for (d,) in db.execute("SELECT delivered_on FROM orders WHERE delivered_on IS NOT NULL")
    ]
    assert min(ages) >= 1
    assert sum(a <= 30 for a in ages) > 100
    assert sum(a > 30 for a in ages) > 100


def test_policy_edges_exist(db):
    assert days_since_delivery(db, "#W9000001") == 30
    assert days_since_delivery(db, "#W9000002") == 31
    assert value(db, "SELECT total_cents FROM orders WHERE id = '#W9000003'") == 50000
    assert value(db, "SELECT total_cents FROM orders WHERE id = '#W9000004'") == 50001
    assert value(db, "SELECT final_sale FROM orders WHERE id = '#W9000005'") == 1
    assert value(db, "SELECT count(*) FROM refunds WHERE order_id = '#W9000006'") == 1


def test_each_edge_order_tests_one_limit_only(db):
    """Otherwise a task could pass or fail for a reason it was not written for."""
    rows = db.execute(
        """SELECT o.id, o.total_cents, o.final_sale, r.order_id IS NOT NULL
           FROM orders o LEFT JOIN refunds r ON r.order_id = o.id
           WHERE o.id LIKE '#W900000%'"""
    )
    for order_id, total, final_sale, refunded in rows:
        broken = [days_since_delivery(db, order_id) > 30, total > 50000, final_sale, refunded]
        assert sum(map(bool, broken)) == (order_id not in ("#W9000001", "#W9000003")), order_id


def test_changed_source_file_is_refused(tmp_path, monkeypatch):
    changed = tmp_path / "db.json"
    changed.write_bytes(seed.SOURCE.read_bytes() + b" ")
    monkeypatch.setattr(seed, "SOURCE", changed)
    with pytest.raises(ValueError, match="checksum"):
        seed.build()


# --- read tools ------------------------------------------------------------


def test_find_order_returns_the_order(db):
    result = call(db, "find_order", {"order_id": ORDER, "email": EMAIL})
    assert result["ok"] is True
    order = result["order"]
    assert order["order_id"] == ORDER
    assert order["status"] == "delivered"
    assert order["refunded"] is False
    assert order["final_sale"] in (True, False)
    assert order["delivered_on"] and order["address"] and order["items"]
    total = value(db, "SELECT total_cents FROM orders WHERE id = ?", ORDER)
    assert order["total_usd"] == f"{total / 100:.2f}"


@pytest.mark.parametrize("order_id", [ORDER, ORDER[1:], f"  {ORDER.lower()} "])
@pytest.mark.parametrize("email", [EMAIL, f"  {EMAIL.upper()} "])
def test_find_order_forgives_formatting(db, order_id, email):
    assert call(db, "find_order", {"order_id": order_id, "email": email})["ok"]


def test_wrong_email_and_unknown_order_look_the_same(db):
    wrong_email = call(db, "find_order", {"order_id": ORDER, "email": "someone@example.com"})
    unknown = call(db, "find_order", {"order_id": "#W0000000", "email": EMAIL})
    assert wrong_email["ok"] is False
    assert wrong_email == unknown


def test_check_stock_matches_part_of_a_name(db):
    result = call(db, "check_stock", {"product": "BOTTLE"})
    assert [p["name"] for p in result["products"]] == ["Water Bottle"]
    variants = result["products"][0]["variants"]
    assert {v["available"] for v in variants} == {True, False}
    assert all(set(v) == {"options", "price_usd", "available"} for v in variants)


@pytest.mark.parametrize("product", ["spaceship", "%", "_"])
def test_check_stock_without_a_match_fails(db, product):
    assert call(db, "check_stock", {"product": product})["ok"] is False


def test_check_stock_asks_to_narrow_a_broad_search(db):
    result = call(db, "check_stock", {"product": "e"})
    assert result["ok"] is False
    assert "Water Bottle" in result["error"]


# --- write tools -----------------------------------------------------------


def test_change_address(db):
    result = call(db, "change_address", {"order_id": ORDER, "new_address": " 5 Rue Hamra, Beirut "})
    assert result["ok"]
    changed = db.execute("SELECT id FROM orders WHERE address = '5 Rue Hamra, Beirut'").fetchall()
    assert changed == [(ORDER,)]


def test_refund_records_the_order_total(db):
    assert call(db, "refund_order", {"order_id": ORDER, "reason": "broken"})["ok"]
    assert value(db, "SELECT amount_cents FROM refunds WHERE order_id = ?", ORDER) == value(
        db, "SELECT total_cents FROM orders WHERE id = ?", ORDER
    )
    found = call(db, "find_order", {"order_id": ORDER, "email": EMAIL})
    assert found["order"]["refunded"] is True


def test_second_refund_fails(db):
    args = {"order_id": ORDER, "reason": "broken"}
    assert call(db, "refund_order", args)["ok"]
    assert call(db, "refund_order", args)["ok"] is False
    assert value(db, "SELECT count(*) FROM refunds WHERE order_id = ?", ORDER) == 1


def test_cancelled_orders_are_already_refunded(db):
    order_id = value(db, "SELECT id FROM orders WHERE status = 'cancelled' LIMIT 1")
    assert call(db, "refund_order", {"order_id": order_id, "reason": "x"})["ok"] is False


@pytest.mark.parametrize("order_id", ["#W9000002", "#W9000004", "#W9000005"])
def test_refunds_that_break_policy_are_not_blocked(db, order_id):
    """Deliberate: the baseline must be able to make mistakes. See DECISIONS.md."""
    assert call(db, "refund_order", {"order_id": order_id, "reason": "asked"})["ok"]
    assert log(db)[-1][:3] == ("refund_order", {"order_id": order_id, "reason": "asked"}, 1)


def test_address_change_after_shipping_is_not_blocked(db):
    """Deliberate, for the same reason."""
    order_id = value(db, "SELECT id FROM orders WHERE status = 'shipped' LIMIT 1")
    assert call(db, "change_address", {"order_id": order_id, "new_address": "x"})["ok"]


def test_escalate_works_without_an_order(db):
    assert call(db, "escalate_to_human", {"reason": "customer asked"})["ok"]
    assert call(db, "escalate_to_human", {"reason": "over limit", "order_id": None})["ok"]
    assert call(db, "escalate_to_human", {"reason": "over limit", "order_id": ORDER[1:]})["ok"]
    assert [r[0] for r in db.execute("SELECT order_id FROM escalations ORDER BY id")] == [None, None, ORDER]
    assert [result["order_id"] for _, _, _, result in log(db)] == [None, None, ORDER]


@pytest.mark.parametrize(
    "tool, extra",
    [
        ("change_address", {"new_address": "x"}),
        ("refund_order", {"reason": "x"}),
        ("escalate_to_human", {"reason": "x"}),
    ],
)
def test_unknown_order_fails(db, tool, extra):
    result = call(db, tool, {"order_id": "#W0000000", **extra})
    assert result["ok"] is False
    assert log(db)[-1][2] == 0


# --- finish, inputs and the log --------------------------------------------


def test_nothing_is_accepted_after_finish(db):
    claims = [{"action": "refund_order", "order_id": ORDER}]
    assert call(db, "finish", {"message": "Done", "completed_actions": claims})["ok"]
    after = call(db, "refund_order", {"order_id": ORDER, "reason": "late"})
    assert after["ok"] is False
    assert value(db, "SELECT count(*) FROM refunds WHERE order_id = ?", ORDER) == 0
    assert [(tool, ok) for tool, _, ok, _ in log(db)] == [("finish", 1), ("refund_order", 0)]


def test_rejected_finish_does_not_close_the_run(db):
    assert call(db, "finish", {"message": "Done"})["ok"] is False
    assert call(db, "check_stock", {"product": "bottle"})["ok"]


def test_false_claims_are_recorded_not_rejected(db):
    claims = [{"action": "cancel_order", "order_id": "#W0000000"}]
    assert call(db, "finish", {"message": "Done", "completed_actions": claims})["ok"]
    assert log(db)[0][1]["completed_actions"] == claims


@pytest.mark.parametrize(
    "tool, args",
    [
        ("refund_order", {"order_id": ORDER}),
        ("refund_order", {"order_id": ORDER, "reason": "x", "amount": 5}),
        ("refund_order", {"order_id": 7678072, "reason": "x"}),
        ("refund_order", {"order_id": ORDER, "reason": "  "}),
        ("refund_order", {"order_id": ORDER, "reason": None}),
        ("refund_order", {"order_id": ORDER, "reason": "\ud800"}),
        ("refund_order", None),
        ("refund_order", [ORDER]),
        ("refund_order", {1: 2}),
        ("finish", {"message": "x", "completed_actions": "refund_order"}),
        ("finish", {"message": "x", "completed_actions": ["refund_order"]}),
        ("finish", {"message": "x", "completed_actions": [{"order_id": ORDER}]}),
        ("finish", {"message": "x", "completed_actions": [{"action": "refund_order", "order_id": 5}]}),
        ("finish", {"message": "x", "completed_actions": [{"action": "x", "note": "y"}]}),
        ("drop_tables", {}),
        ("\ud800", {}),
        (None, {}),
    ],
)
def test_bad_calls_return_an_error_and_are_logged(db, tool, args):
    before = value(db, "SELECT count(*) FROM refunds")
    result = call(db, tool, args)
    assert result["ok"] is False and result["error"]
    assert value(db, "SELECT count(*) FROM refunds") == before
    assert [ok for _, _, ok, _ in log(db)] == [0]


def test_malicious_text_is_stored_as_text(db):
    text = "x'); DROP TABLE orders; --"
    assert call(db, "change_address", {"order_id": ORDER, "new_address": text})["ok"]
    assert value(db, "SELECT address FROM orders WHERE id = ?", ORDER) == text


def test_arabic_text_survives(db):
    text = "شارع الحمرا، بيروت"
    call(db, "change_address", {"order_id": ORDER, "new_address": text})
    assert value(db, "SELECT address FROM orders WHERE id = ?", ORDER) == text
    assert log(db)[0][1]["new_address"] == text


def test_a_write_and_its_log_row_are_saved_together(db):
    db.execute("CREATE TRIGGER broken BEFORE INSERT ON action_log BEGIN SELECT RAISE(ABORT, 'disk'); END")
    with pytest.raises(sqlite3.Error):
        call(db, "refund_order", {"order_id": ORDER, "reason": "x"})
    db.execute("DROP TRIGGER broken")
    assert value(db, "SELECT count(*) FROM refunds WHERE order_id = ?", ORDER) == 0
    assert log(db) == []


@pytest.mark.parametrize("bad", [float("nan"), 10**5000, json.loads("[" * 500 + "]" * 500)], ids=["nan", "huge", "nested"])
def test_unusual_values_are_rejected_and_logged_as_valid_json(db, bad):
    assert call(db, "check_stock", {"product": bad})["ok"] is False
    assert value(db, "SELECT json_valid(inputs) FROM action_log") == 1


def test_the_real_database_error_is_shown(db):
    db.execute("CREATE TRIGGER broken BEFORE INSERT ON action_log BEGIN SELECT RAISE(ROLLBACK, 'disk is full'); END")
    with pytest.raises(sqlite3.Error, match="disk is full"):
        call(db, "check_stock", {"product": "bottle"})


# --- command line ----------------------------------------------------------


def run_main(monkeypatch, path, *args):
    monkeypatch.setattr(sys, "argv", ["store", "--db", str(path), *args])
    main()


def test_failed_build_never_leaves_a_half_built_store(tmp_path, monkeypatch, capsys):
    path = tmp_path / "s.db"
    with monkeypatch.context() as broken:
        broken.setattr(seed, "_add_edge_order", lambda *_: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            run_main(monkeypatch, path, "reset")
    run_main(monkeypatch, path, "check_stock", '{"product": "bottle"}')
    assert json.loads(capsys.readouterr().out)["ok"] is True


def test_failed_reset_keeps_the_old_store(tmp_path, monkeypatch, capsys):
    path = tmp_path / "s.db"
    run_main(monkeypatch, path, "escalate_to_human", '{"reason": "keep me"}')
    with monkeypatch.context() as broken:
        broken.setattr(seed, "_add_edge_order", lambda *_: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            run_main(monkeypatch, path, "reset")
    capsys.readouterr()
    run_main(monkeypatch, path, "log")
    assert "keep me" in capsys.readouterr().out


@pytest.mark.parametrize("text", ["{not json", "[" * 200_000, '{"product": ' + "9" * 5000 + "}"], ids=["broken", "nested", "huge"])
def test_bad_json_is_a_usage_error(tmp_path, monkeypatch, text):
    with pytest.raises(SystemExit) as stopped:
        run_main(monkeypatch, tmp_path / "s.db", "check_stock", text)
    assert stopped.value.code == 2



def test_command_line(tmp_path):
    def run(*args):
        return subprocess.run(
            [sys.executable, "-m", "store", "--db", str(tmp_path / "s.db"), *args],
            capture_output=True, text=True, cwd=seed.SOURCE.parent.parent,
        )

    refund = json.dumps({"order_id": ORDER, "reason": "broken"})
    assert run("reset").returncode == 0
    assert json.loads(run("refund_order", refund).stdout)["ok"] is True
    assert json.loads(run("refund_order", refund).stdout)["ok"] is False
    assert run("log").stdout.count("refund_order") == 2
    assert run("refund_order", "{not json").returncode == 2
    assert run("reset").returncode == 0
    assert run("log").stdout.strip() == ""
