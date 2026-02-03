import os
import argparse
import itertools
import pandas as pd

from daily_data import update_daily_prices
from ma_features import build_ma_file_for_window
from ma_signals import build_ma_signal_file
from ma_stats import generate_signal_statistics_report


# ---------------------------
# Ścieżki plików w data/
# ---------------------------
def _prices_path(symbol: str, data_dir: str) -> str:
    sym_u = symbol.upper()
    sym_l = symbol.lower()
    return os.path.join(data_dir, sym_u, "prices", f"{sym_l}_1d_prices.csv")


def _ma_path(symbol: str, window: int, data_dir: str) -> str:
    sym_u = symbol.upper()
    sym_l = symbol.lower()
    return os.path.join(data_dir, sym_u, "ma", f"{sym_l}_1d_ma_{window:03d}.csv")


def _signals_path(symbol: str, window: int, data_dir: str) -> str:
    sym_u = symbol.upper()
    sym_l = symbol.lower()
    return os.path.join(data_dir, sym_u, "signals", f"{sym_l}_1d_ma_{window:03d}_signals.csv")


def _stats_path(symbol: str, window: int, data_dir: str) -> str:
    sym_u = symbol.upper()
    sym_l = symbol.lower()
    return os.path.join(data_dir, sym_u, "stats", f"{sym_l}_1d_ma_{window:03d}_signals_stats.csv")


def _to_bool_signal(x) -> bool:
    if isinstance(x, bool):
        return x
    if isinstance(x, str):
        return x.strip().lower() == "true"
    return False


# ---------------------------
# Pipeline: upewnij się, że są signals dla okien
# ---------------------------
def ensure_signals_for_symbol(symbol: str, data_dir: str, windows: list[int]) -> None:
    sym_u = symbol.upper()
    os.makedirs(os.path.join(data_dir, sym_u, "prices"), exist_ok=True)
    os.makedirs(os.path.join(data_dir, sym_u, "ma"), exist_ok=True)
    os.makedirs(os.path.join(data_dir, sym_u, "signals"), exist_ok=True)
    os.makedirs(os.path.join(data_dir, sym_u, "stats"), exist_ok=True)

    prices_file = _prices_path(symbol, data_dir)

    # update cen (jeśli brak pliku -> pobierze całość)
    updated = update_daily_prices(symbol=sym_u, outfile=prices_file)

    # Jeżeli nie było update, ale brakuje plików dla części okien, to i tak je policzymy.
    for w in windows:
        ma_file = _ma_path(symbol, w, data_dir)
        signals_file = _signals_path(symbol, w, data_dir)
        stats_file = _stats_path(symbol, w, data_dir)

        need_rebuild = updated or (not os.path.exists(signals_file)) or (not os.path.exists(ma_file))
        if not need_rebuild:
            continue

        ma_file = build_ma_file_for_window(
            input_file=prices_file,
            window_days=w,
            output_dir=os.path.join(data_dir, sym_u, "ma"),
        )

        signals_file = build_ma_signal_file(
            ma_file=ma_file,
            daily_prices_file=prices_file,
            output_dir=os.path.join(data_dir, sym_u, "signals"),
        )

        generate_signal_statistics_report(
            input_file=signals_file,
            output_file=stats_file,
        )


# ---------------------------
# Backtest: 1:1 jak w GUI (TP/SL/TIME z How_much_*_next_Xd)
# ---------------------------
def run_backtest_like_gui(
    symbol: str,
    ma_window: int,
    data_dir: str,
    takeprofit_pct: float,
    stoploss_pct: float,
    stake_per_trade: float,
    max_holding_days: int,
):
    signals_file = _signals_path(symbol, ma_window, data_dir)
    prices_file = _prices_path(symbol, data_dir)

    if not os.path.exists(signals_file):
        return None
    if not os.path.exists(prices_file):
        return None

    sigs = pd.read_csv(signals_file, low_memory=False)
    sigs["Date"] = pd.to_datetime(sigs["Date"], errors="coerce")
    sigs = sigs.dropna(subset=["Date"]).sort_values("Date").reset_index(drop=True)
    sigs["Signal_bool"] = sigs["Signal"].apply(_to_bool_signal)

    prices = pd.read_csv(prices_file)
    prices = prices.rename(
        columns={
            "Data": "Date",
            "Otwarcie": "Open",
            "Najwyzszy": "High",
            "Najnizszy": "Low",
            "Zamkniecie": "Close",
            "Wolumen": "Volume",
        }
    )
    prices["Date"] = pd.to_datetime(prices["Date"], errors="coerce")
    prices["Close"] = pd.to_numeric(prices["Close"], errors="coerce")
    prices = prices.dropna(subset=["Date", "Close"]).sort_values("Date").set_index("Date")

    entries = sigs[sigs["Signal_bool"]].copy().reset_index(drop=True)
    if entries.empty:
        return None

    equity = 0.0
    all_trades = []

    tp_hits = 0
    sl_hits = 0
    time_exits = 0
    max_single_loss = 0.0

    all_dates = prices.index

    for trade_no, row in entries.iterrows():
        trade_no += 1
        entry_date = row["Date"]
        if entry_date not in prices.index:
            continue

        entry_close = prices.loc[entry_date, "Close"]
        if isinstance(entry_close, pd.Series):
            entry_close = entry_close.iloc[0]

        exit_reason = "TIME"
        holding_days = 0
        ret_pct = 0.0

        hit_tp_day = None
        hit_sl_day = None

        for d in range(1, max_holding_days + 1):
            up_col = f"How_much_up_next_{d}d"
            down_col = f"How_much_down_next_{d}d"
            if up_col not in sigs.columns or down_col not in sigs.columns:
                break

            try:
                up_val = float(row.get(up_col))
            except Exception:
                up_val = None

            try:
                down_val = float(row.get(down_col))
            except Exception:
                down_val = None

            if up_val is not None and up_val >= takeprofit_pct and hit_tp_day is None:
                hit_tp_day = d
            if down_val is not None and down_val <= -stoploss_pct and hit_sl_day is None:
                hit_sl_day = d

            if hit_tp_day is not None or hit_sl_day is not None:
                break

        # TIME
        if hit_tp_day is None and hit_sl_day is None:
            try:
                entry_pos = all_dates.get_loc(entry_date)
                exit_pos = min(entry_pos + max_holding_days, len(all_dates) - 1)
                exit_date = all_dates[exit_pos]
                exit_close = prices.iloc[exit_pos]["Close"]
                ret_pct = (exit_close - entry_close) / entry_close * 100.0
                holding_days = (exit_date - entry_date).days
            except Exception:
                exit_date = entry_date
                ret_pct = 0.0
                holding_days = 0
            time_exits += 1

        # TP/SL
        else:
            if hit_sl_day is not None and (hit_tp_day is None or hit_sl_day <= hit_tp_day):
                exit_reason = "SL"
                ret_pct = -stoploss_pct
                holding_days = hit_sl_day
                sl_hits += 1
            else:
                exit_reason = "TP"
                ret_pct = takeprofit_pct
                holding_days = hit_tp_day
                tp_hits += 1

            try:
                entry_pos = all_dates.get_loc(entry_date)
                exit_pos = min(entry_pos + holding_days, len(all_dates) - 1)
                exit_date = all_dates[exit_pos]
            except Exception:
                exit_date = entry_date

        pnl = stake_per_trade * (ret_pct / 100.0)
        equity += pnl
        if pnl < max_single_loss:
            max_single_loss = pnl

        all_trades.append({"EquityAfter": equity})

    if not all_trades:
        return None

    eq_series = pd.Series([t["EquityAfter"] for t in all_trades], dtype=float)
    running_max = eq_series.cummax()
    drawdowns = running_max - eq_series
    max_dd = float(drawdowns.max()) if len(drawdowns) else 0.0
    max_dd_pct = float((max_dd / running_max.max()) * 100.0) if running_max.max() != 0 else 0.0

    stats = {
        "symbol": symbol.upper(),
        "ma_window": int(ma_window),
        "takeprofit_pct": float(takeprofit_pct),
        "stoploss_pct": float(stoploss_pct),
        "max_holding_days": int(max_holding_days),
        "stake_per_trade": float(stake_per_trade),
        "n_trades": int(len(eq_series)),
        "tp_hits": int(tp_hits),
        "sl_hits": int(sl_hits),
        "time_exits": int(time_exits),
        "total_pnl": float(eq_series.iloc[-1]) if len(eq_series) else 0.0,
        "avg_pnl_per_trade": float((eq_series.diff().fillna(eq_series.iloc[0])).mean()) if len(eq_series) else 0.0,
        "max_drawdown": max_dd,
        "max_drawdown_pct": max_dd_pct,
        "max_single_loss": float(max_single_loss),
    }
    return stats


# ---------------------------
# Parse helpers
# ---------------------------
def parse_list_ints(s: str) -> list[int]:
    # "1,5,10"
    return [int(x.strip()) for x in s.split(",") if x.strip()]


def parse_list_floats(s: str) -> list[float]:
    # "2,2.5,3"
    return [float(x.strip()) for x in s.split(",") if x.strip()]


def parse_windows(windows_arg: str, ma_min: int, ma_max: int) -> list[int]:
    if windows_arg:
        return parse_list_ints(windows_arg)
    return list(range(ma_min, ma_max + 1))


def parse_symbols(symbols_arg: str) -> list[str]:
    # "AAPL,AMZN,MSFT"
    return [x.strip().upper() for x in symbols_arg.split(",") if x.strip()]


def main():
    ap = argparse.ArgumentParser(description="Batch: instruments x MA x TP x SL x HOLD -> jeden CSV do Excela")
    ap.add_argument("--symbols", required=True, help='np. "AAPL,AMZN,MSFT"')
    ap.add_argument("--data-dir", default="data")

    ap.add_argument("--ma-min", type=int, default=1)
    ap.add_argument("--ma-max", type=int, default=35)
    ap.add_argument("--windows", default="", help='opcjonalnie lista okien: "1,5,10,20" (nadpisuje ma-min/ma-max)')

    ap.add_argument("--tp", default="3.5", help='lista: "2,2.5,3,3.5"')
    ap.add_argument("--sl", default="2.0", help='lista: "1.5,2,2.5"')
    ap.add_argument("--hold", default="10", help='lista: "5,10,15"')

    ap.add_argument("--stake", type=float, default=100.0)
    ap.add_argument("--out", default="ALL_backtests_summary.csv")

    ap.add_argument("--build-signals", action="store_true",
                    help="Jeśli ustawione: odpala pipeline i generuje brakujące MA/signals/stats przed backtestami.")

    args = ap.parse_args()

    symbols = parse_symbols(args.symbols)
    windows = parse_windows(args.windows, args.ma_min, args.ma_max)
    tp_list = parse_list_floats(args.tp)
    sl_list = parse_list_floats(args.sl)
    hold_list = parse_list_ints(args.hold)

    if args.build_signals:
        for sym in symbols:
            print(f"[PIPELINE] {sym} -> przygotowuję pliki signals dla okien: {windows[:5]}{'...' if len(windows)>5 else ''}")
            ensure_signals_for_symbol(sym, args.data_dir, windows)

    rows = []
    total = len(symbols) * len(windows) * len(tp_list) * len(sl_list) * len(hold_list)
    done = 0

    for sym, w, tp, sl, hold in itertools.product(symbols, windows, tp_list, sl_list, hold_list):
        done += 1
        if done % 200 == 0:
            print(f"[RUN] {done}/{total}...")

        stats = run_backtest_like_gui(
            symbol=sym,
            ma_window=w,
            data_dir=args.data_dir,
            takeprofit_pct=tp,
            stoploss_pct=sl,
            stake_per_trade=args.stake,
            max_holding_days=hold,
        )
        if stats is not None:
            rows.append(stats)

    if not rows:
        raise RuntimeError("Brak wyników. Sprawdź czy masz pliki prices/signals albo użyj --build-signals.")

    out_df = pd.DataFrame(rows)

    # Układ kolumn pod Excela
    preferred = [
        "symbol", "ma_window", "takeprofit_pct", "stoploss_pct", "max_holding_days", "stake_per_trade",
        "n_trades", "tp_hits", "sl_hits", "time_exits",
        "total_pnl", "avg_pnl_per_trade",
        "max_single_loss", "max_drawdown", "max_drawdown_pct",
    ]
    cols = [c for c in preferred if c in out_df.columns] + [c for c in out_df.columns if c not in preferred]
    out_df = out_df[cols].sort_values(["symbol", "ma_window", "takeprofit_pct", "stoploss_pct", "max_holding_days"])

    out_df.to_csv(args.out, index=False, encoding="utf-8")
    print(f"OK -> zapisano {args.out} (wierszy: {len(out_df)})")


if __name__ == "__main__":
    main()
