"""Model providers. MUFFIN is model-agnostic: an agent only needs a `complete(system, prompt) -> str`."""
from __future__ import annotations

import math
from numbers import Real
from typing import Any, Callable

Completer = Callable[[str, str], str]


class AnthropicCompleter:
    """Calls the Anthropic Messages API. Requires `pip install muffin-ai[llm]` and ANTHROPIC_API_KEY.

    Note: written against the public SDK interface; not exercised against the live API in this repo's tests.
    """

    def __init__(
        self,
        model: str = "claude-sonnet-5-5",
        max_tokens: int = 1024,
        timeout: float = 30.0,
        max_retries: int = 2,
    ) -> None:
        if not isinstance(model, str) or not model.strip():
            raise ValueError("model must be a non-empty string")
        if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or max_tokens < 1:
            raise ValueError("max_tokens must be a positive integer")
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, Real)
            or not math.isfinite(timeout)
            or timeout <= 0
        ):
            raise ValueError("timeout must be a finite number greater than zero")
        if isinstance(max_retries, bool) or not isinstance(max_retries, int) or max_retries < 0:
            raise ValueError("max_retries must be a non-negative integer")

        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover
            raise ImportError("Install the LLM extra: pip install 'muffin-ai[llm]'") from exc
        # reads ANTHROPIC_API_KEY from the environment
        self._client: Any = anthropic.Anthropic(timeout=float(timeout), max_retries=max_retries)
        self._model: str = model
        self._max_tokens: int = max_tokens

    def __call__(self, system: str, prompt: str) -> str:
        msg = self._client.messages.create(
            model=self._model,
            max_tokens=self._max_tokens,
            system=system,
            messages=[{"role": "user", "content": prompt}],
        )
        if getattr(msg, "stop_reason", None) == "max_tokens":
            raise ValueError(
                f"model reply was truncated at max_tokens={self._max_tokens}"
            )
        return "".join(block.text for block in msg.content if getattr(block, "type", "") == "text")
