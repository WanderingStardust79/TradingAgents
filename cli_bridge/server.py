"""FastAPI server — exposes OpenAI Chat Completions over subprocess CLIs.

Run with:
    cd C:\\Users\\mattb\\TradingAgents
    uv run python -m cli-bridge

TradingAgents talks to this via the existing `ollama` provider lane:
    OLLAMA_BASE_URL=http://localhost:8765/v1
    TRADINGAGENTS_DEEP_THINK_LLM=claude-local
    TRADINGAGENTS_QUICK_THINK_LLM=kimi-local   (or gemini-local)
"""
from __future__ import annotations

import logging
import time
import uuid
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .adapters import ADAPTERS, AdapterError

logger = logging.getLogger("cli-bridge")

app = FastAPI(
    title="cli-bridge",
    description="OpenAI Chat Completions ↔ local AI CLIs (claude / gemini / kimi)",
    version="0.1.0",
)


# ============ OpenAI request/response models (minimal) ============

class ChatMessage(BaseModel):
    role: str
    content: str | list[dict] | None = None
    name: str | None = None
    tool_calls: list[dict] | None = None
    tool_call_id: str | None = None


class ChatCompletionRequest(BaseModel):
    model: str
    messages: list[ChatMessage]
    tools: list[dict] | None = None
    tool_choice: Any | None = None  # accepted but currently ignored — adapters always decide
    temperature: float | None = None
    max_tokens: int | None = None
    stream: bool | None = False  # streaming not yet implemented; ignored


class ChatChoice(BaseModel):
    index: int = 0
    message: dict
    finish_reason: str


class ChatCompletionResponse(BaseModel):
    id: str
    object: str = "chat.completion"
    created: int
    model: str
    choices: list[ChatChoice]
    usage: dict = Field(default_factory=lambda: {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0})
    system_fingerprint: str | None = None


# ============ Endpoints ============

@app.get("/v1/models")
def list_models():
    """Discovery endpoint — TradingAgents' webui probes this to populate the dropdown."""
    return {
        "object": "list",
        "data": [
            {
                "id": model_id,
                "object": "model",
                "created": int(time.time()),
                "owned_by": "local-cli",
                "supports_tools": cls.supports_tools,
            }
            for model_id, cls in ADAPTERS.items()
        ],
    }


@app.post("/v1/chat/completions", response_model=ChatCompletionResponse)
def chat_completions(req: ChatCompletionRequest):
    """Main dispatch — route to the right CLI adapter based on `req.model`."""
    if req.stream:
        # Out of scope for now. Could be added by streaming SSE from a subprocess pipe.
        raise HTTPException(status_code=400, detail="stream=true not supported yet")

    adapter_cls = ADAPTERS.get(req.model)
    if adapter_cls is None:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown model '{req.model}'. Available: {list(ADAPTERS)}",
        )

    adapter = adapter_cls()
    # Convert messages to plain dicts for the adapter.
    msgs = [m.model_dump(exclude_none=False) for m in req.messages]

    try:
        result = adapter.chat(
            messages=msgs,
            tools=req.tools,
            max_tokens=req.max_tokens,
            temperature=req.temperature,
        )
    except AdapterError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Adapter %s crashed", req.model)
        raise HTTPException(status_code=500, detail=f"Adapter crash: {exc}") from exc

    # Shape an OpenAI Chat Completions response.
    message: dict = {"role": "assistant"}
    if result.get("tool_calls"):
        message["content"] = None
        message["tool_calls"] = result["tool_calls"]
    else:
        message["content"] = result.get("content", "")

    return ChatCompletionResponse(
        id=f"chatcmpl-{uuid.uuid4().hex[:24]}",
        created=int(time.time()),
        model=req.model,
        choices=[ChatChoice(
            index=0,
            message=message,
            finish_reason=result.get("finish_reason", "stop"),
        )],
        system_fingerprint=f"cli-bridge/{req.model}/{result.get('wall_clock_s', 0)}s",
    )


@app.get("/health")
def health():
    return {"status": "ok", "adapters": list(ADAPTERS)}


# Friendlier root for browser clicks.
@app.get("/")
def root():
    return JSONResponse({
        "name": "cli-bridge",
        "endpoints": ["/v1/models", "/v1/chat/completions", "/health"],
        "adapters": list(ADAPTERS),
    })
