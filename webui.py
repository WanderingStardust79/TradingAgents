"""Streamlit browser UI for TradingAgents.

Run with:
    uv run streamlit run webui.py

Custom file on mattb/main only — upstream syncs leave it untouched.
Streamlit lives in the .venv only (uv pip install streamlit), not in
pyproject.toml, so the upstream lockfile stays clean.
"""
from __future__ import annotations

import os
import time
import traceback
from datetime import date, timedelta
from typing import Optional

import requests
import streamlit as st

from tradingagents.graph.trading_graph import TradingAgentsGraph
from tradingagents.default_config import DEFAULT_CONFIG
from tradingagents.llm_clients.api_key_env import PROVIDER_API_KEY_ENV

# ---------- Constants ----------

# Provider → default backend URL hint shown in the UI. None = use provider's
# own default. Mirrors the table in openai_client._PROVIDER_BASE_URL plus
# a sensible LM Studio default for the ollama lane.
PROVIDER_DEFAULT_URL: dict[str, Optional[str]] = {
    "ollama":     "http://localhost:1234/v1",   # LM Studio default
    "openai":     None,
    "anthropic":  None,
    "google":     None,
    "azure":      None,
    "xai":        "https://api.x.ai/v1",
    "deepseek":   "https://api.deepseek.com",
    "qwen":       "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
    "qwen-cn":    "https://dashscope.aliyuncs.com/compatible-mode/v1",
    "glm":        "https://api.z.ai/api/paas/v4/",
    "glm-cn":     "https://open.bigmodel.cn/api/paas/v4/",
    "minimax":    "https://api.minimax.io/v1",
    "minimax-cn": "https://api.minimaxi.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
}

# Project uses "social" for the sentiment analyst — match that exactly.
ANALYST_OPTIONS = ["market", "social", "news", "fundamentals"]

REPORT_KEYS = [
    ("market_report",          "Market Analyst"),
    ("sentiment_report",       "Sentiment Analyst"),
    ("news_report",            "News Analyst"),
    ("fundamentals_report",    "Fundamentals Analyst"),
    ("investment_plan",        "Research Manager"),
    ("trader_investment_plan", "Trader"),
    ("final_trade_decision",   "Portfolio Manager"),
]


# ---------- Helpers ----------

@st.cache_data(ttl=30, show_spinner=False)
def probe_models(base_url: str) -> list[str]:
    """Fetch /v1/models from an OpenAI-compatible endpoint. 30s cache."""
    try:
        r = requests.get(f"{base_url.rstrip('/')}/models", timeout=3)
        r.raise_for_status()
        return sorted(m["id"] for m in r.json().get("data", []))
    except Exception:
        return []


def has_api_key(provider: str) -> bool:
    env = PROVIDER_API_KEY_ENV.get(provider)
    if env is None:
        return True  # provider doesn't need one
    return bool(os.environ.get(env))


def init_session_state():
    st.session_state.setdefault("run_complete", False)
    st.session_state.setdefault("final_state", None)
    st.session_state.setdefault("error", None)


# ---------- UI ----------

st.set_page_config(
    page_title="TradingAgents",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

init_session_state()

st.title("📈 TradingAgents")
st.caption(
    "Multi-agent LLM trading research framework — "
    "[upstream](https://github.com/TauricResearch/TradingAgents) · "
    "running locally"
)

# ============ Sidebar: LLM configuration ============
with st.sidebar:
    st.header("LLM Configuration")

    provider = st.selectbox(
        "Provider",
        list(PROVIDER_DEFAULT_URL.keys()),
        index=list(PROVIDER_DEFAULT_URL.keys()).index(
            os.environ.get("TRADINGAGENTS_LLM_PROVIDER", "ollama")
        ),
        help=(
            "**ollama** is the right lane for LM Studio — uses Chat Completions "
            "(no Responses API), no API key needed. **openai** uses the Responses "
            "API and won't work against LM Studio."
        ),
    )

    default_url = PROVIDER_DEFAULT_URL.get(provider) or ""
    backend_url = st.text_input(
        "Backend URL",
        value=default_url,
        placeholder="(provider default)",
        help="Leave blank to use the provider's default endpoint.",
        key=f"url_{provider}",
    )

    # API key status
    key_env = PROVIDER_API_KEY_ENV.get(provider)
    if key_env is None:
        st.success(f"`{provider}` — no API key needed")
    elif has_api_key(provider):
        st.success(f"`{key_env}` is set")
    else:
        st.error(
            f"⚠ `{key_env}` is not set — add it to `.env` before running, "
            f"or switch provider."
        )

    # Model selection — auto-discover from local backend if possible
    discovered: list[str] = []
    if backend_url and provider in ("ollama",):
        discovered = probe_models(backend_url)

    st.divider()
    st.subheader("Models")

    if discovered:
        st.caption(f"🟢 {len(discovered)} models discovered at endpoint")
        # Sensible defaults if our usual ones are present
        deep_default = next(
            (m for m in discovered if "gpt-oss" in m or "20b" in m.lower()),
            discovered[0],
        )
        quick_default = next(
            (m for m in discovered if "qwen3.5" in m or "9b" in m.lower()),
            discovered[0],
        )
        deep = st.selectbox(
            "Deep think model (researchers, trader, PM)",
            discovered,
            index=discovered.index(deep_default),
        )
        quick = st.selectbox(
            "Quick think model (5 analyst passes)",
            discovered,
            index=discovered.index(quick_default),
        )
        if st.button("🔄 Re-probe endpoint", use_container_width=True):
            probe_models.clear()
            st.rerun()
    else:
        if backend_url and provider == "ollama":
            st.warning(
                "Could not reach endpoint — start LM Studio's server and "
                "load at least one model, then refresh."
            )
        deep = st.text_input(
            "Deep think model",
            value=os.environ.get("TRADINGAGENTS_DEEP_THINK_LLM", "gpt-5.4"),
        )
        quick = st.text_input(
            "Quick think model",
            value=os.environ.get("TRADINGAGENTS_QUICK_THINK_LLM", "gpt-5.4-mini"),
        )

# ============ Main: analysis form ============
st.subheader("Analysis")

col1, col2 = st.columns([3, 2])
with col1:
    ticker = st.text_input(
        "Ticker",
        value="BRK-B",
        help=(
            "yfinance format. Class shares use a hyphen: `BRK-B`, not `BRK.B`. "
            "Non-US tickers need the exchange suffix (`.NS`, `.T`, `.HK`, `.L`, "
            "`.TO`, `.AX`)."
        ),
    )
with col2:
    analysis_date = st.date_input(
        "Analysis date",
        value=date.today() - timedelta(days=2),
        max_value=date.today(),
        help="Pretend it's this date — agents will use news/data up to here.",
    )

with st.expander("Agents & debate depth", expanded=False):
    ac1, ac2 = st.columns(2)
    with ac1:
        analysts = st.multiselect(
            "Analyst team",
            ANALYST_OPTIONS,
            default=ANALYST_OPTIONS,
            help="Each analyst is one pass of the quick-think model.",
        )
    with ac2:
        debate_rounds = st.slider(
            "Bull/bear debate rounds",
            min_value=1, max_value=3, value=1,
            help="Each round = bull + bear + research manager judgment.",
        )
        risk_rounds = st.slider(
            "Risk management rounds",
            min_value=1, max_value=3, value=1,
        )

run = st.button(
    "🚀 Run Analysis",
    type="primary",
    use_container_width=True,
    disabled=not (ticker and deep and quick and analysts and has_api_key(provider)),
)

# ============ Run + live stream ============
if run:
    st.session_state.run_complete = False
    st.session_state.final_state = None
    st.session_state.error = None

    # Build runtime config from sidebar choices.
    config = DEFAULT_CONFIG.copy()
    config["llm_provider"] = provider
    config["backend_url"] = backend_url or None
    config["deep_think_llm"] = deep
    config["quick_think_llm"] = quick
    config["max_debate_rounds"] = debate_rounds
    config["max_risk_discuss_rounds"] = risk_rounds

    # Same env-var override the ollama lane uses for endpoint discovery.
    if provider == "ollama" and backend_url:
        os.environ["OLLAMA_BASE_URL"] = backend_url

    st.markdown("### Live progress")
    status_box = st.status(
        f"Initializing graph for **{ticker}** on **{analysis_date}**…",
        expanded=True,
    )
    progress_log = st.empty()
    messages: list[str] = []

    try:
        ta = TradingAgentsGraph(
            debug=False,
            config=config,
            selected_analysts=analysts,
        )

        # Set up initial state the same way propagate() does internally.
        past_context = ta.memory_log.get_past_context(ticker)
        init_state = ta.propagator.create_initial_state(
            ticker, str(analysis_date),
            asset_type="stock",
            past_context=past_context,
        )
        graph_args = ta.propagator.get_graph_args()

        ta.ticker = ticker
        status_box.update(label=f"Running agents on **{ticker}**…")

        # Drive the graph's native streaming so we can update the UI as
        # each node finishes. Each chunk is a {node_name: state_delta} dict.
        start = time.time()
        final_state: dict = {}
        chunk_count = 0

        for chunk in ta.graph.stream(init_state, **graph_args):
            chunk_count += 1
            final_state.update(chunk)

            # The latest message often tells us which agent just spoke.
            messages_in_chunk = chunk.get("messages", []) if isinstance(chunk, dict) else []
            if messages_in_chunk:
                last = messages_in_chunk[-1]
                content_preview = (getattr(last, "content", "") or "")[:300]
                if content_preview:
                    messages.append(f"**chunk {chunk_count}** · {content_preview}")

            # Reflect which reports have appeared in state so far.
            done_reports = [
                label for key, label in REPORT_KEYS
                if final_state.get(key)
            ]
            elapsed = time.time() - start
            status_box.update(
                label=(
                    f"⏱ {elapsed:0.0f}s · chunks: {chunk_count} · "
                    f"reports ready: {', '.join(done_reports) or '(none yet)'}"
                )
            )
            # Show only the last 5 message previews to keep the page light.
            progress_log.markdown("\n\n".join(messages[-5:]) or "_waiting…_")

        ta.curr_state = final_state
        ta._log_state(str(analysis_date), final_state)
        st.session_state.final_state = final_state
        st.session_state.run_complete = True
        status_box.update(
            label=f"✅ Analysis complete in {time.time() - start:0.0f}s",
            state="complete",
        )

    except Exception as exc:
        st.session_state.error = traceback.format_exc()
        status_box.update(label=f"❌ Error: {exc}", state="error")

# ============ Render results ============
if st.session_state.error:
    st.error("Run failed.")
    with st.expander("Traceback"):
        st.code(st.session_state.error, language="python")

if st.session_state.run_complete and st.session_state.final_state:
    state = st.session_state.final_state
    st.divider()
    st.markdown("## Results")

    final = state.get("final_trade_decision", "")
    if final:
        # Tag the top-line decision if we can find one.
        first_line = final.strip().split("\n")[0]
        st.success(f"**Final decision:** {first_line}")

    tab_labels = [label for _, label in REPORT_KEYS]
    tabs = st.tabs(tab_labels)
    for tab, (key, label) in zip(tabs, REPORT_KEYS):
        with tab:
            report = state.get(key)
            if report:
                st.markdown(report)
            else:
                st.caption(f"_{label} did not produce a report (analyst may not have been selected)._")

    with st.expander("Raw final state (debug)"):
        st.json({k: v for k, v in state.items() if k != "messages"}, expanded=False)
