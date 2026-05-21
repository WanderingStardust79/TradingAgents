"""Kimi CLI adapter — fastest tool-calling backend.

Per Phase 0 findings:
- `kimi --print --prompt "<p>" --output-format text --final-message-only` works (~9s)
- Emits clean JSON when asked, no preamble
- Session-resume via `-r <id>` works cleanly. We don't use it yet (stateless mode
  is simpler and the analyst calls are single-shot anyway).
- `--final-message-only` strips intermediate "thinking" output so we get a clean
  single block back.
"""
from __future__ import annotations

from .base import BaseAdapter


class KimiAdapter(BaseAdapter):
    model_id = "kimi-local"
    cli_path = r"C:\Users\mattb\.local\bin\kimi.exe"
    supports_tools = True

    def _build_argv(self, prompt: str) -> list[str]:
        return [
            self.cli_path,
            "--print",
            "--prompt", prompt,
            "--output-format", "text",
            "--final-message-only",
            "--yolo",  # auto-approve internal tool prompts
        ]
