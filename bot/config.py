"""Configuration and watchlist definitions for the M15 Trading Signal Bot."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class AssetConfig:
    """Metadata for a tradeable symbol."""

    code: str
    display_name: str
    kraken_pair: str
    yahoo_symbol: str
    twelvedata_symbol: str
    decimals: int
    category: str


# Default watchlist: Gold (XAUUSD) + major liquid FX & Crypto pairs
DEFAULT_ASSETS: Dict[str, AssetConfig] = {
    "XAUUSD": AssetConfig(
        code="XAUUSD",
        display_name="XAUUSD (GOLD)",
        kraken_pair="PAXGUSD",
        yahoo_symbol="GC=F",
        twelvedata_symbol="XAU/USD",
        decimals=2,
        category="Gold",
    ),
    "EURUSD": AssetConfig(
        code="EURUSD",
        display_name="EURUSD",
        kraken_pair="EURUSD",
        yahoo_symbol="EURUSD=X",
        twelvedata_symbol="EUR/USD",
        decimals=5,
        category="Forex",
    ),
    "GBPUSD": AssetConfig(
        code="GBPUSD",
        display_name="GBPUSD",
        kraken_pair="GBPUSD",
        yahoo_symbol="GBPUSD=X",
        twelvedata_symbol="GBP/USD",
        decimals=5,
        category="Forex",
    ),
    "USDJPY": AssetConfig(
        code="USDJPY",
        display_name="USDJPY",
        kraken_pair="USDJPY",
        yahoo_symbol="USDJPY=X",
        twelvedata_symbol="USD/JPY",
        decimals=3,
        category="Forex",
    ),
    "BTCUSD": AssetConfig(
        code="BTCUSD",
        display_name="BTCUSD (Bitcoin)",
        kraken_pair="XBTUSD",
        yahoo_symbol="BTC-USD",
        twelvedata_symbol="BTC/USD",
        decimals=2,
        category="Crypto",
    ),
    "ETHUSD": AssetConfig(
        code="ETHUSD",
        display_name="ETHUSD (Ethereum)",
        kraken_pair="ETHUSD",
        yahoo_symbol="ETH-USD",
        twelvedata_symbol="ETH/USD",
        decimals=2,
        category="Crypto",
    ),
}


@dataclass(frozen=True)
class BotSettings:
    """Runtime settings loaded from environment variables."""

    telegram_bot_token: str
    telegram_chat_id: str
    twelvedata_api_key: str
    symbols: List[str]
    timeframe: str = "M15"
    min_score: int = 85
    cooldown_minutes: int = 60
    state_file: str = ".bot_state.json"
    dry_run: bool = False


def load_settings(dry_run_override: bool = False) -> BotSettings:
    """Load settings from environment variables with sensible defaults."""
    raw_symbols = os.getenv("WATCHLIST", "XAUUSD,EURUSD,GBPUSD,USDJPY,BTCUSD").strip()
    symbols = [s.strip().upper() for s in raw_symbols.split(",") if s.strip()]
    valid_symbols = [s for s in symbols if s in DEFAULT_ASSETS]
    if not valid_symbols:
        valid_symbols = ["XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "BTCUSD"]

    return BotSettings(
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", "").strip(),
        twelvedata_api_key=os.getenv("TWELVEDATA_API_KEY", "").strip(),
        symbols=valid_symbols,
        timeframe="M15",
        min_score=int(os.getenv("MIN_SCORE", "85")),
        cooldown_minutes=int(os.getenv("COOLDOWN_MINUTES", "60")),
        state_file=os.getenv("STATE_FILE", ".bot_state.json"),
        dry_run=dry_run_override or os.getenv("DRY_RUN", "").lower() in ("1", "true", "yes"),
    )
