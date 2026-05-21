# Customizations

Personal fork of [TauricResearch/TradingAgents](https://github.com/TauricResearch/TradingAgents) — tracking upstream, not contributing back. My changes live on the `mattb/main` branch; `main` stays clean for upstream syncs.

## Changes

_Add entries as you go — date, file, what & why._

- _2026-05-21_ — `run_brkb.py` — headless driver for BRK-B analysis. Hard-codes ticker + analysis date; reads LLM config from `.env`. Use when scripting / cron / batch.
- _2026-05-21_ — `webui.py` — Streamlit browser UI on top of `TradingAgentsGraph`. Picks LLM provider + models per run, auto-discovers loaded models from local OpenAI-compatible endpoints (LM Studio, Ollama), streams agent activity live, renders reports as tabs. Run with `uv run streamlit run webui.py`. Streamlit lives in `.venv` only (`uv pip install streamlit`) — never in `pyproject.toml` so upstream sync stays clean.
- _2026-05-21_ — `.env` (gitignored) — wired LM Studio in via the project's `ollama` provider lane (LM Studio supports Chat Completions, not Responses API). `OLLAMA_BASE_URL=http://localhost:1234/v1`, deep=`openai/gpt-oss-20b`, quick=`qwen/qwen3.5-9b`.
- _2026-05-21_ — `cli_bridge/` — local FastAPI proxy that exposes OpenAI Chat Completions over **local AI CLI subprocesses** (Claude Code CLI, Gemini CLI, Kimi CLI). Routes via the existing `ollama` provider lane to `localhost:8765/v1`. Lets the project use Matt's Claude Pro / Gemini Pro / Kimi subscriptions with zero API spend. Adapters at `cli_bridge/adapters/{claude,gemini,kimi}.py`. See `cli_bridge/README.md` for gotchas (Claude.cmd shim swallows stdout, Gemini scans workspace, claude `--json-schema` segfaults on Windows). Pairs: deep=`claude-local` (synthesis), quick=`kimi-local` (tool calls). FastAPI lives in `.venv` only — pyproject.toml untouched.

## Syncing upstream

```bash
git fetch upstream
git checkout main && git merge --ff-only upstream/main && git push origin main
git checkout mattb/main && git merge main  # resolve conflicts against your customizations
```

Or use GitHub's **Sync fork** button on the repo page (works only when `main` has no local divergence — keep `main` clean by working on `mattb/main`).

## License reminder

Upstream license: **Apache-2.0** — Permissive — adapt freely. Attribution required if you redistribute. The repository's `LICENSE` and any required `NOTICE` file must travel with your changes when you redistribute.

## Operational notes

- **Active upstream** — 15.2k forks, ~monthly point releases. Sync weekly or you'll drift.
- **Has releases** — sync at release tags (v0.2.5, etc.) for stability rather than HEAD.
- **API key sprawl** — `.env.example` lists 12 LLM provider keys. Only populate the ones you use. Confirm `.env` is gitignored before committing anything.
- **Token cost** — Multi-agent debate runs are expensive. Set spend limits on every enabled provider.
- **Research framework, not investment advice** — Treat any `BUY/HOLD/SELL` output as theoretical. Don't wire to a real brokerage without your own risk controls.
- **Internal prompt-injection surface** — Agents interpolate state variables (e.g., `current_response`, `news_report`) into prompts without sanitization. If you pipe in real user-submitted text or unfiltered web data (Reddit/StockTwits live feeds), a malicious post could steer agent reasoning. Sanitize at the data-ingestion boundary if you go beyond research use.
