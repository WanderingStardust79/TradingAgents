"""Base adapter — uniform interface for all CLI subprocess wrappers.

The server hands each adapter an OpenAI Chat Completions `messages` list
(plus optional `tools`) and expects either:
- `{"content": "...text..."}` for a regular text response
- `{"tool_calls": [{"id": "...", "function": {"name": "...", "arguments": "{...json...}"}}]}`

Adapters handle all the CLI-specific quirks (flags, output parsing, multi-turn
serialization, JSON cleanup) internally. The server doesn't care which CLI is
behind the curtain.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
import uuid
from abc import ABC, abstractmethod
from typing import Any


class AdapterError(Exception):
    """Wraps subprocess failures so the server can return 5xx cleanly."""

    def __init__(self, message: str, *, status: int = 500):
        super().__init__(message)
        self.status = status


class BaseAdapter(ABC):
    """One adapter per CLI. Stateless — each chat() call spawns a fresh subprocess."""

    # Class-level identifiers; subclasses override.
    model_id: str = "base"
    cli_path: str = ""
    supports_tools: bool = True

    # ---------- Public surface ----------

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        *,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> dict[str, Any]:
        """Execute one round-trip against the CLI and return an OpenAI-shaped result.

        Result shape:
            {
              "content": str | None,
              "tool_calls": list | None,
              "finish_reason": "stop" | "tool_calls" | "length" | "error",
              "wall_clock_s": float,
              "raw_stdout": str,        # for debugging
              "raw_stderr": str,        # for debugging
            }
        """
        if tools and not self.supports_tools:
            raise AdapterError(
                f"{self.model_id} does not support tool calling. "
                f"Pick gemini-local or kimi-local for tool-using calls.",
                status=400,
            )

        start = time.time()
        prompt = self._build_prompt(messages, tools)
        argv = self._build_argv(prompt)
        stdout, stderr, returncode = self._run_subprocess(argv, prompt)
        elapsed = time.time() - start

        if returncode != 0:
            raise AdapterError(
                f"{self.model_id} CLI exited {returncode}: {stderr[:500]}",
                status=502,
            )

        content, tool_calls = self._parse_output(stdout, tools is not None)
        return {
            "content": content,
            "tool_calls": tool_calls,
            "finish_reason": "tool_calls" if tool_calls else "stop",
            "wall_clock_s": round(elapsed, 2),
            "raw_stdout": stdout,
            "raw_stderr": stderr,
        }

    # ---------- Hooks subclasses customize ----------

    @abstractmethod
    def _build_argv(self, prompt: str) -> list[str]:
        """Return the argv list for subprocess.run(). Subclass-specific flags."""

    def _build_prompt(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
    ) -> str:
        """Serialize OpenAI messages + tools into a single text prompt.

        Default implementation: render as labeled sections. Subclasses can
        override for CLI-specific framing (XML tags, etc.).
        """
        parts: list[str] = []

        # Tool definitions get injected first if present.
        if tools:
            parts.append(_render_tool_instructions(tools))

        # System messages collected first.
        sys_msgs = [m["content"] for m in messages if m.get("role") == "system" and m.get("content")]
        if sys_msgs:
            parts.append("# Instructions\n\n" + "\n\n".join(sys_msgs))

        # Then the rest of the conversation.
        history_parts: list[str] = []
        for m in messages:
            role = m.get("role", "")
            if role == "system":
                continue
            content = m.get("content") or ""
            if role == "user":
                history_parts.append(f"## User\n{content}")
            elif role == "assistant":
                tc = m.get("tool_calls") or []
                if tc:
                    history_parts.append(
                        "## Assistant (tool call)\n"
                        + json.dumps(
                            {
                                "tool": tc[0].get("function", {}).get("name", ""),
                                "args": _parse_args(tc[0].get("function", {}).get("arguments", "{}")),
                            }
                        )
                    )
                else:
                    history_parts.append(f"## Assistant\n{content}")
            elif role == "tool":
                history_parts.append(f"## Tool result\n{content}")
        if history_parts:
            parts.append("# Conversation\n\n" + "\n\n".join(history_parts))

        # Closing nudge — without this Claude often replies with a generic greeting.
        if tools:
            parts.append(
                "# Your task now\n\n"
                "Reply with EITHER (a) a tool call as JSON: "
                '`{"tool":"<name>","args":{...}}` — nothing else, no markdown fences, no preamble. '
                "OR (b) your final answer as prose. Decide based on whether you need more data."
            )
        else:
            parts.append("# Your task now\n\nProvide your response.")

        return "\n\n".join(parts)

    def _run_subprocess(
        self,
        argv: list[str],
        prompt: str,
    ) -> tuple[str, str, int]:
        """Spawn the CLI. Default: pass prompt as last argv element (per Phase 0)."""
        try:
            result = subprocess.run(
                argv,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=180,
            )
            return result.stdout, result.stderr, result.returncode
        except subprocess.TimeoutExpired as exc:
            raise AdapterError(f"{self.model_id} CLI timed out after 180s", status=504) from exc
        except FileNotFoundError as exc:
            raise AdapterError(f"{self.model_id} CLI not found: {self.cli_path}", status=500) from exc

    def _parse_output(
        self,
        stdout: str,
        expecting_tool_call: bool,
    ) -> tuple[str | None, list[dict] | None]:
        """Pull a tool call out of the response if one's there; else return text."""
        if not expecting_tool_call:
            return stdout.strip() or None, None

        # Try to find a JSON object with shape {"tool": "...", "args": {...}}
        # in the response. CLIs sometimes wrap in ```json ... ``` fences.
        cleaned = _strip_code_fences(stdout)
        tool_obj = _extract_tool_json(cleaned)
        if tool_obj is None:
            # No tool call detected — treat whole response as final text.
            return stdout.strip() or None, None

        tool_call = {
            "id": f"call_{uuid.uuid4().hex[:12]}",
            "type": "function",
            "function": {
                "name": tool_obj.get("tool", ""),
                "arguments": json.dumps(tool_obj.get("args", {})),
            },
        }
        return None, [tool_call]


# ---------- Helpers ----------

def _render_tool_instructions(tools: list[dict[str, Any]]) -> str:
    """Produce the system-prompt prefix that teaches the CLI to emit JSON tool calls."""
    lines = ["# Available tools",
             "",
             "You can call exactly one of these tools per turn, OR respond with final text.",
             "When calling a tool, respond with ONLY this JSON shape (no markdown fences, no preamble):",
             '',
             '    {"tool":"<tool_name>","args":{<key>:<value>,...}}',
             "",
             "Tool catalog:"]
    for t in tools:
        fn = t.get("function", {})
        name = fn.get("name", "")
        desc = fn.get("description", "")
        params = fn.get("parameters", {}).get("properties", {})
        param_lines = [f"    - `{k}` ({v.get('type','?')}): {v.get('description','')}"
                       for k, v in params.items()]
        lines.append(f"\n- **{name}**: {desc}")
        if param_lines:
            lines.extend(param_lines)
    return "\n".join(lines)


def _strip_code_fences(text: str) -> str:
    """Remove ```json ... ``` wrappers if present."""
    text = text.strip()
    if text.startswith("```"):
        # Drop first line (```json or ```) and last line (```)
        lines = text.split("\n")
        if len(lines) >= 2 and lines[-1].strip().startswith("```"):
            text = "\n".join(lines[1:-1])
        else:
            text = "\n".join(lines[1:])
    return text.strip()


def _extract_tool_json(text: str) -> dict[str, Any] | None:
    """Look for a {"tool": ..., "args": ...} JSON object in the text."""
    text = text.strip()

    # Direct parse — most common case when the CLI cooperated.
    try:
        obj = json.loads(text)
        if isinstance(obj, dict) and "tool" in obj and "args" in obj:
            return obj
    except json.JSONDecodeError:
        pass

    # Fallback: greedy regex for the first JSON object containing "tool":
    match = re.search(r'\{[^{}]*"tool"\s*:\s*"[^"]+"[^{}]*"args"\s*:\s*\{[^{}]*\}[^{}]*\}', text, re.DOTALL)
    if match:
        try:
            obj = json.loads(match.group(0))
            if "tool" in obj and "args" in obj:
                return obj
        except json.JSONDecodeError:
            return None
    return None


def _parse_args(arguments: str) -> dict[str, Any]:
    """Best-effort decode of a LangChain-style 'arguments' string into a dict."""
    if isinstance(arguments, dict):
        return arguments
    try:
        return json.loads(arguments)
    except (json.JSONDecodeError, TypeError):
        return {}
