"""Sends one chat request to any provider with an OpenAI-style API: Ollama, vLLM or a hosted one."""

import http.client
import itertools
import json
import ssl
import time
import urllib.error
import urllib.request


# Words in a provider's error that show it could not read the tool call the model wrote. The last two are Ollama's.
BROKEN_CALL = ("tool call", "tool_use_failed", "XML syntax error", "expected element type")

# The provider is overloaded or its limit is reached. It never looked at the request, so asking again is no second chance.
BUSY = (429, 502, 503, 504)
BUSY_WORDS = "DEGRADED function"  # NVIDIA says this with status 400
FIRST_WAIT, LONGEST_WAIT, MAX_WAIT = 5, 60, 600  # seconds
MAX_BYTES = 10_000_000
LOST = (TimeoutError, urllib.error.URLError, ConnectionError, http.client.IncompleteRead, ssl.SSLError)


class ModelError(Exception):
    """The provider failed. This says nothing about how good the model is."""


class Busy(ModelError):
    def __init__(self, message, wait):
        super().__init__(message)
        self.wait = wait


class RejectedOutput(Exception):
    """The provider could not use what the model wrote, or the conversation grew too long. The run failed."""


class Client:
    def __init__(self, base_url, model, api_key, settings, stall=None):
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.model = model
        self.api_key = api_key.strip()
        self.settings = settings
        self.stall = stall  # seconds without an answer after which a hosted request counts as lost

    def __call__(self, messages, tools, seed, timeout):
        """Return the provider's answer. Raises TimeoutError, ModelError or RejectedOutput.

        While the provider is busy, or lost the request, it waits and asks again. `waited` in the answer says how long that took,
        with the time of the failed requests.
        """
        waited = 0
        for attempt in itertools.count():
            asked = time.monotonic()
            try:
                answer = self._ask(messages, tools, seed, timeout)
            except Busy as busy:
                pause = busy.wait or min(FIRST_WAIT * 2**attempt, LONGEST_WAIT)
                waited += time.monotonic() - asked + pause
                if waited > MAX_WAIT:
                    raise
                time.sleep(pause)
            else:
                return {**answer, "waited": round(waited, 2)} if waited else answer

    def _ask(self, messages, tools, seed, timeout):
        body = {"model": self.model, "messages": messages, "tools": tools, "seed": seed, **self.settings}
        request = urllib.request.Request(
            self.url,
            json.dumps(body).encode(),
            {"Content-Type": "application/json"},
        )
        # An ordinary header would follow a redirect to another site and take the key with it.
        if self.api_key:
            request.add_unredirected_header("Authorization", f"Bearer {self.api_key}")
        try:
            with urllib.request.urlopen(request, timeout=min(timeout, self.stall or timeout)) as response:
                answer = json.loads(response.read(MAX_BYTES))
            answer["choices"][0]["message"]["role"]
            answer.pop("waited", None)  # only our own waiting may count
            return answer
        except urllib.error.HTTPError as error:
            try:
                text = error.read(MAX_BYTES).decode(errors="replace")
            except (OSError, http.client.HTTPException):
                text = ""
            if self.api_key:
                text = text.replace(self.api_key, "***")
            message = f"HTTP {error.code}: {text[:500]}"
            if error.code in BUSY or BUSY_WORDS in text:
                wait = error.headers.get("Retry-After") or ""
                raise Busy(message, int(wait[:9]) if wait.isdecimal() else 0) from error
            its_own_fault = error.code in (400, 413, 422) or any(words in text for words in BROKEN_CALL)
            raise (RejectedOutput if its_own_fault else ModelError)(message) from error
        except LOST as error:
            reason = getattr(error, "reason", error)  # a failure while connecting comes wrapped
            timed_out = isinstance(reason, TimeoutError)
            if self.stall and (self.stall < timeout or not timed_out):
                raise Busy(f"The request got lost: {type(reason).__name__}", 0) from error
            if timed_out:
                raise TimeoutError from error
            raise ModelError(f"Cannot reach the provider: {reason}") from error
        except (OSError, http.client.HTTPException, ValueError, KeyError, IndexError, TypeError) as error:
            # Only the type: the text of some of these errors contains the key.
            raise ModelError(f"Unreadable answer: {type(error).__name__}") from error
