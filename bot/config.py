"""Configuration and watchlist definitions for the Trading Signal Bot (M5/M15/H1)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class TimeframeSpec:
    """Provider interval codes for a supported timeframe."""

    name: str
    minutes: int
    kraken_interval: int
    yahoo_interval: str
    twelvedata_interval: str
    default_range: str


TIMEFRAME_SPECS: Dict[str, TimeframeSpec] = {
    "M5": TimeframeSpec(
        name="M5",
        minutes=5,
        kraken_interval=5,
        yahoo_interval="5m",
        twelvedata_interval="5min",
        default_range="7d",
    ),
    "M15": TimeframeSpec(
        name="M15",
        minutes=15,
        kraken_interval=15,
        yahoo_interval="15m",
        twelvedata_interval="15min",
        default_range="7d",
    ),
    "H1": TimeframeSpec(
        name="H1",
        minutes=60,
        kraken_interval=60,
        yahoo_interval="1h",
        twelvedata_interval="1h",
        default_range="1mo",
    ),
}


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


# Watchlist definitions (Gold + Index + major FX & Crypto pairs)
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
    "USTEC": AssetConfig(
        code="USTEC",
        display_name="USTEC (US100)",
        kraken_pair="",
        yahoo_symbol="NQ=F",
        twelvedata_symbol="NDX",
        decimals=2,
        category="Index",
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
    timeframe: str = "M5"
    min_score: int = 85
    cooldown_minutes: int = 30
    state_file: str = ".bot_state.json"
    dry_run: bool = False


def get_timeframe_spec(timeframe: str) -> TimeframeSpec:
    """Return provider interval spec for the requested timeframe (default M5)."""
    return TIMEFRAME_SPECS.get(timeframe.upper(), TIMEFRAME_SPECS["M5"])


def load_settings(dry_run_override: bool = False) -> BotSettings:
    """Load settings from environment variables with sensible defaults."""
    raw_tf = os.getenv("TIMEFRAME", "M5").strip().upper()
    timeframe = raw_tf if raw_tf in TIMEFRAME_SPECS else "M5"

    raw_symbols = os.getenv("WATCHLIST", "XAUUSD,BTCUSD,USTEC").strip()
    symbols = [s.strip().upper() for s in raw_symbols.split(",") if s.strip()]
    valid_symbols = [s for s in symbols if s in DEFAULT_ASSETS]
    if not valid_symbols:
        valid_symbols = ["XAUUSD", "BTCUSD", "USTEC"]

    default_cooldown = "30" if timeframe == "M5" else "60"

    return BotSettings(
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", "").strip(),
        twelvedata_api_key=os.getenv("TWELVEDATA_API_KEY", "").strip(),
        symbols=valid_symbols,
        timeframe=timeframe,
        min_score=int(os.getenv("MIN_SCORE", "85")),
        cooldown_minutes=int(os.getenv("COOLDOWN_MINUTES", default_cooldown)),
        state_file=os.getenv("STATE_FILE", ".bot_state.json"),
        dry_run=dry_run_override or os.getenv("DRY_RUN", "").lower() in ("1", "true", "yes"),
    )
