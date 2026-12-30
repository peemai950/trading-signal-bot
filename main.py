#!/usr/bin/env python3
"""M15 Trading Signal Bot — scans Gold (XAUUSD) + Forex/Crypto and alerts via Telegram."""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime
from typing import List

from bot.backtest import run_backtest
from bot.config import DEFAULT_ASSETS, load_settings
from bot.data_provider import MarketDataError, fetch_candles
from bot.notifier import (
    BANGKOK_TZ,
    format_signal_message,
    load_state,
    record_alert,
    save_state,
    send_telegram_message,
    should_send_alert,
)
from bot.strategy import MarketAnalysis, TradeSignal, analyze_m15


def _print_status_table(analyses: List[MarketAnalysis], min_score: int, timeframe: str) -> None:
    now_str = datetime.now(tz=BANGKOK_TZ).strftime("%Y-%m-%d %H:%M น.")
    print(f"\n📊 สรุปสถานะตลาด {timeframe} ล่าสุด ({now_str}) | เกณฑ์แจ้งเตือน >= {min_score} คะแนน")
    print("=" * 84)
    print(f"{'Symbol':<10} {'Price':>11} {'Trend':<10} {'RSI':>6} {'Score':>7}  {'Signal / Status'}")
    print("-" * 84)
    for a in analyses:
        price_str = f"{a.price:.{a.decimals}f}"
        if a.signal:
            status = f"🚨 {a.signal.direction} (Entry {a.signal.entry_start:.{a.decimals}f}-{a.signal.entry_end:.{a.decimals}f})"
        else:
            note = a.notes[0] if a.notes else "รอจังหวะที่ชัดเจน"
            status = f"รอ ({note})"
        print(f"{a.symbol:<10} {price_str:>11} {a.trend:<10} {a.rsi_value:>6.1f} {a.score:>5}/100  {status}")
    print("=" * 84)


def cmd_test_telegram(token: str, chat_id: str, timeframe: str) -> int:
    """Send a realistic sample signal to verify Telegram credentials."""
    sample = TradeSignal(
        symbol="XAUUSD",
        display_name="XAUUSD (GOLD) [TEST]",
        direction="BUY",
        timeframe=timeframe,
        price=3550.00,
        entry_start=3550.00,
        entry_end=3546.50,
        sl=3538.00,
        tp1=3565.38,
        tp2=3575.63,
        score=85,
        rsi_value=52.4,
        atr_value=10.0,
        candle_timestamp=int(time.time()),
        decimals=2,
        source="Test Message",
        reasons=[
            "ทดสอบการเชื่อมต่อ Telegram Bot สำเร็จ!",
            f"บอทพร้อมสแกนกราฟ {timeframe} อัตโนมัติ",
        ],
    )
    msg = format_signal_message(sample)
    send_telegram_message(token, chat_id, msg)
    print("✅ ส่งข้อความทดสอบเข้า Telegram เรียบร้อยแล้ว!")
    return 0


def cmd_backtest(
    symbols: List[str],
    twelvedata_key: str,
    timeframe: str,
    min_score: int,
    range_period: str,
) -> int:
    """Run historical backtest on recent candles."""
    cooldown_bars = 6 if timeframe == "M5" else 4
    print(f"\n🧪 กำลังทดสอบย้อนหลัง (Backtest {timeframe} | ช่วง {range_period} | เกณฑ์ >= {min_score} คะแนน)...")
    print("=" * 86)
    print(
        f"{'Symbol':<10} {'Bars':>6} {'Signals':>8} {'TP1 Win':>8} {'TP2 Win':>8} "
        f"{'SL Loss':>8} {'WinRate':>8} {'Net R (Split)':>14}"
    )
    print("-" * 86)

    total_sigs = 0
    total_tp1 = 0
    total_sl = 0
    total_r = 0.0

    for code in symbols:
        asset = DEFAULT_ASSETS[code]
        try:
            candles, source = fetch_candles(
                asset, twelvedata_key, timeframe=timeframe, range_period=range_period
            )
        except MarketDataError as exc:
            print(f"{code:<10} ERROR: {exc}")
            continue

        res = run_backtest(
            asset, candles, source, min_score=min_score, cooldown_bars=cooldown_bars
        )
        total_sigs += res.total_signals
        total_tp1 += res.tp1_wins
        total_sl += res.sl_losses
        total_r += res.net_r_split
        print(
            f"{res.symbol:<10} {res.candles_tested:>6} {res.total_signals:>8} "
            f"{res.tp1_wins:>8} {res.tp2_wins:>8} {res.sl_losses:>8} "
            f"{res.win_rate_tp1:>7.1f}% {res.net_r_split:>+13.2f}R"
        )

    print("-" * 86)
    decided = total_tp1 + total_sl
    overall_wr = (total_tp1 / decided * 100.0) if decided else 0.0
    print(
        f"{'TOTAL':<10} {'':>6} {total_sigs:>8} {total_tp1:>8} {'':>8} "
        f"{total_sl:>8} {overall_wr:>7.1f}% {total_r:>+13.2f}R"
    )
    print("=" * 86)
    print("หมายเหตุ: Net R (Split) คิดจากแบ่งปิด 50% ที่ TP1 (+1.5R) เลื่อน SL กันทุน และถือ 50% ไป TP2 (+2.5R)\n")
    return 0


def cmd_scan(
    dry_run: bool,
    status_only: bool,
    send_status_telegram: bool,
) -> int:
    """Scan all watched symbols on configured timeframe and alert Telegram on qualifying signals."""
    settings = load_settings(dry_run_override=dry_run)
    state = load_state(settings.state_file)
    analyses: List[MarketAnalysis] = []
    sent_count = 0

    for code in settings.symbols:
        asset = DEFAULT_ASSETS[code]
        try:
            candles, source = fetch_candles(
                asset,
                settings.twelvedata_api_key,
                timeframe=settings.timeframe,
                range_period="5d",
            )
        except MarketDataError as exc:
            print(f"⚠️ [{code}] ดึงข้อมูลราคาไม่สำเร็จ: {exc}", file=sys.stderr)
            continue

        analysis = analyze_m15(
            asset=asset,
            candles=candles,
            source=source,
            min_score=settings.min_score,
            timeframe=settings.timeframe,
        )
        if analysis is None:
            print(f"⚠️ [{code}] แท่งเทียนไม่พอสำหรับ EMA 200 ({len(candles)} แท่ง)", file=sys.stderr)
            continue

        analyses.append(analysis)

        if status_only or analysis.signal is None:
            continue

        sig = analysis.signal
        if not should_send_alert(state, sig, settings.cooldown_minutes):
            print(f"ℹ️ [{code}] พบสัญญาณ {sig.direction} แต่เพิ่งแจ้งเตือนไป (อยู่ในช่วง Cooldown)")
            continue

        html_msg = format_signal_message(sig)
        if settings.dry_run:
            print("\n--- [DRY-RUN] ตัวอย่างข้อความที่จะส่งเข้า Telegram ---")
            print(html_msg)
            print("------------------------------------------------------\n")
            sent_count += 1
        else:
            if not settings.telegram_bot_token or not settings.telegram_chat_id:
                print(
                    "❌ ไม่พบ TELEGRAM_BOT_TOKEN หรือ TELEGRAM_CHAT_ID (ตั้งค่าเป็น Env/GitHub Secret ก่อน)",
                    file=sys.stderr,
                )
                return 1
            send_telegram_message(settings.telegram_bot_token, settings.telegram_chat_id, html_msg)
            record_alert(state, sig)
            sent_count += 1
            print(f"✅ [{code}] ส่งสัญญาณ {sig.direction} (Score {sig.score}) เข้า Telegram แล้ว")

    _print_status_table(analyses, settings.min_score, settings.timeframe)

    if send_status_telegram and analyses:
        lines = [f"📊 <b>สรุปสถานะตลาด {settings.timeframe} ปัจจุบัน</b>"]
        for a in analyses:
            icon = "🟢" if a.trend == "UPTREND" else ("🔴" if a.trend == "DOWNTREND" else "⚪")
            lines.append(
                f"{icon} <b>{a.symbol}</b>: <code>{a.price:.{a.decimals}f}</code> | "
                f"{a.trend} | RSI {a.rsi_value:.1f} | {a.score}/100"
            )
        summary_html = "\n".join(lines)
        if settings.dry_run:
            print("\n--- [DRY-RUN] Status Summary ---\n" + summary_html)
        elif settings.telegram_bot_token and settings.telegram_chat_id:
            send_telegram_message(
                settings.telegram_bot_token, settings.telegram_chat_id, summary_html
            )
            print("✅ ส่งสรุปสถานะตลาดเข้า Telegram แล้ว")

    if not settings.dry_run and not status_only:
        save_state(settings.state_file, state)

    print(f"สรุป: สแกน {len(analyses)} คู่ | สัญญาณที่แจ้งเตือนรอบนี้: {sent_count}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="M5/M15 Trading Signal Bot for Telegram")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="สแกนตลาดจริงและแสดงข้อความตัวอย่าง โดยไม่ส่งเข้า Telegram",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="ดูสรุปสถานะแนวโน้มและคะแนนของทุกคู่ในตอนนี้",
    )
    parser.add_argument(
        "--send-status",
        action="store_true",
        help="ส่งสรุปสถานะตลาดปัจจุบันเข้า Telegram",
    )
    parser.add_argument(
        "--backtest",
        action="store_true",
        help="ทดสอบกลยุทธ์ย้อนหลังบนข้อมูลล่าสุด",
    )
    parser.add_argument(
        "--range",
        default="1mo",
        help="ช่วงเวลาย้อนหลังสำหรับ --backtest (เช่น 5d, 1mo, 60d)",
    )
    parser.add_argument(
        "--test-telegram",
        action="store_true",
        help="ส่งข้อความสัญญาณตัวอย่างเพื่อทดสอบ Telegram Bot",
    )
    args = parser.parse_args()

    settings = load_settings(dry_run_override=args.dry_run)

    if args.test_telegram:
        return cmd_test_telegram(
            settings.telegram_bot_token, settings.telegram_chat_id, settings.timeframe
        )
    if args.backtest:
        return cmd_backtest(
            settings.symbols,
            settings.twelvedata_api_key,
            settings.timeframe,
            settings.min_score,
            args.range,
        )
    return cmd_scan(
        dry_run=args.dry_run,
        status_only=args.status,
        send_status_telegram=args.send_status,
    )


if __name__ == "__main__":
    raise SystemExit(main())
