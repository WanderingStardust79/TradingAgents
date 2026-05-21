"""Driver for analyzing BRK-B (Berkshire Hathaway Class B) with TradingAgents.

Kept separate from main.py so upstream syncs don't conflict. Lives on the
mattb/main branch only.
"""
import datetime
from tradingagents.graph.trading_graph import TradingAgentsGraph
from tradingagents.default_config import DEFAULT_CONFIG

# DEFAULT_CONFIG already pulled TRADINGAGENTS_* env-var overrides
# (llm_provider=ollama, base_url, deep/quick_think models) from the .env.
config = DEFAULT_CONFIG.copy()

# yfinance uses hyphen for class shares: BRK-B (not BRK.B).
TICKER = "BRK-B"

# Analysis context date — use a recent close so news lookback has material.
# DEFAULT_CONFIG sets news_article_limit=20 and global_news_lookback_days=7.
ANALYSIS_DATE = "2026-05-19"

print(f"=== TradingAgents :: {TICKER} :: {ANALYSIS_DATE} ===")
print(f"Provider: {config['llm_provider']}")
print(f"Deep:     {config['deep_think_llm']}")
print(f"Quick:    {config['quick_think_llm']}")
print(f"Backend:  {config.get('backend_url') or '(provider default)'}")
print(f"Results:  {config['results_dir']}")
print()

ta = TradingAgentsGraph(debug=True, config=config)
state, decision = ta.propagate(TICKER, ANALYSIS_DATE)

print()
print("=== FINAL DECISION ===")
print(decision)
