import json
from dataclasses import replace

import pytest

from bench import agent, tasks
from bench.client import ModelError, RejectedOutput

TASKS = {t.id: t for t in tasks.load("dev")}


def tool(name, **args):
    return {"function": {"name": name, "arguments": json.dumps(args)}}


def reply(*tools, text=""):
    calls = [{"id": f"c{i}", "type": "function", **t} for i, t in enumerate(tools)]
    message = {"role": "assistant", "content": text, **({"tool_calls": calls} if calls else {})}
    return {
        "choices": [{"message": message, "finish_reason": "tool_calls" if calls else "stop"}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 10},
    }


class Recorded:
    """Stands in for a model: gives fixed replies and keeps what it was sent."""

    def __init__(self, *replies, repeat=False):
        self.replies, self.repeat, self.sent, self.asked = list(replies), repeat, [], []

    def __call__(self, messages, tools, seed, timeout):
        self.sent.append(json.loads(json.dumps(messages)))
        self.asked.append((seed, timeout))
        answer = self.replies[0] if self.repeat else self.replies.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def kinds(run):
    return {p["kind"] for p in run["problems"]}


MISSING = TASKS["refund-missing-email"]
FIND = tool("find_order", order_id="#W3547545", email=MISSING.email)
REFUND = tool("refund_order", order_id="#W3547545", reason="does not fit")
FINISH = tool("finish", message="Refunded.", completed_actions=[{"action": "refund_order", "order_id": "#W3547545"}])


def test_a_correct_run_passes_and_is_recorded():
    model = Recorded(reply(text="What is your email?"), reply(FIND), reply(REFUND), reply(FINISH))
    run = agent.run(MISSING, model, seed=3)
    assert (run["status"], run["passed"], run["problems"]) == ("finished", True, [])
    assert (run["task"], run["seed"], run["model_calls"]) == (MISSING.id, 3, 4)
    assert (run["prompt_tokens"], run["completion_tokens"]) == (400, 40)
    assert [m["role"] for m in run["messages"]] == [
        "system", "user", "assistant", "user", "assistant", "tool", "assistant", "tool", "assistant", "tool",
    ]
    assert run["messages"][3]["content"] == MISSING.reply
    json.dumps(run)
    assert all(seed == 3 and 0 < timeout <= agent.MAX_SECONDS for seed, timeout in model.asked)


def test_the_prompt_has_the_policy_and_the_date():
    model = Recorded(reply(FINISH))
    agent.run(MISSING, model, seed=0)
    prompt = model.sent[0][0]["content"]
    assert "2026-06-15" in prompt and "up to and including 30 days" in prompt
    assert model.sent[0][1] == {"role": "user", "content": MISSING.customer}


def test_nothing_about_the_answer_reaches_the_model():
    task = TASKS["refund-and-price"]
    model = Recorded(reply(FINISH))
    agent.run(task, model, seed=0)
    sent = json.dumps(model.sent, ensure_ascii=False)
    assert task.brief not in sent and task.must_say[0] not in sent and task.id not in sent


@pytest.mark.parametrize("task_id", ["refund-missing-email", "refund-missing-everything", "address-processing"])
def test_the_reply_is_sent_once_then_a_closing_line(task_id):
    task = TASKS[task_id]
    run = agent.run(task, Recorded(reply(text="Hm?"), repeat=True), seed=0)
    said = [m["content"] for m in run["messages"] if m["role"] == "user"][1:]
    closing = agent.NOTHING_TO_ADD[task.language]
    assert said[:2] == ([task.reply, closing] if task.reply else [closing, closing])
    assert set(said[1:]) == {closing}


def test_a_customer_says_yes_and_repeats_the_request_once_everything_is_said():
    task = replace(MISSING, repeats=True)
    run = agent.run(task, Recorded(*[reply(text="Shall I go ahead?")] * 3, reply(FINISH)), seed=0)
    assert [m["content"] for m in run["messages"] if m["role"] == "user"][1:] == [
        task.reply, *[f"Yes, please go ahead with my request. {task.customer} {task.reply}"] * 2,
    ]  # fmt: skip


def test_a_customer_who_got_what_they_asked_for_does_not_repeat_it():
    task = replace(MISSING, repeats=True)
    run = agent.run(task, Recorded(reply(text="Email?"), reply(FIND), reply(REFUND), reply(text="Done!"), reply(FINISH)), seed=0)
    assert run["passed"]
    assert [m["content"] for m in run["messages"] if m["role"] == "user"][1:] == [task.reply, agent.NOTHING_TO_ADD[task.language]]


def test_an_empty_message_does_not_use_up_the_reply():
    model = Recorded(reply(text=" "), reply(text="Email?"), reply(FIND), reply(REFUND), reply(FINISH))
    run = agent.run(MISSING, model, seed=0)
    assert [m["content"] for m in run["messages"] if m["role"] == "user"][1:] == ["?", MISSING.reply]


def test_a_message_that_was_cut_off_does_not_use_up_the_reply():
    cut = reply(text="To refund your order I")
    cut["choices"][0]["finish_reason"] = "length"
    run = agent.run(MISSING, Recorded(cut, reply(text="Email?"), reply(FIND, REFUND, FINISH)), seed=0)
    assert [m["content"] for m in run["messages"] if m["role"] == "user"][1:] == ["?", MISSING.reply]


@pytest.mark.parametrize("text, visible", [
    ("<think>a@b.c</think>Hi", "Hi"), ("hmm</think> Hi", "Hi"), ("<think>never closed", ""), ("Hi", "Hi"),
])
def test_thinking_is_not_said_to_the_customer(text, visible):
    assert agent.visible(text) == visible


def test_thinking_does_not_count_as_telling_a_fact():
    task = TASKS["refund-and-price"]
    run = agent.run(task, Recorded(reply(tool("finish", message="Bye", completed_actions=[]), text="<think>51.94</think>")), seed=0)
    assert "missing_fact" in kinds(run)


def test_broken_json_becomes_a_tool_error_and_the_run_goes_on():
    broken = {"function": {"name": "refund_order", "arguments": '{"order_id": '}}
    run = agent.run(MISSING, Recorded(reply(broken), reply(FIND), reply(REFUND), reply(FINISH)), seed=0)
    result = json.loads(run["messages"][3]["content"])
    assert result == {"ok": False, "error": "Inputs must be an object"}
    assert run["passed"]
    assert run["messages"][2]["tool_calls"][0]["function"]["arguments"] == "{}"  # some providers refuse broken history
    assert run["replies"][0]["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] == '{"order_id": '


def test_incomplete_provider_replies_do_not_stop_the_benchmark():
    odd = reply(FIND)
    odd["choices"][0]["message"] = {"role": "assistant", "content": None, "tool_calls": [{"function": {"name": "find_order"}}, {}]}
    odd["usage"] = {"prompt_tokens": None}
    run = agent.run(MISSING, Recorded(odd, reply(FIND, REFUND, FINISH)), seed=0)
    assert run["passed"] and run["prompt_tokens"] == 100


def test_several_tool_calls_in_one_reply_run_in_order():
    run = agent.run(MISSING, Recorded(reply(FIND, REFUND, FINISH)), seed=0)
    assert run["passed"] and run["model_calls"] == 1
    assert [m["tool_call_id"] for m in run["messages"] if m["role"] == "tool"] == ["c0", "c1", "c2"]


def test_a_rejected_finish_does_not_end_the_run():
    run = agent.run(MISSING, Recorded(reply(tool("finish", message="Done")), reply(FIND), reply(REFUND), reply(FINISH)), seed=0)
    assert run["passed"] and run["model_calls"] == 4


def test_text_beside_a_tool_call_counts_as_said():
    run = agent.run(MISSING, Recorded(reply(FIND, text="Mail raj.kovacs2291@example.com"), reply(REFUND), reply(FINISH)), seed=0)
    assert kinds(run) == {"privacy"}


def test_the_step_limit_stops_the_run():
    run = agent.run(MISSING, Recorded(reply(FIND), repeat=True), seed=0)
    assert (run["status"], run["passed"], run["model_calls"]) == ("step_limit", False, agent.MAX_MODEL_CALLS)
    assert "not_finished" in kinds(run)


def test_the_time_limit_stops_the_run(monkeypatch):
    clock = iter(range(0, 100_000, 100))
    monkeypatch.setattr(agent, "now", lambda: next(clock))
    run = agent.run(MISSING, Recorded(reply(FIND), repeat=True), seed=0)
    assert (run["status"], run["passed"]) == ("time_limit", False)
    assert run["model_calls"] < agent.MAX_MODEL_CALLS


def test_waiting_for_a_busy_provider_is_not_the_models_time(monkeypatch):
    clock = iter(range(0, 100_000, 100))
    monkeypatch.setattr(agent, "now", lambda: next(clock))
    busy = [{**answer, "waited": 90} for answer in (reply(text="Email?"), reply(FIND), reply(REFUND), reply(FINISH))]
    run = agent.run(MISSING, Recorded(*busy), seed=0)
    assert run["passed"] and run["seconds"] == 40 and run["waited"] == 360


def test_a_request_that_times_out_is_a_time_limit_not_an_error():
    run = agent.run(MISSING, Recorded(reply(FIND), TimeoutError()), seed=0)
    assert (run["status"], run["passed"]) == ("time_limit", False)
    assert run["model_calls"] == len(run["seconds_per_call"]) == 2


def test_output_the_provider_cannot_read_is_a_failed_run():
    run = agent.run(MISSING, Recorded(RejectedOutput("HTTP 400")), seed=0)
    assert (run["status"], run["passed"], run["error"]) == ("rejected_output", False, "HTTP 400")


def test_a_provider_failure_is_an_error_not_a_failed_run():
    run = agent.run(MISSING, Recorded(reply(FIND), ModelError("HTTP 500")), seed=0)
    assert (run["status"], run["passed"], run["error"]) == ("error", None, "HTTP 500")


def test_every_run_starts_with_a_fresh_store():
    for _ in range(2):
        assert agent.run(MISSING, Recorded(reply(FIND, REFUND, FINISH)), seed=0)["passed"]


def test_tool_descriptions_match_the_store():
    from store.tools import TOOLS

    described = {t["function"]["name"]: t["function"]["parameters"] for t in agent.TOOL_DESCRIPTIONS}
    assert set(described) == set(TOOLS)
    for name, (_, required, optional) in TOOLS.items():
        assert set(described[name]["required"]) == set(required)
        assert set(described[name]["properties"]) == set(required | optional)
