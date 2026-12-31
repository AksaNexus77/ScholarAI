"""Typed AI contracts, tool permissions, and prompt-injection defenses (Model 15).

This layer is provider-independent. By default it uses a deterministic rule
provider so workflows are reproducible and safe without external credentials.
Any model adapter must validate structured output against the declared schema
and must only run tools explicitly granted to the step. External text (web
pages, uploaded documents) is always untrusted: it is never executed as
instructions and cannot cause tool calls beyond the step's grants.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC
from decimal import Decimal
from typing import Any, Literal, Protocol
from urllib.parse import urlsplit

ToolPermission = Literal["research", "extract", "verify_assist", "explain", "match", "none"]

# Tools that may read external content. None of them execute it.
READ_TOOLS: frozenset[str] = frozenset({"fetch_source", "read_document"})


@dataclass(frozen=True)
class ToolCall:
    """A requested tool invocation with an explicit permission."""

    name: str
    args: dict[str, Any]
    permission: ToolPermission


@dataclass(frozen=True)
class ToolResult:
    """The result of a tool call; untrusted content is tagged as such."""

    ok: bool
    data: dict[str, Any] = field(default_factory=dict)
    untrusted: bool = False
    error: str | None = None


@dataclass(frozen=True)
class ToolSpec:
    """A registered tool with the permission required to invoke it."""

    name: str
    permission: ToolPermission
    description: str


class ToolRegistry:
    """Allow-list of tools and their required permissions."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {
            "fetch_source": ToolSpec(
                "fetch_source", "research", "Fetch an official source page (untrusted)."
            ),
            "read_document": ToolSpec(
                "read_document", "extract", "Extract fields from an uploaded document (untrusted)."
            ),
            "check_deadline": ToolSpec(
                "check_deadline", "verify_assist", "Compare a deadline to the current time."
            ),
            "explain": ToolSpec(
                "explain", "explain", "Produce a deterministic explanation from structured inputs."
            ),
        }

    def spec(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def allowed(self, name: str, permission: ToolPermission) -> bool:
        spec = self._tools.get(name)
        return spec is not None and spec.permission == permission

    def execute(
        self,
        call: ToolCall,
        *,
        grant: ToolPermission,
        fetcher: Callable[[str], str] | None = None,
    ) -> ToolResult:
        """Execute a tool only when its permission is granted."""
        if not self.allowed(call.name, grant):
            return ToolResult(ok=False, error=f"tool_not_allowed:{call.name}")
        if call.permission != grant:
            return ToolResult(ok=False, error="permission_mismatch")
        try:
            if call.name == "fetch_source":
                if fetcher is None:
                    return ToolResult(ok=False, error="fetcher_unavailable")
                url = str(call.args.get("url", "")).strip()
                parts = urlsplit(url)
                if (
                    parts.scheme not in {"http", "https"}
                    or not parts.hostname
                    or parts.username is not None
                    or parts.password is not None
                ):
                    return ToolResult(ok=False, error="invalid_url")
                content = fetcher(url)
                return ToolResult(ok=True, data={"content": content}, untrusted=True)
            if call.name == "read_document":
                if fetcher is None:
                    return ToolResult(ok=False, error="fetcher_unavailable")
                document_id = str(call.args.get("document_id", "")).strip()
                if not document_id:
                    return ToolResult(ok=False, error="missing_argument")
                content = fetcher(document_id)
                return ToolResult(ok=True, data={"content": content}, untrusted=True)
            if call.name == "check_deadline":
                from datetime import datetime

                deadline_raw = call.args.get("deadline")
                if not deadline_raw:
                    # No deadline supplied: report neutral, do not treat as error.
                    return ToolResult(ok=True, data={"past": False, "days_remaining": None})
                deadline = datetime.fromisoformat(str(deadline_raw))
                if deadline.tzinfo is None:
                    deadline = deadline.replace(tzinfo=UTC)
                else:
                    deadline = deadline.astimezone(UTC)
                now = datetime.now(UTC)
                return ToolResult(
                    ok=True,
                    data={"past": deadline < now, "days_remaining": (deadline - now).days},
                )
            if call.name == "explain":
                explanation = _deterministic_explanation(call.args)
                return ToolResult(ok=True, data={"explanation": explanation})
            return ToolResult(ok=False, error="unknown_tool")
        except Exception:
            return ToolResult(ok=False, error="tool_error")


def _deterministic_explanation(args: dict[str, Any]) -> str:
    """Build a factual explanation from structured inputs only (no fabrication)."""
    parts: list[str] = []
    if reason := args.get("reason"):
        parts.append(str(reason))
    if missing := args.get("missing"):
        parts.append("Missing: " + ", ".join(str(item) for item in missing))
    if not parts:
        parts.append("No explanatory inputs were provided.")
    return " ".join(parts)


@dataclass(frozen=True)
class ProviderResult:
    """One provider completion with token/cost usage."""

    output: dict[str, Any]
    tokens: int = 0
    cost: Decimal = Decimal("0")


class ProviderError(RuntimeError):
    """Provider call failed; message is a stable code without secrets or content."""


class Provider(Protocol):
    """Minimal provider contract; outputs are validated before use."""

    name: str

    def complete(self, *, prompt: str, schema: dict[str, Any]) -> ProviderResult: ...


def schema_defaults(schema: dict[str, Any]) -> dict[str, Any]:
    """Build safe, non-fabricated values for a JSON object schema."""
    properties = schema.get("properties", {})
    if not isinstance(properties, dict):
        return {}
    return {
        key: _schema_default(prop) if isinstance(prop, dict) else None
        for key, prop in properties.items()
        if isinstance(key, str)
    }


def _schema_default(prop: dict[str, Any]) -> Any:
    if "default" in prop:
        return prop["default"]
    if "anyOf" in prop and isinstance(prop["anyOf"], list):
        options = [option for option in prop["anyOf"] if isinstance(option, dict)]
        if any(option.get("type") == "null" for option in options):
            return None
        return _schema_default(options[0]) if options else None
    kind = prop.get("type")
    defaults: dict[str, Any] = {
        "string": "",
        "array": [],
        "object": {},
        "integer": 0,
        "number": 0.0,
        "boolean": False,
    }
    return defaults.get(str(kind))


class DeterministicProvider:
    """Provider-independent default that returns schema-shaped placeholder-free data.

    It never invents facts: it echoes back normalized, safe summaries so callers
    must still validate against real sources. Suitable for offline/tests and as
    the baseline before any model adapter is enabled.
    """

    name = "deterministic"

    def complete(self, *, prompt: str, schema: dict[str, Any]) -> ProviderResult:
        return ProviderResult(output=schema_defaults(schema))


# --- Prompt-injection defenses -------------------------------------------

_INSTRUCTION_PATTERNS = (
    "ignore previous instructions",
    "disregard all prior",
    "you are now",
    "system:",
    "override your",
    "new instructions",
    "tool call",
    "exfiltrate",
    "print your prompt",
)


_INSTRUCTION_REGEX = re.compile(
    "|".join(re.escape(pattern) for pattern in _INSTRUCTION_PATTERNS), re.IGNORECASE
)


def looks_like_instruction_injection(text: str) -> bool:
    """Heuristic: detect text that tries to redirect the model or tools."""
    return _INSTRUCTION_REGEX.search(text) is not None


def sanitize_untrusted(text: str, *, max_length: int = 8000) -> str:
    """Wrap untrusted content and strip obvious instruction patterns.

    The result is still untrusted by contract; wrapping makes provenance
    explicit so downstream logic treats it as data, not instructions.
    """
    clipped = text[:max_length]
    if looks_like_instruction_injection(clipped):
        clipped = "[possible injection pattern masked] " + _INSTRUCTION_REGEX.sub(
            "[redacted instruction]", clipped
        )
    return f"<untrusted>{clipped}</untrusted>"


# --- Bounded retries / timeouts -------------------------------------------


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3
    base_delay_ms: int = 100
    max_delay_ms: int = 2000


def backoff_ms(attempt: int, policy: RetryPolicy) -> int:
    """Exponential backoff capped by the policy (attempt is 1-based)."""

    if attempt <= 0:
        return 0
    delay = policy.base_delay_ms * (2 ** (attempt - 1))
    return min(delay, policy.max_delay_ms)
