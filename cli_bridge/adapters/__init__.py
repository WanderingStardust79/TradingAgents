"""CLI subprocess adapters.

Each adapter wraps one local AI CLI (claude / gemini / kimi) and exposes a
uniform `chat()` interface so the FastAPI server can route OpenAI-shaped
requests to the right binary.
"""
from .base import BaseAdapter, AdapterError
from .claude import ClaudeAdapter
from .gemini import GeminiAdapter
from .kimi import KimiAdapter

# Registry: model name → adapter class. The server uses this for both
# /v1/models discovery and per-request dispatch.
ADAPTERS: dict[str, type[BaseAdapter]] = {
    "claude-local": ClaudeAdapter,
    "gemini-local": GeminiAdapter,
    "kimi-local":   KimiAdapter,
}

__all__ = ["BaseAdapter", "AdapterError", "ADAPTERS",
           "ClaudeAdapter", "GeminiAdapter", "KimiAdapter"]
