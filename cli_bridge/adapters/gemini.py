"""Gemini CLI adapter — supports tool calls via prompt-engineered JSON.

Per Phase 0 findings:
- `gemini -p "<prompt>" -o text` works (~12s warm, slower on first call)
- Emits clean JSON when asked, no markdown fences, no preamble
- Gemini CLI auto-explores its working directory before answering (it's designed
  for coding workflows). Run from a NEUTRAL cwd (a tmp dir with no source) so
  it doesn't index our repo on every call. Without this, calls take 30s+ instead
  of 12s.
- `--session-id` + `-r <id>` enables multi-turn but cold-start session creation
  takes ~3 minutes; we use stateless single-prompt mode + serialize history into
  the prompt body (BaseAdapter handles that).
"""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from .base import BaseAdapter, AdapterError


# Persistent empty scratch dir for Gemini's workspace scanning. Created on first
# use and reused — cheaper than tempfile.mkdtemp() per request.
_SCRATCH_DIR: Path | None = None


def _scratch_cwd() -> str:
    global _SCRATCH_DIR
    if _SCRATCH_DIR is None or not _SCRATCH_DIR.exists():
        _SCRATCH_DIR = Path(tempfile.gettempdir()) / "cli-bridge-gemini-scratch"
        _SCRATCH_DIR.mkdir(exist_ok=True)
    return str(_SCRATCH_DIR)


class GeminiAdapter(BaseAdapter):
    model_id = "gemini-local"
    cli_path = r"C:\Users\mattb\AppData\Roaming\npm\gemini.cmd"
    supports_tools = True

    def _build_argv(self, prompt: str) -> list[str]:
        # `--approval-mode plan` puts gemini in read-only mode so its internal
        # workspace tools never fire. Combined with running from an empty
        # scratch directory, this keeps each call as a pure LLM text round-trip.
        return [
            self.cli_path,
            "-p", prompt,
            "-o", "text",
            "--approval-mode", "plan",
        ]

    def _run_subprocess(self, argv: list[str], prompt: str) -> tuple[str, str, int]:
        """Override to inject a neutral cwd. Gemini scans its workspace
        otherwise; this avoids that 20-30s tax on every call."""
        try:
            result = subprocess.run(
                argv,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=180,
                cwd=_scratch_cwd(),
            )
            return result.stdout, result.stderr, result.returncode
        except subprocess.TimeoutExpired as exc:
            raise AdapterError(f"{self.model_id} CLI timed out after 180s", status=504) from exc
        except FileNotFoundError as exc:
            raise AdapterError(f"{self.model_id} CLI not found: {self.cli_path}", status=500) from exc
