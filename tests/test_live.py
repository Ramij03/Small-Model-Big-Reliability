"""The live version, with a recorded model and no network."""

import hashlib
import hmac
import json
import time
from contextlib import contextmanager
from datetime import date, timedelta
from types import SimpleNamespace
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import pytest
from langfuse import Langfuse

from bench.agent import MAX_MODEL_CALLS, visible
from bench.client import ModelError
from live.bot import MAX_AGE, MAX_TEXT, NO_TEXT, Bot, Chatwoot, serve
from live.chat import Conversation, _names
from live.refunds import Refunds
from live.shop import ShopError, WooCommerce, split_address
from test_agent import Recorded, reply, tool

TODAY = date(2027, 1, 10)
ORDER, TOO_LATE, PROCESSING, FINAL_SALE, OVER_LIMIT = "#284", "#285", "#286", "#287", "#288"


def order(id, status="completed", days=30, total="80.00", coupons=(), **changes):
    """An order as WooCommerce's MCP server sends it, without the fields that nothing here reads."""
    done = {"date_completed": f"{TODAY - timedelta(days=days)}T12:00:00+00:00"} if days is not None else {}
    return {
        "id": id, "status": status, "total": total, "billing_email": f"Buyer{id}@example.com",
        "shipping": {"first_name": "Ava", "last_name": "Kim", "address_1": "760 Maple Drive", "address_2": "Suite 631",
                     "city": "New York", "state": "NY", "postcode": "10257", "country": "US"},
        "line_items": [{"name": "Office Chair", "product_id": 1, "variation_id": 2, "sku": "chair-blue", "quantity": 1, "price": total}],
        "coupon_lines": [{"code": code} for code in coupons], **done, **changes,
    }  # fmt: skip


def product(id, type="variation", name="Office Chair - blue", parent=1, sku="", stock="instock", price="90.5", **options):
    attributes = [{"name": key, "option": value} for key, value in options.items()]
    return {"id": id, "type": type, "name": name, "parent_id": parent, "sku": sku, "stock_status": stock, "price": price, "attributes": attributes}


class FakeShop(WooCommerce):
    """The shop without the network. It answers like WooCommerce's MCP server."""

    def __init__(self):
        self.orders = {o["id"]: o for o in (
            order(284), order(285, days=31), order(286, "processing", None), order(287, coupons=["final-sale"]), order(288, total="500.01"),
        )}  # fmt: skip
        self.catalogue = [
            product(1, "variable", "Office Chair", 0, color={}), product(2, sku="chair-blue", color="blue"),
            product(3, sku="chair-red", stock="outofstock", color="red"), product(4, "simple", "Tea Kettle", 0, "kettle", price="20"),
            product(5, price="", color="green"), product(6, parent=99),
        ]
        self.refunds, self.wrote, self.fail = {}, [], {}

    def ask(self, ability, **inputs):
        if ability in self.fail:
            raise self.fail[ability]
        return getattr(self, ability.replace("-", "_"))(**inputs)

    def orders_query(self, include, include_lines, include_line_items):
        assert include_lines and include_line_items
        return {"orders": [self.orders[id] for id in include if id in self.orders]}

    def order_refunds_query(self, id):
        return {"refunds": self.refunds.get(id, [])}

    def products_query(self, type, status, page, per_page):
        assert status == "publish"
        found = [p for p in self.catalogue if p["type"] == type]
        return {"products": found[page - 1 : page], "total_pages": len(found)}  # one on each page

    def order_update(self, id, shipping):
        self.wrote.append(("address", id))
        self.orders[id]["shipping"].update(shipping)

    def order_refund_create(self, id, amount, reason, refund_payment, restock_items):
        assert not refund_payment and not restock_items
        self.wrote.append(("refund", id, amount))
        self.refunds[id] = [{"amount": amount}]
        self.orders[id]["status"] = "refunded"


@pytest.fixture
def shop():
    return FakeShop()


REPLIES, SAID = [], []  # what the recorded models gave, and what customers were sent, in one test


@pytest.fixture(autouse=True)
def only_the_model_writes_to_customers():
    REPLIES.clear(), SAID.clear()
    yield
    written = set()
    for message in (r["choices"][0]["message"] for r in REPLIES if isinstance(r, dict)):
        finished = [c["function"]["arguments"] for c in message.get("tool_calls", []) if c["function"]["name"] == "finish"]
        written |= {visible(message["content"]), *(json.loads(arguments)["message"] for arguments in finished)}
    assert set(SAID) <= written


class Shop:
    """One customer, one recorded model and a payment system that gives a fixed answer."""

    def __init__(self, shop, *replies, pays=("yes", ""), repeat=False):
        self.said, self.told, self.asked = [], [], []
        self.pays = pays
        REPLIES.extend(replies)
        self.talk = Conversation(
            shop, TODAY, Recorded(*replies, repeat=repeat), self.pay_back, self.say, self.told.append,
            Langfuse(tracing_enabled=False),
        )
        self.conn = self.talk.conn

    def say(self, text):
        self.said.append(text)
        SAID.append(text)

    def pay_back(self, order_id, cents, reason):
        assert cents == 8000
        self.asked.append(order_id)
        return self.pays

    def refunds(self, order_id):
        return self.conn.execute("SELECT count(*) FROM refunds WHERE order_id = ?", (order_id,)).fetchone()[0]


def email(shop, order_id):
    return shop.orders[int(order_id[1:])]["billing_email"]


def plan(order_id):
    return tool("make_plan", requests=[{"customer_words": "refund", "meaning": "refund", "request": "refund", "order_id": order_id}])


QUESTION = tool("make_plan", requests=[{"customer_words": "hi", "meaning": "hello", "request": "other"}])


def refund_steps(shop, order_id=ORDER, **refund):
    refund = refund or {"reason": "too small"}
    return [
        reply(plan(order_id)),
        reply(tool("find_order", order_id=order_id, email=email(shop, order_id))),
        reply(tool("refund_order", order_id=order_id, **refund)),
    ]


def finish(text="Done.", *claims):
    return reply(tool("finish", message=text, completed_actions=[{"action": a, "order_id": o} for a, o in claims]))


def ask(shop, order_id=ORDER):
    return f"Please refund {order_id}, my email is {email(shop, order_id)}"


def test_a_refund_is_paid_back_once_and_then_saved(shop):
    s = Shop(shop, *refund_steps(shop), finish("Refunded.", ("refund_order", ORDER)))
    assert s.talk.answer(ask(shop)) is True
    assert (s.asked, s.refunds(ORDER), s.said) == ([ORDER], 1, ["Refunded."])


def test_the_recording_shows_what_the_customer_read(shop, monkeypatch):
    s = Shop(shop, *refund_steps(shop), finish("Refunded.", ("refund_order", ORDER)))
    outputs, start = [], s.talk.langfuse.start_as_current_observation

    @contextmanager
    def recorded(**step):
        with start(**step) as span:
            if step["as_type"] == "agent":
                span = SimpleNamespace(update=lambda output: outputs.append(output))
            yield span

    monkeypatch.setattr(s.talk.langfuse, "start_as_current_observation", recorded)
    s.talk.answer(ask(shop))
    assert outputs == ["Refunded."]


@pytest.mark.parametrize("answer", ["waiting", "human"])
def test_without_the_payment_nothing_is_saved_and_it_is_not_asked_twice(shop, answer):
    s = Shop(shop, *refund_steps(shop), refund_steps(shop)[2], finish("A person will decide."), pays=(answer, "a person decides"))
    assert s.talk.answer(ask(shop)) is True
    assert (s.asked, s.refunds(ORDER), s.said) == ([ORDER], 0, ["A person will decide."])


def test_the_agent_cannot_claim_a_refund_that_is_still_waiting(shop):
    s = Shop(shop, *refund_steps(shop), finish("Refunded.", ("refund_order", ORDER)), finish("Waiting."), pays=("waiting", "a person decides"))
    s.talk.answer(ask(shop))
    assert s.said == ["Waiting."]


def test_the_customer_never_sees_text_written_beside_a_tool_call(shop):
    steps = refund_steps(shop)
    steps[2]["choices"][0]["message"]["content"] = "I have refunded you."
    s = Shop(shop, *steps, finish("Waiting."), pays=("waiting", "a person decides"))
    s.talk.answer(ask(shop))
    assert s.said == ["Waiting."]


def test_the_customer_never_sees_an_answer_that_was_cut_off(shop):
    cut = reply(text="Your refund is")
    cut["choices"][0]["finish_reason"] = "length"
    s = Shop(shop, cut, reply(text="Which order?"))
    assert s.talk.answer("hi") is False and s.said == ["Which order?"]


def handover(why):
    return reply(tool("escalate_to_human", reason="refund", order_id=ORDER, request="refund", why=why))


@pytest.mark.parametrize("why, told", [("not_covered_by_policy", 0), ("refund_over_limit", 0), ("customer_asked_for_a_human", 1)])
def test_a_waiting_refund_is_handed_over_only_when_the_customer_asks_for_a_person(shop, why, told):
    s = Shop(shop, *refund_steps(shop), handover(why), finish("Waiting."), pays=("waiting", "a person decides"))
    s.talk.answer(ask(shop))
    assert len(s.told) == told and s.said == ["Waiting."]


def test_a_refund_against_the_policy_never_reaches_the_payment_system(shop):
    s = Shop(shop, *refund_steps(shop, TOO_LATE), finish("Too late."))
    s.talk.answer(ask(shop, TOO_LATE))
    assert s.asked == [] and s.refunds(TOO_LATE) == 0


@pytest.mark.parametrize("bad", [{"reason": " "}, {"reason": "x", "amount": "5"}])
def test_a_call_the_shop_would_refuse_never_reaches_the_payment_system(shop, bad):
    s = Shop(shop, *refund_steps(shop, **bad), finish("Sorry."), finish("Sorry."))  # layer 6 reminds once
    s.talk.answer(ask(shop))
    assert s.asked == [] and s.refunds(ORDER) == 0


def test_a_second_conversation_starts_after_the_first_has_ended(shop):
    assert Shop(shop, reply(QUESTION), finish("Bye.")).talk.answer("hi") is True
    second = Shop(shop, *refund_steps(shop), finish("Refunded.", ("refund_order", ORDER)))
    second.talk.answer(ask(shop))
    assert second.refunds(ORDER) == 1


def test_the_conversation_waits_for_the_customers_next_message(shop):
    s = Shop(shop, reply(text="What is your order number?"), reply(QUESTION), finish("Bye."))
    assert s.talk.answer("I want a refund") is False
    assert s.talk.answer("never mind") is True
    assert s.said == ["What is your order number?", "Bye."]


@pytest.mark.parametrize("replies, repeat", [([ModelError("off")], False), ([TimeoutError()], False), ([reply(tool("check_stock", product="x"))], True)])
def test_when_the_agent_cannot_go_on_a_person_is_told(shop, replies, repeat):
    s = Shop(shop, *replies, repeat=repeat)
    assert s.talk.answer("hi") is True
    assert s.said == [] and len(s.told) == 1 and "has not had an answer" in s.told[0]
    assert s.conn.execute("SELECT count(*) FROM escalations").fetchone()[0] == 1
    assert len(s.talk.model.sent) <= MAX_MODEL_CALLS


def test_a_reply_with_a_made_up_promise_is_written_again(shop):
    s = Shop(shop, reply(text="Your answer comes soon. Which order?"), reply(text="Which order?"))
    assert s.talk.answer("hi") is False
    assert s.said == ["Which order?"] and s.talk.helper.heard.strip() == "hi"
    note = s.talk.model.sent[1][-1]
    assert note["role"] == "user" and "not from the customer" in note["content"] and '"soon"' in note["content"]


def test_after_two_made_up_promises_a_person_takes_over(shop):
    s = Shop(shop, reply(QUESTION), reply(text="You will get an email update."), finish("You will hear from us shortly."), finish("Bye."))
    assert s.talk.answer("hi") is True
    assert s.said == [] and len(s.told) == 1 and "has not had an answer" in s.told[0]


def test_a_handover_by_the_agent_is_told_to_the_shop(shop):
    call = tool("escalate_to_human", reason="wants a person", why="customer_asked_for_a_human", request="talk_to_a_human")
    s = Shop(shop, reply(tool("make_plan", requests=[{"customer_words": "a person", "meaning": "human", "request": "talk_to_a_human"}])), reply(call), finish("A person will write to you."))
    s.talk.answer("I want a person")
    assert len(s.told) == 1 and "wants a person" in s.told[0]


# --- the bot in Chatwoot ----------------------------------------------------


class Inbox:
    """Stands in for Chatwoot: one chat, and what the bot did in it, in order."""

    def __init__(self, taken_after=None):
        self.did, self.now, self.taken_after = [], "pending", taken_after

    def status(self, chat):
        if self.taken_after is not None and len(self.did) >= self.taken_after:
            self.now = "open"
        return self.now

    def set_status(self, chat, status):
        self.now = status
        self.did.append(("status", status))

    def typing(self, chat, state):
        self.did.append(("typing", state))

    def say(self, chat, text):
        self.did.append(("say", text))
        SAID.append(text)

    def note(self, chat, text):
        self.did.append(("note", text))


@pytest.fixture(autouse=True)
def the_day(monkeypatch):
    monkeypatch.setattr("live.bot.date", SimpleNamespace(today=lambda: TODAY))


def bot(shop, *replies, inbox=None, refunds=None):
    REPLIES.extend(replies)
    return Bot(Recorded(*replies), Langfuse(tracing_enabled=False), inbox or Inbox(), shop, refunds or Refunds(":memory:"))


def message(text="hi", id=1, status="pending", **changes):
    return {"event": "message_created", "id": id, "content": text, "message_type": "incoming", "private": False,
            "conversation": {"id": 7, "status": status}, **changes}  # fmt: skip


def send(b, *texts):
    """Send messages as Chatwoot does. Returns what the bot did, without the typing sign."""
    for text in texts:
        b.receive(message(text, id=len(b.seen) + 1))
        while not b.todo.empty():
            b.handle(*b.todo.get())
    return [step for step in b.chatwoot.did if step[0] != "typing"]


def test_the_bot_keeps_a_conversation_until_it_ends(shop):
    b = bot(shop, reply(text="Which order?"), reply(QUESTION), finish("Bye."), reply(text="Hello again"))
    assert send(b, "hi", "none") == [("say", "Which order?"), ("say", "Bye."), ("status", "resolved")]
    b.chatwoot.now = "pending"  # Chatwoot does this when the customer writes again
    assert send(b, "hi")[-1] == ("say", "Hello again")
    assert b.chatwoot.did[-1] == ("typing", "off")  # Chatwoot leaves the sign on after a reply
    assert len(b.model.sent[1]) == 4 and len(b.model.sent[3]) == 2  # the last one started from nothing


def test_a_message_sent_while_the_agent_finishes_is_still_answered(shop):
    b = bot(shop, reply(QUESTION), finish("Bye."), reply(text="Hello again"))
    b.receive(message(id=1))
    b.receive(message("one more thing", id=2))
    b.handle(*b.todo.get())
    assert send(b) == [("say", "Bye.")] and b.chatwoot.now == "pending"
    b.handle(*b.todo.get())
    assert send(b)[-1] == ("say", "Hello again")


def test_a_message_that_arrives_just_after_the_chat_was_closed_is_answered(shop):
    b = bot(shop, reply(QUESTION), finish("Bye."), reply(text="Hello again"))
    assert send(b, "hi")[-1] == ("status", "resolved")
    assert send(b, "one more thing")[-2:] == [("status", "pending"), ("say", "Hello again")]


def test_a_waiting_decision_does_not_keep_a_finished_chat_open(shop):
    b = bot(shop, reply(QUESTION), finish("Bye."))
    b.todo.put((7, f"approve {ORDER}", True))
    b.handle(7, "hi")
    assert b.chatwoot.now == "resolved"


def test_the_next_day_the_agent_starts_again_with_the_new_date(shop, monkeypatch):
    b = bot(shop, reply(text="Which order?"), reply(text="Which order?"))
    send(b, "hi")
    monkeypatch.setattr("live.bot.date", SimpleNamespace(today=lambda: TODAY + timedelta(days=1)))
    send(b, "hi")
    assert len(b.model.sent[1]) == 2 and "2027-01-11" in b.model.sent[1][0]["content"]


def test_an_unpaid_refund_goes_to_a_person_even_if_the_agent_forgets(shop):
    b = bot(shop, *refund_steps(shop), finish("A person will do it."))
    (kind, note), said, status = send(b, ask(shop))
    assert kind == "note" and "$80.00" in note and ORDER in note
    assert (said, status) == (("say", "A person will do it."), ("status", "open"))  # the customer is told first
    assert shop.wrote == []
    assert b.open == {} and b.needs_person == set()


def test_the_agent_is_silent_once_a_person_takes_over(shop):
    b = bot(shop, reply(text="Which order?"), inbox=Inbox(taken_after=1))  # taken while the model was thinking
    assert send(b, "hi") == [] and b.open == {}


def test_a_chat_that_a_person_closes_is_forgotten(shop):
    b = bot(shop, reply(text="Which order?"))
    send(b, "hi")
    b.receive({"event": "conversation_status_changed", "id": 7, "status": "resolved"})
    b.handle(*b.todo.get())
    assert b.open == {}


@pytest.mark.parametrize("event", [
    message(message_type="outgoing"), message(message_type="outgoing", private=True), message(status="open"),
    {"event": "conversation_updated", "id": 7, "status": "pending"}, {"event": "webwidget_triggered"},
])
def test_only_a_customers_message_in_the_agents_chat_is_answered(shop, event):
    b = bot(shop)
    b.receive(event)
    assert b.todo.empty()


def test_a_message_that_arrives_twice_is_answered_once(shop):
    b = bot(shop)
    b.receive(message())
    b.receive(message())
    assert b.todo.qsize() == 1


def test_a_file_without_text_and_a_very_long_text(shop):
    b = bot(shop, reply(text="I cannot open files."), reply(text="Hm?"))
    assert send(b, None) == [("say", "I cannot open files.")] and b.model.sent[0][-1]["content"] == NO_TEXT
    send(b, "x" * (MAX_TEXT + 1))
    assert b.model.sent[1][-1]["content"] == "x" * MAX_TEXT


def test_when_the_bot_breaks_a_person_gets_the_chat_and_the_next_one_works(shop):
    b = bot(shop, RuntimeError("secret"), reply(text="Hello"))
    did = send(b, "hi")
    status, (kind, note) = did
    assert status == ("status", "open") and kind == "note" and "RuntimeError" in note and "secret" not in note and "has not had an answer" in note
    b.chatwoot.now = "pending"
    assert send(b, "hi")[-1] == ("say", "Hello")


@pytest.mark.parametrize("error", [URLError("off"), ValueError("not JSON")])
def test_a_chat_that_cannot_be_reached_does_not_stop_the_bot(shop, monkeypatch, error):
    b = waiting(shop)
    before = len(b.chatwoot.did)
    for name in ("status", "set_status", "note"):
        monkeypatch.setattr(b.chatwoot, name, lambda *_: (_ for _ in ()).throw(error))
    send(b, "hi")
    decide(b, "approve")
    assert len(b.chatwoot.did) == before


@pytest.mark.parametrize("secret, age, answer", [("right", 0, 200), ("wrong", 0, 401), ("right", MAX_AGE + 5, 401)])
def test_only_signed_and_recent_messages_get_in(shop, secret, age, answer):
    b, body, stamp = bot(shop), json.dumps(message()).encode(), str(int(time.time() - age))
    signature = "sha256=" + hmac.new(secret.encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    server = serve(b, "right", port=0)
    try:
        request = Request(f"http://127.0.0.1:{server.server_port}", body, {"X-Chatwoot-Timestamp": stamp, "X-Chatwoot-Signature": signature})
        try:
            got = urlopen(request, timeout=5).status
        except HTTPError as error:
            got = error.code
    finally:
        server.shutdown()
        server.server_close()
    assert (got, b.todo.qsize()) == (answer, 1 if answer == 200 else 0)


def test_the_bot_does_not_start_without_a_secret(shop):
    with pytest.raises(SystemExit):
        serve(bot(shop), "", 0)


def test_a_message_without_any_signature_is_refused(shop):
    server = serve(bot(shop), "right", port=0)
    try:
        with pytest.raises(HTTPError, match="401"):
            urlopen(Request(f"http://127.0.0.1:{server.server_port}", b"{}"), timeout=5)
    finally:
        server.shutdown()
        server.server_close()


# --- the shop ---------------------------------------------------------------


@pytest.mark.parametrize("status, days, refunded, expected", [
    ("processing", None, [], ("processing", None, False)),
    ("processing", 3, [], ("processing", None, False)),  # it was completed by mistake, and then put back
    ("cancelled", None, [], ("cancelled", None, False)),
    ("completed", 3, [], ("delivered", "2027-01-07", False)),
    ("refunded", 3, ["80.00"], ("delivered", "2027-01-07", True)),
    ("refunded", None, ["30.00", "50.00"], ("cancelled", None, True)),
    ("completed", 3, ["30.00"], (None, None, False)),  # partly refunded
    ("completed", None, [], (None, None, False)),
    ("on-hold", None, [], (None, None, False)),
])
def test_what_the_shop_says_about_an_order(shop, status, days, refunded, expected):
    shop.orders[1] = order(1, status, days)
    shop.refunds[1] = [{"amount": amount} for amount in refunded]
    found = shop.order("#1")
    assert (found["status"], found["delivered_on"], found["refunded"]) == expected


def test_the_day_of_delivery_and_today_follow_the_same_clock(shop, monkeypatch):
    shop.orders[284]["date_completed"] = "2027-01-07T23:30:00+00:00"
    monkeypatch.setenv("TZ", "JST-9")
    time.tzset()
    try:
        assert shop.order(ORDER)["delivered_on"] == "2027-01-08"
    finally:
        monkeypatch.undo()
        time.tzset()


def test_an_order_without_its_coupons_is_an_error_and_not_a_normal_sale(shop):
    del shop.orders[287]["coupon_lines"]
    with pytest.raises(KeyError):
        shop.order(FINAL_SALE)


@pytest.mark.parametrize("order_id", ["#999", "#W9000001", "#0284", "#٢٨٤", "#" + "9" * 40])
def test_an_order_that_is_not_there(shop, order_id):
    assert shop.order(order_id) is None


def look_up(shop, order_id, address, *more):
    return Shop(shop, reply(plan(order_id)), reply(tool("find_order", order_id=order_id, email=address)), *more)


def test_the_agent_sees_the_order_as_it_is_in_the_shop(shop):
    s = look_up(shop, ORDER, email(shop, ORDER), reply(text="Found it."))
    s.talk.answer(ask(shop))
    found = json.loads(s.talk.messages[-2]["content"])["order"]
    assert found == {
        "order_id": ORDER, "status": "delivered", "total_usd": "80.00", "delivered_on": "2026-12-11", "final_sale": False, "refunded": False,
        "items": [{"name": "Office Chair", "options": {"color": "blue"}, "price_usd": "80.00"}],
        "address": "760 Maple Drive, Suite 631, New York, NY 10257, USA",
    }  # fmt: skip


def test_with_a_wrong_email_nothing_about_the_order_comes_in(shop):
    s = look_up(shop, ORDER, "other@example.com", reply(text="I cannot find it."))
    s.talk.answer(f"Please refund {ORDER}, my email is other@example.com")
    assert "No order matches" in s.talk.messages[-2]["content"]
    assert s.conn.execute("SELECT (SELECT count(*) FROM orders) + (SELECT count(*) FROM customers)").fetchone()[0] == 0


@pytest.mark.parametrize("order_id, said", [(FINAL_SALE, "final sale"), (OVER_LIMIT, "go to a human"), (PROCESSING, "is processing")])
def test_the_policy_holds_for_orders_from_the_shop(shop, order_id, said):
    s = Shop(shop, *refund_steps(shop, order_id), finish("No."))
    s.talk.answer(ask(shop, order_id))
    assert said in s.talk.messages[-3]["content"] and s.asked == []


def test_stock_comes_from_every_page_of_the_shop(shop):
    s = Shop(shop, reply(QUESTION), reply(tool("check_stock", product="chair")), reply(tool("check_stock", product="kettle")), reply(text="Yes."))
    s.talk.answer("hi, do you have chairs?")
    chairs, kettle = (json.loads(s.talk.messages[n]["content"])["products"] for n in (-4, -2))
    assert chairs == [{"name": "Office Chair", "variants": [
        {"options": {"color": "blue"}, "price_usd": "90.50", "available": True},
        {"options": {"color": "red"}, "price_usd": "90.50", "available": False},
    ]}]  # fmt: skip
    assert kettle == [{"name": "Tea Kettle", "variants": [{"options": {}, "price_usd": "20.00", "available": True}]}]


def test_an_item_on_backorder_is_for_sale(shop):
    shop.catalogue[2]["stock_status"] = "onbackorder"
    assert [available for *_, available in shop.products()] == [True, True, True]


def test_items_are_told_apart_without_their_own_article_number(shop):
    """WooCommerce gives a variant its parent's number, and a deleted product has no id any more."""
    for item in shop.catalogue:
        item["sku"] = "CHAIR"
    line = shop.orders[284]["line_items"][0]
    gone = {"product_id": 0, "variation_id": 0, "sku": ""}
    shop.orders[284]["line_items"] = [line | {"sku": "CHAIR"}, line | gone | {"name": "Lamp"}, line | gone | {"name": "Desk"}]
    s = look_up(shop, ORDER, email(shop, ORDER), reply(text="Found it."))
    s.talk.answer(ask(shop))
    items = json.loads(s.talk.messages[-2]["content"])["order"]["items"]
    assert [(i["name"], i["options"]) for i in items] == [("Office Chair", {"color": "blue"}), ("Lamp", {}), ("Desk", {})]


def test_a_handover_names_an_order_that_was_never_looked_up(shop):
    steps = [plan(ORDER), tool("escalate_to_human", reason="angry", order_id=ORDER, why="customer_asked_for_a_human", request="refund")]
    s = Shop(shop, *map(reply, steps), finish("A person will write to you."))
    s.talk.answer(f"I want a person for {ORDER}")
    assert len(s.told) == 1 and "angry" in s.told[0] and ORDER in s.told[0]


# --- a new address ----------------------------------------------------------


@pytest.mark.parametrize("text, parts", [
    ("782 Cedar Street, Suite 790, San Francisco, CA 94130, USA", ("782 Cedar Street", "Suite 790", "San Francisco", "CA", "94130")),
    ("1 Test St, Austin,  TX 78701-1234", ("1 Test St", "", "Austin", "TX", "78701-1234")),
    ("1 Test St, Austin", None), ("Hamra, Beirut, Lebanon", None), ("", None),
])
def test_an_address_is_split_or_refused_but_never_guessed(text, parts):
    keys = ("address_1", "address_2", "city", "state", "postcode")
    assert split_address(text) == (parts and {**dict(zip(keys, parts)), "country": "US"})


NEW = "1 Test Street, Austin, TX 78701"


def move(shop, *more, address=NEW):
    """The customer wants a new address, and the agent sends it to the shop."""
    s = Shop(
        shop,
        reply(tool("make_plan", requests=[{"customer_words": "send", "meaning": "address", "request": "change_address", "order_id": PROCESSING}])),
        reply(tool("find_order", order_id=PROCESSING, email=email(shop, PROCESSING))),
        reply(tool("change_address", order_id=PROCESSING, new_address=address)), *more,
    )
    return s, f"Send {PROCESSING} to {address}, my email is {email(shop, PROCESSING)}"


def test_a_new_address_is_saved_in_the_shop(shop):
    s, text = move(shop, finish("Changed.", ("change_address", PROCESSING)))
    s.talk.answer(text)
    assert s.said == ["Changed."] and shop.wrote == [("address", 286)]
    assert shop.order(PROCESSING)["address"] == "1 Test Street, Austin, TX 78701, USA"  # the old suite is gone


def test_an_unclear_address_is_not_saved_and_the_agent_asks(shop):
    s, text = move(shop, reply(text="Which city?"), address="somewhere in Austin")
    s.talk.answer(text)
    assert s.said == ["Which city?"] and shop.wrote == []


def test_a_postcode_that_the_customer_never_wrote_is_not_saved(shop):
    s, text = move(shop, reply(text="Which postcode?"))
    s.talk.answer(text.replace("78701", ""))
    assert "never wrote 78701" in s.talk.messages[-2]["content"]
    assert s.said == ["Which postcode?"] and shop.wrote == []


def test_an_address_in_arabic_digits_is_saved(shop):
    s, text = move(shop, finish("Changed.", ("change_address", PROCESSING)))
    s.talk.answer(text.replace("78701", "٧٨٧٠١"))
    assert shop.wrote == [("address", 286)]


def test_an_address_that_the_agent_copies_in_arabic_digits_is_saved(shop):
    s, text = move(shop, finish("Changed.", ("change_address", PROCESSING)), address=NEW.replace("78701", "٧٨٧٠١"))
    s.talk.answer(text)
    assert shop.order(PROCESSING)["address"] == f"{NEW}, USA"


def test_an_order_that_was_sent_meanwhile_keeps_its_address(shop):
    s, text = move(shop, finish("Sorry."))
    ask_shop, reads = shop.ask, []

    def sent_after_the_first_look(ability, **inputs):
        reads.append(ability)
        if reads.count("orders-query") == 2:
            shop.orders[286] = order(286, "completed", 0)
        return ask_shop(ability, **inputs)

    shop.ask = sent_after_the_first_look
    s.talk.answer(text)
    assert reads.count("orders-query") == 2 and shop.wrote == []


def test_nothing_is_changed_after_the_agent_has_finished(shop):
    s, text = move(shop)
    last = s.talk.model.replies[2]["choices"][0]["message"]
    last["tool_calls"] = finish("Bye.")["choices"][0]["message"]["tool_calls"] + last["tool_calls"]
    assert s.talk.answer(text) is True
    assert s.said == ["Bye."] and shop.wrote == []


@pytest.mark.parametrize("ability", ["products-query", "orders-query", "order-refunds-query"])
def test_when_the_shop_fails_a_person_gets_the_chat(shop, ability):
    shop.fail[ability] = ShopError("the database is down")
    did = send(bot(shop, *refund_steps(shop)), ask(shop))
    assert did[0] == ("status", "open") and "the database is down" in did[1][1] and len(did) == 2


def test_an_order_the_agent_has_no_rule_for_goes_to_a_person(shop):
    shop.orders[284]["status"] = "on-hold"
    did = send(bot(shop, *refund_steps(shop)), ask(shop))
    assert did[0] == ("status", "open") and "on-hold" in did[1][1] and len(did) == 2


# --- a person decides about a refund -----------------------------------------


# The model writes the message, and then reads it again to check what it says.
APPROVED = reply(text=f"Your refund of $80.00 for {ORDER} is approved."), reply(text="approved")
DENIED = reply(text=f"The shop cannot refund {ORDER}."), reply(text="refused")


def decide(b, text, chat=7, type="user", replies=None, **changes):
    """A person writes a private note, and the model tells the customer. Returns what the bot did because of it."""
    before = len(b.chatwoot.did)
    b.model.replies = list(replies or (DENIED if "deny" in text else APPROVED))
    REPLIES.extend(b.model.replies)
    b.receive(message(text, id=len(b.seen) + 1, status="open", private=True, message_type="outgoing",
                      sender={"type": type}, conversation={"id": chat, "status": "open"}) | changes)  # fmt: skip
    while not b.todo.empty():
        b.handle(*b.todo.get())
    return b.chatwoot.did[before:]


def test_the_model_tells_the_customer_what_a_person_decided(shop):
    b = waiting(shop)
    (_, said), _ = decide(b, f"approve {ORDER}", replies=[reply(text=f"تم قبول استرداد ٨٠ دولار للطلب {ORDER}"), reply(text="Approved.")])
    assert said == f"تم قبول استرداد ٨٠ دولار للطلب {ORDER}"
    system, customer = b.model.sent[-2]
    assert "approved" in system["content"] and "$80.00" in system["content"] and ask(shop) in customer["content"]
    assert ask(shop) not in str(b.model.sent[-1])  # the check does not see the customer's words


@pytest.mark.parametrize("wrong", [
    "Your refund is approved.", f"Your refund for {ORDER} is approved.", f"Your refund of $80.00 for {ORDER} is approved. It arrives in 5 days.", "",
    f"Your refund of $80.00 for {ORDER} is approved and goes to your card.",
])
def test_a_wrong_message_about_a_decision_is_written_again(shop, wrong):
    b = waiting(shop)
    assert decide(b, f"approve {ORDER}", replies=[reply(text=wrong), *APPROVED])[0] == ("say", f"Your refund of $80.00 for {ORDER} is approved.")
    first, second, _ = [seed for seed, _ in b.model.asked[-3:]]
    assert first != second  # the same seed would give the same text


@pytest.mark.parametrize("word, says, meaning, right", [
    ("deny", f"Your refund for {ORDER} is approved.", "approved", DENIED), ("approve", f"No refund of $80 for {ORDER}.", "refused", APPROVED),
    ("deny", f"About {ORDER}.", "unclear", DENIED), ("deny", f"Not {ORDER}.", "It is not approved, so refused", DENIED),
])
def test_a_message_that_says_the_opposite_is_never_sent(shop, word, says, meaning, right):
    b = waiting(shop)
    (_, said), _ = decide(b, f"{word} {ORDER}", replies=[reply(text=says), reply(text=meaning), *right])
    assert said == right[0]["choices"][0]["message"]["content"]


@pytest.mark.parametrize("word, wrote", [("approve", [("refund", 284, "80.00")]), ("deny", [])])
@pytest.mark.parametrize("replies", [[ModelError("off")], [reply(text="Hm.")] * 3])
def test_when_the_model_cannot_tell_the_customer_the_staff_is_asked_to(shop, word, wrote, replies):
    b = waiting(shop)
    ((kind, note),) = decide(b, f"{word} {ORDER}", replies=replies)
    assert kind == "note" and "has not been told" in note and shop.wrote == wrote
    assert [kind for kind, _ in decide(b, f"{word} {ORDER}")] == ["say", "note"] and shop.wrote == wrote


@pytest.mark.parametrize("text, right", [
    ("Your refund of $1,234.50 for #284 is approved.", True), ("تم قبول ١٬٢٣٤٫٥٠ دولار للطلب ٢٨٤", True),
    ("Your refund of 1234.5$ for order 284 is approved.", True), ("Your refund of $1234 for #284 is approved.", False),
    ("Your refund of $234.50 for #284 is approved.", False), ("Your refund of $1234.50 is approved.", False),
])
def test_the_amount_in_a_message_must_be_exact(text, right):
    assert _names(text, "#284", 123450) is right


@pytest.mark.parametrize("text, cents, right", [
    ("$284 for order #80", 8000, False), ("$284.80", 8000, False), ("$80.80 for #284", 8000, False),  # the right digits in the wrong places
    ("Order #284", 28400, False), ("$284 for #284", 28400, True), ("Order #284", None, True), ("$80 for #284", None, False),
])
def test_the_order_and_the_amount_are_told_apart(text, cents, right):
    assert _names(text, "#284", cents) is right


def waiting(shop, refunds=None):
    b = bot(shop, *refund_steps(shop), finish("A person will decide."), refunds=refunds)
    note = send(b, ask(shop))[0][1]
    assert f"approve {ORDER}" in note and f"deny {ORDER}" in note and shop.wrote == []
    return b


def test_an_approved_refund_is_recorded_once_and_the_customer_is_told(shop):
    b = waiting(shop)
    (kind, said), (_, note) = decide(b, f" Approve {ORDER} ")
    assert shop.wrote == [("refund", 284, "80.00")]
    assert "no money" in note and kind == "say" and "$80.00" in said and ORDER in said
    assert [kind for kind, _ in decide(b, f"approve {ORDER}")] == ["note"] and len(shop.wrote) == 1


@pytest.mark.parametrize("marks", ["`", "**", "_", "**`"])
def test_a_copy_of_the_command_with_its_formatting_counts(shop, marks):
    decide(waiting(shop), f"{marks}approve {ORDER}{marks[::-1]}")
    assert shop.wrote == [("refund", 284, "80.00")]


def test_a_denied_refund_is_not_made_and_cannot_be_asked_again(shop):
    b = waiting(shop)
    assert [kind for kind, _ in decide(b, f"deny {ORDER}")] == ["say", "note"]
    decide(b, f"approve {ORDER}")
    assert shop.wrote == []
    assert b.refunds.ask(8, ORDER, 8000, "again", "Please refund it")[0] == "no"


@pytest.mark.parametrize("changes", [
    {"type": "agent_bot"}, {"type": "contact"}, {"private": False}, {"message_type": "incoming"}, {"sender": None},
])
def test_only_a_private_note_by_a_person_can_approve(shop, changes):
    b = waiting(shop)
    assert decide(b, f"approve {ORDER}", **changes) == [] and shop.wrote == []


@pytest.mark.parametrize("text, chat", [(f"approve {ORDER} please", 7), ("approve", 7), (f"approve {OVER_LIMIT}", 7), (f"approve {ORDER}", 8)])
def test_an_unclear_or_misplaced_approval_only_gets_an_explanation(shop, text, chat):
    b = waiting(shop)
    assert [kind for kind, _ in decide(b, text, chat)] == ["note"] and shop.wrote == []


def test_other_notes_between_people_are_left_alone(shop):
    assert decide(waiting(shop), "I think we should approve this") == []


def test_an_order_that_changed_since_is_not_refunded(shop):
    b = waiting(shop)
    shop.orders[284]["total"] = "800.00"
    assert [kind for kind, _ in decide(b, f"approve {ORDER}")] == ["note"] and shop.wrote == []


def test_a_waiting_refund_survives_a_restart(shop, tmp_path):
    waiting(shop, Refunds(tmp_path / "refunds.db"))
    decide(bot(shop, refunds=Refunds(tmp_path / "refunds.db")), f"approve {ORDER}")
    assert shop.wrote == [("refund", 284, "80.00")]


@pytest.mark.parametrize("arrived", [True, False])
def test_after_a_lost_answer_the_shop_is_checked_before_trying_again(shop, arrived):
    b, create = waiting(shop), shop.order_refund_create

    def lost(**inputs):
        if arrived:
            create(**inputs)
        raise TimeoutError

    shop.order_refund_create = lost
    assert [kind for kind, _ in decide(b, f"approve {ORDER}")] == ["note"]  # the customer is not told yet
    assert [kind for kind, _ in decide(b, f"deny {ORDER}")] == ["note"]  # too late, it may have been made
    shop.order_refund_create = create
    assert [kind for kind, _ in decide(b, f"approve {ORDER}")] == ["say", "note"]
    assert shop.wrote == [("refund", 284, "80.00")]


def test_the_same_refund_asked_in_a_second_chat_moves_there(shop):
    b = waiting(shop)
    assert b.refunds.ask(8, ORDER, 8000, "again", "Please refund it")[0] == "waiting"
    assert [kind for kind, _ in decide(b, f"approve {ORDER}", chat=7)] == ["note"] and shop.wrote == []
    decide(b, f"approve {ORDER}", chat=8)
    assert shop.wrote == [("refund", 284, "80.00")]


def test_an_approved_refund_that_was_not_confirmed_can_move_to_a_second_chat(shop):
    b, create = waiting(shop), shop.order_refund_create
    shop.order_refund_create = lambda **_: (_ for _ in ()).throw(TimeoutError())
    decide(b, f"approve {ORDER}")
    shop.order_refund_create = create
    assert b.refunds.ask(8, ORDER, 8000, "again", "Please refund it")[0] == "waiting"
    assert [kind for kind, _ in decide(b, f"approve {ORDER}", chat=8)] == ["say", "note"]
    assert shop.wrote == [("refund", 284, "80.00")]


@pytest.mark.parametrize("word, wrote", [("approve", [("refund", 284, "80.00")]), ("deny", [])])
def test_a_decision_the_customer_was_not_told_about_can_be_repeated(shop, monkeypatch, word, wrote):
    b = waiting(shop)
    with monkeypatch.context() as broken:
        broken.setattr(b.chatwoot, "say", lambda *_: (_ for _ in ()).throw(URLError("off")))
        ((_, note),) = decide(b, f"{word} {ORDER}")
        assert "has not been told" in note
    assert [kind for kind, _ in decide(b, f"{word} {ORDER}")] == ["say", "note"] and shop.wrote == wrote


def test_a_refund_that_is_already_in_the_shop_is_not_denied(shop):
    b = waiting(shop)
    shop.order_refund_create(id=284, amount="80.00", reason="by hand", refund_payment=False, restock_items=False)
    ((kind, note),) = decide(b, f"deny {ORDER}")
    assert kind == "note" and "already refunded" in note
    assert [kind for kind, _ in decide(b, f"approve {ORDER}")] == ["say", "note"] and len(shop.wrote) == 1


def test_a_denial_is_not_told_while_the_shop_cannot_be_checked(shop):
    b = waiting(shop)
    shop.fail["orders-query"] = TimeoutError()
    ((kind, note),) = decide(b, f"deny {ORDER}")
    assert kind == "note" and "has not been told" in note


def test_after_the_customer_read_no_a_failed_note_does_not_open_the_refund_again(shop, monkeypatch):
    b = waiting(shop)
    with monkeypatch.context() as broken:
        broken.setattr(b.chatwoot, "note", lambda *_: (_ for _ in ()).throw(URLError("off")))
        assert [kind for kind, _ in decide(b, f"deny {ORDER}")] == ["say"]
    assert [kind for kind, _ in decide(b, f"approve {ORDER}")] == ["note"] and shop.wrote == []


def test_a_note_is_private_and_a_reply_is_not(monkeypatch):
    sent = []
    monkeypatch.setattr(Chatwoot, "_call", lambda self, path, body=None: sent.append((path, body)))
    Chatwoot("http://chat", 1, "key").note(7, "for the shop")
    Chatwoot("http://chat", 1, "key").say(7, "for the customer")
    assert sent == [("7/messages", {"content": "for the shop", "private": True}), ("7/messages", {"content": "for the customer"})]


def test_a_refund_that_the_shop_refuses_can_still_be_denied(shop):
    b = waiting(shop)
    shop.fail["order-refund-create"] = ShopError("not allowed")
    assert "not allowed" in decide(b, f"approve {ORDER}")[0][1]
    assert [kind for kind, _ in decide(b, f"deny {ORDER}")] == ["say", "note"] and shop.wrote == []


def test_a_refund_can_be_denied_when_the_order_changed_after_a_lost_answer(shop):
    b = waiting(shop)
    shop.fail["order-refund-create"] = TimeoutError()
    decide(b, f"approve {ORDER}")
    shop.orders[284]["total"] = "800.00"
    assert "has changed" in decide(b, f"approve {ORDER}")[0][1]
    assert [kind for kind, _ in decide(b, f"deny {ORDER}")] == ["say", "note"] and shop.wrote == []
