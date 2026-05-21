"""Claude CLI adapter — synthesis only (no tool calls).

Per Phase 0 findings:
- `claude -p` works for single-prompt text generation (~8s for haiku, ~20-40s for sonnet)
- `--json-schema` segfaults on Windows. Avoid.
- `--input-format stream-json` segfaults on Windows. Avoid.
- Claude refuses prompt-engineered fake tool calls regardless of system-prompt override.

Result: Claude is the *deep-think synthesis* backend. Pass it a fully serialized
context (analyst reports etc.) and ask for reasoning over text. Never bind tools.
"""
from __future__ import annotations

from .base import BaseAdapter


class ClaudeAdapter(BaseAdapter):
    model_id = "claude-local"
    # The native .exe at .local/bin is faster (~7s vs ~12s) and doesn't suffer
    # the Windows pipe-swallowing bug that affects the npm .cmd shim when run
    # under subprocess (exit 0xC0000005). The .cmd works from a TTY but not
    # programmatically — see Phase 0 / smoke-test notes.
    cli_path = r"C:\Users\mattb\.local\bin\claude.exe"
    supports_tools = False  # see module docstring

    # Claude model alias chosen at the CLI level. "sonnet" gives strong reasoning;
    # change to "opus" for the heaviest decisions or "haiku" for speed-critical paths.
    cli_model = "sonnet"

    def _build_argv(self, prompt: str) -> list[str]:
        return [
            self.cli_path,
            "-p",
            "--model", self.cli_model,
            "--output-format", "text",
            prompt,
        ]
