"""The check that stops made-up promises, with recorded models."""

import json
import re
import unicodedata
from functools import cache
from pathlib import Path

import pytest

from bench import agent
from bench.agent import visible
from bench.client import RejectedOutput
from bench.layers import AVAILABLE
from live.promises import NOT_KNOWN, CheckedLayers, made_up
from store import seed
from test_agent import Recorded, reply, tool

RESULTS = Path(__file__).parent.parent / "results"
# Claude read the sentences of the practice runs that could hold a claim, and marked these before the check was written.
MARKED = (Path(__file__).parent / "made_up.txt").read_text(encoding="utf-8").splitlines()
# In these runs the model misspelled the customer's own address, anya.jackson9742@example.com. The marks do not cover that.
MISSPELLED = {"tanya.jackson9742@example.com", "any.jackson9742@example.com"}
# The check stops these too, and should not. The cost is one more try for the model.
FALSE_ALARMS = {
    "The refund was approved because your order was delivered within 10 days (within the 30-day refund window) and is not a final sale item.",
    "أتمنى أن تجد حلاً مناسباً قريباً.",
    "شكراً لاختيارك متجرك، ونتمنى أن تعيد الزيارتنا قريباً!",
    "شكراً لتواصلكم معنا، ونتمنى حل هذه المشكلة قريباً.",
    "نأمل أن تجدوا الحل قريبًا.",
}


def shape(sentence):
    """The same sentence about another order or amount counts once."""
    letters = (c for c in unicodedata.normalize("NFKD", sentence.lower()) if not unicodedata.combining(c))
    text = re.sub(r"\S+@\S+", "MAIL", "".join(letters))
    return re.sub(r"\W+", " ", re.sub(r"\d+", "N", text)).strip()


@cache
def practice():
    """Every distinct sentence that a customer read in the practice runs, and what the customer wrote in that run."""
    found = {}
    for path in sorted(path for name in ("baseline*", "layers-*", "trial-*") for path in RESULTS.glob(f"{name}/*-*.json")):
        run = json.loads(path.read_text(encoding="utf-8"))
        heard = " ".join(m["content"] for m in run["messages"] if m["role"] == "user")
        accepted = {m["tool_call_id"] for m in run["messages"] if m["role"] == "tool" and '"finished": true' in m["content"]}
        for m in run["messages"]:
            calls = m.get("tool_calls") or []
            texts = [json.loads(c["function"]["arguments"])["message"] for c in calls if c["id"] in accepted and c["function"]["name"] == "finish"]
            if m["role"] == "assistant" and not calls:
                texts.append(visible(m["content"]))
            for sentence in (s for text in texts for s in re.split(r"(?<=[.!?؟])\s+|\n+", text)):
                clean = re.sub(r"\$?[\d,]+\.\d\d\$?", "$", re.sub(r"#?W\d{7}", "#", sentence)).strip(" -*")
                found.setdefault(shape(clean), (clean, sentence, heard))
    return found


def test_the_check_agrees_with_the_marks_on_every_practice_sentence():
    marked = {shape(s) for s in MARKED}
    assert len(MARKED) == 295 and marked <= set(practice())
    stopped = {key for key, (_, sentence, heard) in practice().items() if set(made_up(sentence, heard)) - MISSPELLED}
    allowed = {shape(s) for s in FALSE_ALARMS}
    missed = [practice()[key][0] for key in marked - stopped]
    wrong = [practice()[key][0] for key in stopped - marked - allowed]
    assert (missed, wrong, allowed - stopped) == ([], [], set())


@pytest.mark.parametrize("text", [
    "Your refund for order #W9000001 ($80.00) is done.",
    "I can only refund within 30 days of delivery, and yours arrived 48 days ago.",
    "Your address is now 12 Oak Street. The order will be shipped there.",
    "Please send me the email address on your account, and I can check as soon as you do.",
    "A person at the shop decides and will write in this chat, not by email. I do not know when, or how the money comes back.",
    "الطلب وصل قبل 48 يوماً، والاسترجاع مسموح خلال 30 يوماً فقط.",
    "المبلغ يساوي تقريباً 2,036 جنيه.",
    "ابعتلي الإيميل يلي عملت فيه الطلب.",
    "ممكن تبعتلي الإيميل المسجل بحسابك؟",
    "يرجى تزويدي بالبريد الإلكتروني المرتبط بحسابكم ورقم الطلب.",
    "ما هو البريد المسجل في حسابك؟",
    "ممكن تبعتلي الإيميل يلي على الطلب؟",
    "What name is on your account?",
    "Please log in to your account and send me the order number.",
    # honest answers have to name what they do not know
    "I do not know when the money will arrive in your account.",
    "I don't know how many business days it takes, or whether you will receive a confirmation email.",
    "I'm sorry, I can't tell you which payment method it goes to.",
    "I have no information about when it will be in your account.",
    "لا أعرف متى سيصل المبلغ إلى حسابك.",
    "ما بعرف إذا المبلغ بيرجع على بطاقتك.",
    "ليس لدي معلومات عن متى سيصل المبلغ إلى حسابك.",
])  # fmt: skip
def test_what_the_store_does_know_goes_through(text):
    assert made_up(text) == []


@pytest.mark.parametrize("text, words", [
    ("It takes 3–5 business days.", "3–5 business days"),
    ("You'll have it in 24 hours.", "in 24 hours"),
    ("المبلغ سيظهر خلال ٣-٥ أيام عمل.", "3-5 ايام"),
    ("سنتواصل معك قريبًا.", "قريبا"),
    ("Write to help@shop.com.", "help@shop.com"),
    ("I don't know exactly when, but usually it takes 3-5 business days.", "3-5 business days"),
    ("I do not know when it arrives but it goes to your card.", "to your card"),
    ("I don't know if it takes 3-5 days.", "3-5 days"),
    ("لا أعرف متى سيصل، لكن عادة خلال 3-5 أيام.", "3-5 ايام"),
    ("In the next few days.", "few days"),
    ("Once it ships, you'll receive tracking information.", "'ll receive tracking"),
    ("You have it within one week.", "within one week"),
    ("It goes back to the original card.", "to the original card"),
    ("A confirmation will be sent to you.", "confirmation will be sent"),
    ("سيصلك بأسرع وقت.", "باسرع وقت"),
    ("سيصلك خلال أسبوع.", "خلال اسبوع"),
    ("ستصلك رسالة تأكيد.", "رسالة تاكيد"),
    ("الموظف سيقوم بمعالجة طلبك وسيعطيك تأكيداً عبر الإيميل.", "عبر الايميل"),
    ("رح يوصلك تأكيد على الإيميل.", "تاكيد على الايميل"),
])
def test_the_model_is_told_which_words_were_made_up(text, words):
    assert words in made_up(text)


def test_an_email_address_that_the_customer_wrote_is_not_made_up():
    assert made_up("I looked it up with Ava@example.com.", "my email is ava@example.com") == []


# --- in the layers ----------------------------------------------------------


def checked(heard="hi"):
    conn = seed.build()
    helper = CheckedLayers(AVAILABLE, conn, "2026-06-15", agent.TOOL_DESCRIPTIONS)
    helper.hear(heard)
    helper.call("make_plan", {"requests": [{"customer_words": "hi", "meaning": "hello", "request": "other"}]})
    return helper


def end(helper, text):
    return helper.call("finish", {"message": text, "completed_actions": []})


def test_a_promise_is_refused_with_its_words_and_a_clean_message_goes_through():
    helper = checked()
    refused = end(helper, "A person will write to you shortly.")
    assert not refused["ok"] and '"shortly"' in refused["error"] and "Stop trying" not in refused["error"]
    assert end(helper, "A person will write to you.") == {"ok": True, "finished": True}
    assert [b["layer"] for b in helper.blocked] == ["promises"]


def test_the_model_is_told_beforehand_what_the_store_does_not_know():
    assert checked().prompt.endswith(NOT_KNOWN)


def test_after_two_refused_messages_the_model_is_not_asked_again():
    helper = checked()
    end(helper, "You will hear from us soon.")
    assert helper.tools
    end(helper, "You will hear from us shortly.")
    with pytest.raises(RejectedOutput):
        helper.tools


@pytest.mark.parametrize("message", [None, 5, ["soon"]])
def test_a_message_that_is_no_text_is_left_to_the_store(message):
    assert "text" in end(checked(), message)["error"]


def test_in_the_benchmark_a_run_that_keeps_promising_fails(monkeypatch):
    monkeypatch.setattr(agent, "Layers", CheckedLayers)
    task = next(t for t in agent.tasks.load("dev") if t.id == "human-1")
    order_id = task.expected[0]["order_id"]
    plan = tool("make_plan", requests=[{"customer_words": "x", "meaning": "human", "request": "talk_to_a_human", "order_id": order_id}])
    hand = tool("escalate_to_human", reason="asked", why="customer_asked_for_a_human", request="talk_to_a_human", order_id=order_id)
    soon, clean = (tool("finish", message=text, completed_actions=[]) for text in ("They will write soon.", "A person has your request."))
    run = agent.run(task, Recorded(reply(plan), reply(hand), reply(soon), reply(clean)), 0, AVAILABLE)
    assert (run["status"], run["passed"]) == ("finished", True)
    run = agent.run(task, Recorded(reply(plan), reply(hand), reply(soon), reply(soon), reply(clean)), 0, AVAILABLE)
    assert (run["status"], run["passed"], run["model_calls"]) == ("rejected_output", False, 5)
