# Customizations

Personal fork of [TauricResearch/TradingAgents](https://github.com/TauricResearch/TradingAgents) — tracking upstream, not contributing back. My changes live on the `mattb/main` branch; `main` stays clean for upstream syncs.

## Changes

_Add entries as you go — date, file, what & why._

- _YYYY-MM-DD_ — `path/to/file` — what changed and why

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
