"""The shop's support agent, behind the chat box of Chatwoot, an open-source support inbox.

Chatwoot sends each message here, signed. The agent answers with the bot's own key, which can write in a
chat but cannot read the inbox. The model runs on this computer, so the agent answers only while this runs.
When it does not, Chatwoot gives the chat to a person by itself.

    docker compose -f live/compose.yaml up -d
    uv run --env-file .env.live python -m live.bot
"""

import hashlib
import hmac
import json
import os
import queue
import re
import threading
import time
import traceback
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request, urlopen

from langfuse import Langfuse

from bench.client import Client
from live.chat import NOT_ANSWERED, Conversation, write_decision
from live.refunds import Refunds
from live.shop import ShopError, WooCommerce

PORT = 8100
MAX_BODY = 1_000_000
MAX_TEXT = 4_000
MAX_AGE = 300  # seconds. An older message could be a copy that someone sends again
DECISION = re.compile(r"(approve|deny) (#[0-9]{1,15})", re.IGNORECASE)
NO_TEXT = "[The customer sent a file without any text. You cannot open files.]"  # for the model, which writes the answer


class TakenOver(Exception):
    """A person at the shop answers this chat now."""


class Chatwoot:
    """The few things the bot's key may do in a chat."""

    def __init__(self, url, account, token):
        self.url, self.token = f"{url}/api/v1/accounts/{account}/conversations", token

    def _call(self, path, body=None):
        request = Request(
            f"{self.url}/{path}", json.dumps(body).encode() if body else None,
            {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"},
        )
        with urlopen(request, timeout=10) as reply:
            return json.loads(reply.read() or "{}")

    def status(self, chat):
        return self._call(chat)["status"]

    def set_status(self, chat, status):
        self._call(f"{chat}/toggle_status", {"status": status})

    def typing(self, chat, state):
        self._call(f"{chat}/toggle_typing_status", {"typing_status": state})

    def say(self, chat, text):
        self._call(f"{chat}/messages", {"content": text})

    def note(self, chat, text):
        """Only the people at the shop see a note."""
        self._call(f"{chat}/messages", {"content": text, "private": True})


class Bot:
    """Answers one message at a time, which suits one model on one graphics chip."""

    def __init__(self, model, langfuse, chatwoot, shop, refunds, writer=None):
        self.model, self.langfuse, self.chatwoot, self.shop, self.refunds = model, langfuse, chatwoot, shop, refunds
        self.writer = writer or model  # writes about a person's decision
        self.todo = queue.Queue()
        self.seen = set()  # messages, because Chatwoot may send one twice
        self.open = {}  # chat: its conversation. shortcut: a restart forgets them, save them if that starts to matter
        self.needs_person = set()

    def receive(self, event):
        """Put a customer's message or a person's decision in the queue. Chatwoot waits 5 seconds at most, so nothing slow happens here."""
        if event.get("event") == "conversation_status_changed" and event["status"] != "pending":
            self.todo.put((event["id"], None))
        if event.get("event") != "message_created" or event["id"] in self.seen:
            return
        chat, text = event["conversation"], (event["content"] or "")[:MAX_TEXT]
        if event["private"]:
            text = re.sub(r"[`*_]", "", text)  # a copied command keeps its formatting, such as **approve #123**
            by_person = event["message_type"] == "outgoing" and (event.get("sender") or {}).get("type") == "user"
            decision = by_person and text.lower().split()[:1] in (["approve"], ["deny"])
        else:
            decision = False
        if decision or not event["private"] and event["message_type"] == "incoming" and chat["status"] == "pending":
            self.seen.add(event["id"])
            self.todo.put((chat["id"], text, decision))

    def work(self):
        while True:
            self.handle(*self.todo.get())

    def handle(self, chat, text, decision=False):
        """Answer one message. `None` means that the chat is no longer the agent's."""
        if text is None:
            return self._close(chat)
        if decision:
            try:
                return self._decide(chat, text)
            except Exception:
                return traceback.print_exc()  # the refund keeps its state, so the person can write the note again
        try:
            self._answer(chat, text)
        except TakenOver:
            self._close(chat)
        except Exception as error:
            traceback.print_exc()
            self._close(chat)
            try:
                self.chatwoot.set_status(chat, "open")  # first, because it is what brings a person
                why = error if isinstance(error, ShopError) else type(error).__name__
                self.chatwoot.note(chat, f"A customer needs a person. The agent failed: {why}. If it was changing an order, check that order in the shop. {NOT_ANSWERED}")
            except Exception:
                traceback.print_exc()  # one chat that cannot be reached must not stop the others

    def _answer(self, chat, text):
        def say(text):
            if self.chatwoot.status(chat) != "pending":
                raise TakenOver
            self.chatwoot.say(chat, text)
            self.chatwoot.typing(chat, "off")

        status = self.chatwoot.status(chat)
        if status == "resolved":  # the agent closed the chat while this message was on its way
            self.chatwoot.set_status(chat, "pending")
        elif status != "pending":
            raise TakenOver
        self.chatwoot.typing(chat, "on")
        if chat in self.open and self.open[chat].today != date.today():
            self._close(chat)  # the policy counts days, and this conversation counted them yesterday
        if chat not in self.open:
            self.open[chat] = self._start(chat, say)
        over = self.open[chat].answer(text if text.strip() else NO_TEXT)
        # The status changes last: once the chat is with a person, the agent may not write in it any more.
        if chat in self.needs_person:
            self._close(chat)
            self.chatwoot.set_status(chat, "open")
        elif over:
            self._close(chat)
            wrote_again = any(next_chat == chat and decision != [True] for next_chat, _, *decision in list(self.todo.queue))
            if not wrote_again:
                self.chatwoot.set_status(chat, "resolved")

    def _start(self, chat, say):
        def tell_shop(text):
            self.needs_person.add(chat)
            self.chatwoot.note(chat, text)

        def pay_back(order_id, cents, reason):
            answer, why = self.refunds.ask(chat, order_id, cents, reason, self.open[chat].helper.heard)
            refund = f"Refund of ${cents / 100:.2f} for {order_id}"
            if answer == "waiting":  # told here, because the agent may forget to hand over
                tell_shop(f"{refund} is within the policy and waits for you. Write only `approve {order_id}` or `deny {order_id}` in a private note.")
            elif answer == "human":
                tell_shop(f"{refund} needs a look: {why}.")
            return answer, why

        return Conversation(self.shop, date.today(), self.model, pay_back, say, tell_shop, self.langfuse)

    def _decide(self, chat, text):
        """Do what a person wrote in a private note. The amount comes from the saved refund and never from the note."""
        note, match = lambda text: self.chatwoot.note(chat, text), DECISION.fullmatch(text.strip())
        if not match:
            return note("To decide about a refund, write only `approve` or `deny` and the order number, like `approve #123`.")
        word, order_id = match[1].lower(), match[2]
        refund = self.refunds.waiting(chat, order_id)
        if not refund:
            return note(f"No refund of {order_id} waits for a decision in this chat.")
        state, cents, reason, words = refund
        amount = f"${cents / 100:.2f}"
        if word == "deny":
            if state == "approved":
                return note(f"This refund was already approved. Write `approve {order_id}` again to check whether it was made.")
            try:
                order = self.shop.order(order_id)
            except Exception as error:
                traceback.print_exc()
                return note(f"The shop could not be checked: {type(error).__name__}. The customer has not been told. Write `deny {order_id}` again.")
            if order and order["refunded"]:
                return note(f"The shop has already refunded {order_id}. The customer has not been told. Write `approve {order_id}` to tell them.")
            return self._tell(chat, words, order_id, cents, "denied", f"The refund of {order_id} is denied")
        try:
            order = self.shop.order(order_id)
            if not order or not order["refunded"]:
                if not order or (order["status"], order["total_cents"]) != ("delivered", cents):
                    self.refunds.set(order_id, "waiting")
                    return note(f"{order_id} has changed since the customer asked. Nothing was refunded.")
                self.refunds.set(order_id, "approved")
                try:
                    self.shop.refund(order_id, cents, reason)
                except ShopError:
                    self.refunds.set(order_id, "waiting")  # the shop said no, so a person may still deny it
                    raise
        except Exception as error:
            traceback.print_exc()
            why = error if isinstance(error, ShopError) else type(error).__name__
            return note(f"The shop did not confirm the refund of {order_id}: {why}. Write `approve {order_id}` again. I check first whether it was made.")
        self._tell(chat, words, order_id, cents, "done", f"The refund of {amount} for {order_id} is recorded in the shop. No payment company is connected, so no money moved")

    def _tell(self, chat, words, order_id, cents, state, note):
        """The model tells the customer what a person decided. The state changes only then, so a note that did not work can be written again."""
        word = "approve" if state == "done" else "deny"
        try:
            self.chatwoot.say(chat, write_decision(self.writer, self.langfuse, words, order_id, cents, state == "done"))
        except Exception as error:
            traceback.print_exc()
            return self.chatwoot.note(chat, f"{note}. But the customer has not been told: {type(error).__name__}. Check that the model runs and write `{word} {order_id}` again.")
        self.refunds.set(order_id, state)  # before the note, because the customer already knows
        self.chatwoot.note(chat, f"{note}.")

    def _close(self, chat):
        self.needs_person.discard(chat)
        if conversation := self.open.pop(chat, None):
            conversation.conn.close()


def is_signed(secret, headers, body):
    """Only Chatwoot knows the secret, so nobody else can send the agent a message."""
    stamp = headers.get("X-Chatwoot-Timestamp", "")
    right = "sha256=" + hmac.new(secret.encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    signed = hmac.compare_digest(headers.get("X-Chatwoot-Signature", "").encode(), right.encode())
    return signed and abs(time.time() - int(stamp)) <= MAX_AGE


def serve(bot, secret, port=PORT):
    if not secret:
        raise SystemExit("CHATWOOT_BOT_SECRET is empty, so anyone could sign a message.")

    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def do_POST(self):
            size = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(size) if 0 <= size <= MAX_BODY else b""
            signed = is_signed(secret, self.headers, body)
            if signed:
                bot.receive(json.loads(body))
            self.send_response(200 if signed else 401)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main():
    langfuse = Langfuse()
    provider = os.environ["MODEL_BASE_URL"], os.environ["MODEL_NAME"], os.environ.get("MODEL_API_KEY", "")
    settings = json.loads(os.environ.get("MODEL_SETTINGS", "{}"))
    model = Client(*provider, settings)
    writer = Client(*provider, {**settings, "reasoning_effort": "none"})  # with thinking, one sentence took over two minutes
    chatwoot = Chatwoot(os.environ["CHATWOOT_URL"], os.environ["CHATWOOT_ACCOUNT"], os.environ["CHATWOOT_BOT_TOKEN"])
    shop = WooCommerce(os.environ["SHOP_URL"], os.environ["SHOP_USER"], os.environ["SHOP_KEY"])
    shop.products()  # stop now, not at the first customer, if the shop cannot be reached
    bot = Bot(model, langfuse, chatwoot, shop, Refunds(), writer)
    serve(bot, os.environ["CHATWOOT_BOT_SECRET"])
    print("The agent is running. Press Ctrl+C to stop it.")
    try:
        bot.work()
    except KeyboardInterrupt:
        pass
    finally:
        langfuse.shutdown()


if __name__ == "__main__":
    main()
