"""Market data providers (Twelve Data, Kraken Public API, and Yahoo Finance) using stdlib only."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional, Tuple

from bot.config import AssetConfig


@dataclass(frozen=True)
class Candle:
    """Single OHLCV candlestick."""

    timestamp: int  # Unix timestamp (seconds, UTC)
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0

    @property
    def dt_utc(self) -> datetime:
        return datetime.fromtimestamp(self.timestamp, tz=timezone.utc)


class MarketDataError(RuntimeError):
    """Raised when market data cannot be retrieved."""


def _http_get_json(url: str, timeout: int = 15, retries: int = 2) -> dict:
    """Perform an HTTP GET request and parse JSON with simple retries."""
    last_err: Optional[Exception] = None
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Accept": "application/json",
    }
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_err = exc
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
    raise MarketDataError(f"Failed to fetch {url}: {last_err}")


def _drop_forming_candle(candles: List[Candle]) -> List[Candle]:
    """Drop the latest candle if still actively forming (< 14 min old) to avoid repainting."""
    now_ts = int(time.time())
    if candles and (now_ts - candles[-1].timestamp) < 14 * 60:
        return candles[:-1]
    return candles


def fetch_kraken_m15(pair: str) -> List[Candle]:
    """Fetch up to 720 M15 candles from Kraken Public API (free, zero API key, global)."""
    encoded = urllib.parse.quote(pair, safe="")
    url = f"https://api.kraken.com/0/public/OHLC?pair={encoded}&interval=15"
    payload = _http_get_json(url)
    errors = payload.get("error") or []
    if errors:
        raise MarketDataError(f"Kraken API error for {pair}: {errors}")

    result = payload.get("result") or {}
    data_keys = [k for k in result.keys() if k != "last"]
    if not data_keys:
        raise MarketDataError(f"Empty Kraken response for {pair}")

    rows = result[data_keys[0]] or []
    candles: List[Candle] = []
    for row in rows:
        # Format: [time, open, high, low, close, vwap, volume, count]
        if len(row) < 7:
            continue
        candles.append(
            Candle(
                timestamp=int(row[0]),
                open=float(row[1]),
                high=float(row[2]),
                low=float(row[3]),
                close=float(row[4]),
                volume=float(row[6]),
            )
        )
    return _drop_forming_candle(candles)


def fetch_yahoo_m15(symbol: str, range_period: str = "5d") -> List[Candle]:
    """Fetch 15-minute candles from Yahoo Finance chart API (free, supports up to 60d)."""
    encoded = urllib.parse.quote(symbol, safe="")
    last_err: Optional[Exception] = None
    for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
        url = f"https://{host}/v8/finance/chart/{encoded}?interval=15m&range={range_period}"
        try:
            payload = _http_get_json(url, retries=1)
            break
        except MarketDataError as exc:
            last_err = exc
            time.sleep(0.8)
    else:
        raise MarketDataError(str(last_err))

    chart = payload.get("chart", {})
    if chart.get("error"):
        raise MarketDataError(f"Yahoo API error for {symbol}: {chart['error']}")

    results = chart.get("result") or []
    if not results:
        raise MarketDataError(f"Empty Yahoo response for {symbol}")

    res = results[0]
    timestamps = res.get("timestamp") or []
    quotes = (res.get("indicators", {}).get("quote") or [{}])[0]
    opens = quotes.get("open") or []
    highs = quotes.get("high") or []
    lows = quotes.get("low") or []
    closes = quotes.get("close") or []
    volumes = quotes.get("volume") or []

    candles: List[Candle] = []
    for i, ts in enumerate(timestamps):
        if i >= len(closes):
            break
        o, h, l, c = opens[i], highs[i], lows[i], closes[i]
        if None in (o, h, l, c):
            continue
        v = volumes[i] if i < len(volumes) and volumes[i] is not None else 0.0
        candles.append(
            Candle(
                timestamp=int(ts),
                open=float(o),
                high=float(h),
                low=float(l),
                close=float(c),
                volume=float(v),
            )
        )

    return _drop_forming_candle(candles)


def fetch_twelvedata_m15(symbol: str, api_key: str, outputsize: int = 260) -> List[Candle]:
    """Fetch 15-minute candles from Twelve Data API (exact Spot XAU/USD)."""
    params = urllib.parse.urlencode(
        {
            "symbol": symbol,
            "interval": "15min",
            "outputsize": str(outputsize),
            "timezone": "UTC",
            "apikey": api_key,
        }
    )
    url = f"https://api.twelvedata.com/time_series?{params}"
    payload = _http_get_json(url)
    if payload.get("status") == "error":
        raise MarketDataError(
            f"Twelve Data error for {symbol}: {payload.get('message', 'unknown')}"
        )

    values = payload.get("values") or []
    if not values:
        raise MarketDataError(f"Empty Twelve Data response for {symbol}")

    candles: List[Candle] = []
    for item in reversed(values):
        dt = datetime.strptime(item["datetime"], "%Y-%m-%d %H:%M:%S").replace(
            tzinfo=timezone.utc
        )
        candles.append(
            Candle(
                timestamp=int(dt.timestamp()),
                open=float(item["open"]),
                high=float(item["high"]),
                low=float(item["low"]),
                close=float(item["close"]),
                volume=float(item.get("volume", 0.0) or 0.0),
            )
        )

    return _drop_forming_candle(candles)


def fetch_candles(
    asset: AssetConfig,
    twelvedata_api_key: str = "",
    range_period: str = "5d",
) -> Tuple[List[Candle], str]:
    """Fetch M15 candles with automatic multi-provider resilience.

    Order:
    1. Twelve Data (if API key provided and range <= 7d) -> exact Spot XAU/USD
    2. Yahoo Finance (when extended history like 1mo/60d is requested for backtest)
    3. Kraken Public API (primary zero-key live source: 720 M15 candles, no 429s)
    4. Yahoo Finance (fallback if Kraken fails)
    """
    errors: List[str] = []

    if twelvedata_api_key and range_period in ("5d", "7d"):
        try:
            candles = fetch_twelvedata_m15(asset.twelvedata_symbol, twelvedata_api_key)
            return candles, f"TwelveData ({asset.twelvedata_symbol})"
        except MarketDataError as exc:
            errors.append(str(exc))

    # For long backtests (1mo / 60d), prefer Yahoo first since Kraken caps at ~7.5 days (720 bars)
    if range_period not in ("5d", "7d"):
        try:
            time.sleep(0.4)
            candles = fetch_yahoo_m15(asset.yahoo_symbol, range_period=range_period)
            return candles, f"Yahoo ({asset.yahoo_symbol})"
        except MarketDataError as exc:
            errors.append(str(exc))

    if asset.kraken_pair:
        try:
            candles = fetch_kraken_m15(asset.kraken_pair)
            return candles, f"Kraken ({asset.kraken_pair})"
        except MarketDataError as exc:
            errors.append(str(exc))

    try:
        time.sleep(0.4)
        candles = fetch_yahoo_m15(asset.yahoo_symbol, range_period=range_period)
        return candles, f"Yahoo ({asset.yahoo_symbol})"
    except MarketDataError as exc:
        errors.append(str(exc))

    raise MarketDataError(" | ".join(errors))
