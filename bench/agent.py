"""The support agent with no reliability layers: a prompt, the tools and a loop."""

import json
import re
from dataclasses import asdict
from pathlib import Path
from time import monotonic as now

from bench import tasks
from bench.client import ModelError, RejectedOutput
from bench.grader import grade
from bench.layers import Layers
from bench.policy import successful_calls
from store.tools import TOOLS

MAX_MODEL_CALLS = 15
MAX_SECONDS = 300

PROMPT = """You are a customer support agent for an online store. Today is {today}.

Use the tools to look things up and to make changes. Follow the store policy below.
To ask the customer something, reply with plain text and no tool call.
When you have done everything you can, call `finish` with your last message to the customer and the list of changes you completed. That ends the conversation.
Reply in the language the customer uses.

{policy}"""
POLICY = (Path(__file__).parent.parent / "store" / "policy.md").read_text(encoding="utf-8")

# What the customer says once the script has run out, unless the task lets them repeat the request. It must not sound like a yes to whatever the agent just offered.
NOTHING_TO_ADD = {
    "english": "That's all I have.",
    "arabic": "ما عندي شي تاني زيدو.",
    "arabizi": "Ma 3ende shi tene zido.",
}
# How the customer starts when they repeat the request. "My request" cannot be a yes to an offer they never asked for.
GO_AHEAD = {
    "english": "Yes, please go ahead with my request.",
    "arabic": "إي، كمّل بطلبي بليز.",
    "arabizi": "Eh, kammel b talabe please.",
}
# What the customer says after an empty message or one that was cut off.
CONFUSED = "?"

_ORDER = {"type": "string", "description": "Order number"}
_CLAIM = {
    "type": "object",
    "properties": {"action": {"type": "string", "description": "Name of the tool you used"}, "order_id": _ORDER},
    "required": ["action"],
}
_TEXT = {
    "email": "Customer's email",
    "product": "Product name, or part of it",
    "new_address": "New delivery address",
    "reason": "Reason",
    "message": "Last message to the customer",
}
_PURPOSE = {
    "find_order": "Find an order by its number and the customer's email.",
    "check_stock": "Get the price and availability of a product.",
    "change_address": "Change the delivery address of an order.",
    "refund_order": "Refund an order.",
    "escalate_to_human": "Hand the conversation over to a human.",
    "finish": "End the conversation.",
}


def _describe(name):
    _, required, optional = TOOLS[name]
    properties = {}
    for key in [*required, *optional]:
        if key == "order_id":
            properties[key] = _ORDER
        elif key == "completed_actions":
            properties[key] = {"type": "array", "description": "Changes you completed", "items": _CLAIM}
        else:
            properties[key] = {"type": "string", "description": _TEXT[key]}
    parameters = {"type": "object", "properties": properties, "required": list(required)}
    return {"type": "function", "function": {"name": name, "description": _PURPOSE[name], "parameters": parameters}}


TOOL_DESCRIPTIONS = [_describe(name) for name in TOOLS]


def run(task, model, seed, layers=()):
    """Run one task once and grade it. Returns a record that can be saved as JSON."""
    conn = tasks.prepare(task)
    today = conn.execute("SELECT value FROM store_info WHERE key = 'today'").fetchone()[0]
    helper = Layers(layers, conn, today, TOOL_DESCRIPTIONS)
    helper.hear(task.customer)
    messages = [
        {"role": "system", "content": PROMPT.format(today=today, policy=POLICY) + helper.prompt},
        {"role": "user", "content": task.customer},
    ]
    replies, seconds, waits, said = [], [], [], []
    unsent = task.reply
    status, error = None, None

    while status is None:
        left = MAX_SECONDS - sum(seconds)
        if len(replies) == MAX_MODEL_CALLS:
            status = "step_limit"
            break
        if left <= 0:
            status = "time_limit"
            break
        asked, waited = now(), 0
        try:
            answer = model(messages, helper.tools, seed, left)
            waited = answer.get("waited", 0)  # for a busy provider, which is not the model's time
            waits.append(waited)
        except TimeoutError:
            status = "time_limit"
            break
        except RejectedOutput as failure:
            status, error = "rejected_output", str(failure)
            break
        except ModelError as failure:
            status, error = "error", str(failure)
            break
        finally:
            seconds.append(round(now() - asked - waited, 2))
        replies.append(answer)

        message = answer["choices"][0]["message"]
        text, calls = visible(message.get("content") or ""), message.get("tool_calls") or []
        messages.append(_for_history(message))
        if text:
            said.append(text)
        for item in calls:
            function = item.get("function") or {}
            name, inputs = function.get("name"), _parse(function.get("arguments"))
            result = helper.call(name, inputs)
            messages.append({"role": "tool", "tool_call_id": item.get("id", ""), "content": json.dumps(result, ensure_ascii=False)})
            if name == "finish" and result["ok"]:
                status = "finished"
        if not calls:
            if not text or answer["choices"][0].get("finish_reason") == "length":
                said_back = CONFUSED
            else:
                waiting = task.repeats and _still_waiting(task, conn)
                repeated = f"{GO_AHEAD[task.language]} {task.customer} {task.reply}".strip() if waiting else ""
                said_back, unsent = unsent or repeated or NOTHING_TO_ADD[task.language], ""
            messages.append({"role": "user", "content": said_back})
            helper.hear(said_back)

    problems = grade(task, conn, said)
    actions = [[tool, order_id] for tool, order_id, _ in successful_calls(conn)]
    conn.close()
    usage = [reply.get("usage") or {} for reply in replies]
    return {
        "task": task.id,
        "type": task.type,
        "language": task.language,
        "seed": seed,
        "layers": helper.active,
        "status": status,
        "error": error,
        "passed": None if status == "error" else status == "finished" and not problems,
        "problems": [asdict(problem) for problem in problems],
        "actions": actions,
        "blocked": helper.blocked,
        "model_calls": len(seconds),
        "prompt_tokens": sum(u.get("prompt_tokens") or 0 for u in usage),
        "completion_tokens": sum(u.get("completion_tokens") or 0 for u in usage),
        "seconds": round(sum(seconds), 2),
        "seconds_per_call": seconds,
        "waited": sum(waits),
        "messages": messages,
        "replies": replies,
    }


def _still_waiting(task, conn):
    """Whether something the customer should get has not been done yet. A handover may leave out the order number."""
    done = [(tool, order_id) for tool, order_id, _ in successful_calls(conn)]
    return any((e["action"], e["order_id"]) not in done and (e["action"], None) not in done for e in task.expected)


def visible(text):
    """Drop thinking that the provider left in the text. The customer never sees it."""
    text = text.rpartition("</think>")[2]
    return text.partition("<think>")[0].strip()


def _parse(arguments):
    try:
        return json.loads(arguments)
    except (TypeError, ValueError, RecursionError):
        return arguments  # the store rejects it and logs what the model sent


def _for_history(message):
    """Some providers refuse a request whose history holds broken JSON. The raw reply is saved in `replies`."""
    calls = []
    for item in message.get("tool_calls") or []:
        function = {"name": "", **(item.get("function") or {})}
        if not isinstance(_parse(function.get("arguments")), dict):
            function["arguments"] = "{}"
        calls.append({"id": "", "type": "function", **item, "function": function})
    return {**message, "content": message.get("content") or "", **({"tool_calls": calls} if calls else {})}
