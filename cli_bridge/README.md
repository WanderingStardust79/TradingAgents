# cli_bridge

A local FastAPI proxy that exposes **OpenAI Chat Completions** over **local AI CLI subprocesses**. Lets [TradingAgents](https://github.com/TauricResearch/TradingAgents) (or any OpenAI-compatible client) use the `claude`, `gemini`, or `kimi` CLIs as LLM backends — running on your existing subscriptions, **zero API spend**.

Custom code on the `mattb/main` branch of Matt's fork. Not part of upstream TradingAgents.

## Why this exists

Matt has Claude Pro, Gemini Pro, and Kimi subscriptions but doesn't want to also pay API token fees. All three CLIs authenticate via OAuth against the user's subscription. This proxy lets LangChain-based projects (which always speak HTTP) route through those CLIs as if they were OpenAI endpoints.

Pattern follows [Paperclip AI](https://github.com/paperclipai/paperclip)'s `claude_local` / `gemini_local` adapter shape, but exposed as an OpenAI-compatible HTTP server so TradingAgents can hit it via its existing `ollama` provider lane (no upstream-tracked code touched).

## Quick start

```powershell
# From the TradingAgents repo root
cd C:\Users\mattb\TradingAgents

# Start the bridge on :8765
uv run python -m cli_bridge

# In another terminal — point TradingAgents at it
$env:OLLAMA_BASE_URL = "http://localhost:8765/v1"
$env:TRADINGAGENTS_LLM_PROVIDER = "ollama"
$env:TRADINGAGENTS_DEEP_THINK_LLM = "claude-local"
$env:TRADINGAGENTS_QUICK_THINK_LLM = "kimi-local"

uv run streamlit run webui.py
# or
uv run python run_brkb.py
```

The same `.env` settings persist across runs — see `../.env`.

## Models exposed

`GET /v1/models` returns:

| Model id | CLI binary | Tools? | Wall-clock (typical) | Use for |
|---|---|---|---|---|
| `claude-local` | `claude.exe` (Code v2.1.147) | ❌ | 7-15s | Synthesis: research manager, trader, PM. Strongest reasoning. |
| `gemini-local` | `gemini.cmd` (CLI v0.41.2) | ✅ | 24-30s | Tool-using analysts (slower but works). |
| `kimi-local`   | `kimi.exe` (Moonshot CLI) | ✅ | 15-16s | **Tool-using analysts (recommended).** Fastest tool-call backend. |

## Architecture

```
TradingAgents (LangChain ChatOpenAI)
        │
        │ POST /v1/chat/completions   (OpenAI format)
        ▼
   cli_bridge (FastAPI on :8765)
        │
        │ subprocess.run([cli, -p, prompt, ...])
        ▼
  claude.exe / gemini.cmd / kimi.exe
        │
        │ OAuth login (your subscription)
        ▼
  Anthropic / Google / Moonshot servers
```

Each chat completion = one subprocess spawn. Stateless: no session persistence between requests; the full message history is serialized into the prompt body per call (see `adapters/base.py: _build_prompt`).

## Tool calling

Gemini and Kimi cooperate: the bridge injects a system-prompt prefix describing the tool schema and asking for a JSON response, then parses the response. The OpenAI-format `tool_calls` array is reconstructed for LangChain.

Claude refuses to emit fake tool calls even with `--system-prompt` override — that's deliberate safety training. So `claude-local` is hard-coded `supports_tools=False` and the bridge returns HTTP 400 if you try to bind tools to it. The right pairing is:

- **Quick-think (analysts, tool-heavy)** → `kimi-local` (or `gemini-local`)
- **Deep-think (synthesis, text-only)** → `claude-local`

That maps cleanly onto TradingAgents' existing config keys.

## Known gotchas

1. **Claude CLI's npm shim (`claude.cmd`) swallows stdout when called via subprocess on Windows** (exit `0xC0000005`). The adapter uses the native `claude.exe` at `.local/bin/` instead. If you see "claude-local CLI exited 3221225477", that's the symptom of falling back to the wrong path.
2. **Claude CLI's `--json-schema` flag segfaults on Windows.** We don't use it.
3. **Claude CLI's `--input-format stream-json` mode segfaults on Windows.** We serialize multi-turn history into a single text prompt instead.
4. **Gemini CLI scans its working directory before answering** — designed for coding workflows. The adapter spawns it in a neutral temp directory (`%TEMP%\cli-bridge-gemini-scratch`) to skip that scan. Without this, every call took 30s+ instead of 24s.
5. **Gemini has a ~24s wall-clock floor** even for trivial prompts. Just CLI startup overhead. Use Kimi where speed matters.
6. **All adapters are stateless** — no caching, no session pooling. Each call = full spawn. With ~15 calls per ticker on TradingAgents defaults, plan for 4-8 min/ticker on Kimi+Claude.

## Configuration

Environment variables read at startup:

| Var | Default | Meaning |
|---|---|---|
| `CLI_BRIDGE_PORT` | `8765` | HTTP port |
| `CLI_BRIDGE_HOST` | `127.0.0.1` | Bind host (loopback only by default) |
| `CLI_BRIDGE_LOG_LEVEL` | `INFO` | Python log level |

## Endpoints

- `GET /v1/models` — list of adapters
- `POST /v1/chat/completions` — OpenAI Chat Completions
- `GET /health` — simple liveness check
- `GET /` — root (lists endpoints)

## Adding a new CLI adapter

1. Create `adapters/myllm.py`, subclass `BaseAdapter`, implement `_build_argv(prompt)`.
2. Register in `adapters/__init__.py` → `ADAPTERS` dict.
3. Add a one-line note to the table above.

If the CLI scans its workspace or has other startup quirks, override `_run_subprocess()` like `GeminiAdapter` does.

## License

MIT (or whatever umbrella the TradingAgents fork uses). Pattern is generic and unencumbered.
