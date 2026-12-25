"""Sends one chat request to any provider with an OpenAI-style API: Ollama, vLLM or Groq."""

import http.client
import json
import urllib.error
import urllib.request


# Words in a provider's error that show it could not read the tool call the model wrote. The last two are Ollama's.
BROKEN_CALL = ("tool call", "tool_use_failed", "XML syntax error", "expected element type")


class ModelError(Exception):
    """The provider failed. This says nothing about how good the model is."""


class RejectedOutput(Exception):
    """The provider could not use what the model wrote, or the conversation grew too long. The run failed."""


class Client:
    def __init__(self, base_url, model, api_key, settings):
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.model = model
        self.api_key = api_key.strip()
        self.settings = settings

    def __call__(self, messages, tools, seed, timeout):
        """Return the provider's answer. Raises TimeoutError, ModelError or RejectedOutput."""
        body = {"model": self.model, "messages": messages, "tools": tools, "seed": seed, **self.settings}
        request = urllib.request.Request(
            self.url,
            json.dumps(body).encode(),
            {"Content-Type": "application/json"},
        )
        # An ordinary header would follow a redirect to another site and take the key with it.
        request.add_unredirected_header("Authorization", f"Bearer {self.api_key}")
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                answer = json.loads(response.read())
            answer["choices"][0]["message"]["role"]
            return answer
        except urllib.error.HTTPError as error:
            text = error.read().decode(errors="replace")
            if self.api_key:
                text = text.replace(self.api_key, "***")
            its_own_fault = error.code in (400, 413, 422) or any(words in text for words in BROKEN_CALL)
            raise (RejectedOutput if its_own_fault else ModelError)(f"HTTP {error.code}: {text[:500]}") from error
        except TimeoutError:
            raise
        except urllib.error.URLError as error:
            if isinstance(error.reason, TimeoutError):
                raise TimeoutError from error
            raise ModelError(f"Cannot reach the provider: {error.reason}") from error
        except (OSError, http.client.HTTPException, ValueError, KeyError, IndexError, TypeError) as error:
            # Only the type: the text of some of these errors contains the key.
            raise ModelError(f"Unreadable answer: {type(error).__name__}") from error
