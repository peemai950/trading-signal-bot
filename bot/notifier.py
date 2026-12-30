"""Telegram Bot notification formatter, sender, and duplicate-alert state manager."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Dict

from bot.strategy import TradeSignal

BANGKOK_TZ = timezone(timedelta(hours=7))


def _fmt(val: float, decimals: int) -> str:
    return f"{val:.{decimals}f}"


def format_signal_message(sig: TradeSignal) -> str:
    """Format a TradeSignal into a clean Thai Telegram message (HTML parse mode)."""
    badge = "🟢" if sig.direction == "BUY" else "🔴"
    d = sig.decimals
    dt_bkk = datetime.fromtimestamp(sig.candle_timestamp, tz=BANGKOK_TZ).strftime(
        "%Y-%m-%d %H:%M"
    )
    reasons_text = "\n".join(f"• {r}" for r in sig.reasons)

    # Compact headline similar to popular Gold signal groups (e.g. XAUUSD BUY 3614-3609)
    entry_zone = f"{_fmt(sig.entry_start, d)} - {_fmt(sig.entry_end, d)}"

    return (
        f"{badge} <b>{sig.display_name} — {sig.direction} [{sig.timeframe}]</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"📍 <b>Entry:</b> <code>{entry_zone}</code>\n"
        f"🛑 <b>SL:</b> <code>{_fmt(sig.sl, d)}</code>\n"
        f"🎯 <b>TP1:</b> <code>{_fmt(sig.tp1, d)}</code> (RR 1:1.5)\n"
        f"🎯 <b>TP2:</b> <code>{_fmt(sig.tp2, d)}</code> (RR 1:2.5)\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"⭐ <b>ความมั่นใจ:</b> {sig.score}/100  |  RSI: {sig.rsi_value:.1f}\n"
        f"📊 <b>เหตุผล:</b>\n"
        f"{reasons_text}\n\n"
        f"🕒 แท่งเทียนปิด: {dt_bkk} น. (เวลาไทย)\n"
        f"📡 แหล่งราคา: {sig.source}\n"
        f"⚠️ <i>สัญญาณทางเทคนิคเพื่อช่วยตัดสินใจ โปรดตั้ง SL และคุมความเสี่ยง (MM) ทุกครั้ง</i>"
    )


def send_telegram_message(token: str, chat_id: str, html_text: str) -> dict:
    """Send an HTML-formatted message via Telegram Bot API."""
    if not token or not chat_id:
        raise ValueError("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID")

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = json.dumps(
        {
            "chat_id": chat_id,
            "text": html_text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if not data.get("ok"):
                raise RuntimeError(f"Telegram API returned error: {data}")
            return data
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Telegram HTTP {exc.code}: {body}") from exc


def load_state(path: str) -> Dict[str, dict]:
    """Load persisted alert cooldown state."""
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
            return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_state(path: str, state: Dict[str, dict]) -> None:
    """Persist alert cooldown state to JSON."""
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=2, ensure_ascii=False)


def should_send_alert(
    state: Dict[str, dict],
    sig: TradeSignal,
    cooldown_minutes: int,
) -> bool:
    """Prevent duplicate alerts for the same symbol & direction within cooldown."""
    prev = state.get(sig.symbol)
    if not prev:
        return True

    # Never alert twice for the exact same candle
    if prev.get("candle_timestamp") == sig.candle_timestamp:
        return False

    # If direction is identical and within cooldown window, skip
    elapsed_sec = int(time.time()) - int(prev.get("sent_at", 0))
    if prev.get("direction") == sig.direction and elapsed_sec < cooldown_minutes * 60:
        return False

    return True


def record_alert(state: Dict[str, dict], sig: TradeSignal) -> None:
    """Record a newly sent signal into state."""
    state[sig.symbol] = {
        "direction": sig.direction,
        "candle_timestamp": sig.candle_timestamp,
        "price": sig.price,
        "score": sig.score,
        "sent_at": int(time.time()),
    }
