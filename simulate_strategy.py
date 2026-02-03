import os
import re
import pandas as pd
import matplotlib.pyplot as plt


# ===== KONFIGURACJA =====
SYMBOL = "AAPL"
MA_WINDOW = 1          # np. 1, 5, 20 -> aapl_1d_ma_001_signals.csv
DATA_DIR = "data"

TAKEPROFIT_PCT   = 25.0    # procentowy TP, np. 3.0 = +3%
STOPLOSS_PCT     = 25.0    # procentowy SL, np. 2.0 = -2%
STAKE_PER_TRADE  = 10.0    # ile kasy wkładasz w każdą transakcję
MAX_HOLDING_DAYS = 10      # maks. ile dni po sygnale trzymasz pozycję


# ===== POMOCNICZE ŚCIEŻKI =====
def _signals_path(symbol: str, ma_window: int, data_dir: str) -> str:
    sym_u = symbol.upper()
    sym_l = symbol.lower()
    signals_dir = os.path.join(data_dir, sym_u, "signals")
    return os.path.join(signals_dir, f"{sym_l}_1d_ma_{ma_window:03d}_signals.csv")


def _prices_path(symbol: str, data_dir: str) -> str:
    sym_u = symbol.upper()
    sym_l = symbol.lower()
    prices_dir = os.path.join(data_dir, sym_u, "prices")
    return os.path.join(prices_dir, f"{sym_l}_1d_prices.csv")


def _to_bool_signal(x):
    if isinstance(x, bool):
        return x
    if isinstance(x, str):
        return x.strip().lower() == "true"
    return False


# ===== GŁÓWNA SYMULACJA =====
def run_backtest_for_symbol(
    symbol: str,
    ma_window: int,
    data_dir: str,
    takeprofit_pct: float,
    stoploss_pct: float,
    stake_per_trade: float,
    max_holding_days: int,
):
    symbol_u = symbol.upper()
    symbol_l = symbol.lower()

    signals_file = _signals_path(symbol, ma_window, data_dir)
    prices_file = _prices_path(symbol, data_dir)

    if not os.path.exists(signals_file):
        raise FileNotFoundError(f"Brak pliku z sygnałami: {signals_file}")
    if not os.path.exists(prices_file):
        raise FileNotFoundError(f"Brak pliku z cenami: {prices_file}")

    # --- sygnały ---
    sigs = pd.read_csv(signals_file)
    sigs["Date"] = pd.to_datetime(sigs["Date"], errors="coerce")
    sigs = sigs.dropna(subset=["Date"]).sort_values("Date").reset_index(drop=True)
    sigs["Signal_bool"] = sigs["Signal"].apply(_to_bool_signal)

    # --- ceny ---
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
    prices = prices.dropna(subset=["Date", "Close"]).sort_values("Date")
    prices = prices.set_index("Date")

    # --- iterujemy tylko po dniach z sygnałem True ---
    entries = sigs[sigs["Signal_bool"]].copy().reset_index(drop=True)

    all_trades = []
    equity = 0.0
    equity_curve = []   # lista equity po każdej transakcji (do wykresu)

    tp_hits = 0
    sl_hits = 0
    time_exits = 0
    max_single_loss = 0.0

    for trade_no, row in entries.iterrows():
        trade_no += 1  # startujemy od 1
        entry_date = row["Date"]

        # jeśli nie mamy ceny na wejściu -> skip
        if entry_date not in prices.index:
            continue

        entry_close = prices.loc[entry_date, "Close"]
        if isinstance(entry_close, pd.Series):
            entry_close = entry_close.iloc[0]

        exit_reason = "TIME"
        exit_date = entry_date
        ret_pct = 0.0
        holding_days = 0

        hit_tp_day = None
        hit_sl_day = None

        # szukamy pierwszego dnia, kiedy osiągamy TP lub SL
        for d in range(1, max_holding_days + 1):
            up_col = f"How_much_up_next_{d}d"
            down_col = f"How_much_down_next_{d}d"

            if up_col not in sigs.columns or down_col not in sigs.columns:
                break

            up_val = row[up_col]
            down_val = row[down_col]

            # mogą być "na"/"ned" – wtedy pomijamy
            try:
                up_val = float(up_val)
            except (TypeError, ValueError):
                up_val = None

            try:
                down_val = float(down_val)
            except (TypeError, ValueError):
                down_val = None

            if up_val is not None and up_val >= takeprofit_pct and hit_tp_day is None:
                hit_tp_day = d
            if down_val is not None and down_val <= -stoploss_pct and hit_sl_day is None:
                hit_sl_day = d

            if hit_tp_day is not None or hit_sl_day is not None:
                break

        if hit_tp_day is None and hit_sl_day is None:
            # wyjście po czasie
            # bierzemy close po max_holding_days, jeśli istnieje
            try:
                all_dates = prices.index
                entry_pos = all_dates.get_loc(entry_date)
                exit_pos = entry_pos + max_holding_days
                if exit_pos >= len(all_dates):
                    exit_pos = len(all_dates) - 1
                exit_date = all_dates[exit_pos]
                exit_close = prices.iloc[exit_pos]["Close"]
                ret_pct = (exit_close - entry_close) / entry_close * 100.0
                holding_days = (exit_date - entry_date).days
            except Exception:
                # w razie problemów – zerowy wynik
                exit_date = entry_date
                exit_close = entry_close
                ret_pct = 0.0
                holding_days = 0

            time_exits += 1

        else:
            # mamy TP lub SL
            if hit_sl_day is not None and (hit_tp_day is None or hit_sl_day <= hit_tp_day):
                # SL pierwszy lub jedyny
                exit_reason = "SL"
                ret_pct = -stoploss_pct
                holding_days = hit_sl_day
                sl_hits += 1
            else:
                exit_reason = "TP"
                ret_pct = takeprofit_pct
                holding_days = hit_tp_day
                tp_hits += 1

            # szukamy daty wyjścia wg cen (holding_days naprzód od entry_date)
            try:
                all_dates = prices.index
                entry_pos = all_dates.get_loc(entry_date)
                exit_pos = entry_pos + holding_days
                if exit_pos >= len(all_dates):
                    exit_pos = len(all_dates) - 1
                exit_date = all_dates[exit_pos]
            except Exception:
                exit_date = entry_date

        pnl = stake_per_trade * (ret_pct / 100.0)
        equity += pnl
        equity_curve.append(equity)

        if pnl < max_single_loss:
            max_single_loss = pnl

        all_trades.append(
            {
                "TradeNo": trade_no,
                "EntryDate": entry_date,
                "ExitDate": exit_date,
                "ExitReason": exit_reason,
                "HoldingDays": holding_days,
                "ReturnPct": ret_pct,
                "PnL": pnl,
                "EquityAfter": equity,
            }
        )

    if not all_trades:
        print("Brak przeprowadzonych transakcji (brak sygnałów).")
        return

    trades_df = pd.DataFrame(all_trades)

    # ===== STATYSTYKI =====
    n_trades = len(trades_df)
    total_pnl = trades_df["PnL"].sum()

    # średni wynik na trade (w $ i w %)
    avg_pnl_per_trade = trades_df["PnL"].mean()
    avg_pct_per_trade = trades_df["ReturnPct"].mean()

    # max drawdown
    eq_series = trades_df["EquityAfter"]
    running_max = eq_series.cummax()
    drawdowns = running_max - eq_series
    max_drawdown = drawdowns.max()
    max_drawdown_pct = (
        (max_drawdown / running_max.max()) * 100.0 if running_max.max() != 0 else 0.0
    )

    print(f"=== SYMULACJA: {symbol_u}, MA({ma_window}) ===")
    print(f"Liczba transakcji: {n_trades}")
    print(f"  TP trafione:       {tp_hits}")
    print(f"  SL trafione:       {sl_hits}")
    print(f"  Wyjście po czasie: {time_exits}")
    print()
    print(f"Łączny wynik (PnL): {total_pnl:.2f}")
    print(f"Średni wynik na trade: {avg_pnl_per_trade:.2f} ({avg_pct_per_trade:.2f}%)")
    print(f"Największa strata na pojedynczym trade: {max_single_loss:.2f}")
    print(
        f"Maksymalne obsunięcie kapitału: {max_drawdown:.2f} "
        f"({max_drawdown_pct:.2f}%)"
    )

    # ===== ZAPIS CSV (z numerem transakcji i datami) =====
    backtests_dir = os.path.join(data_dir, symbol_u, "backtests")
    os.makedirs(backtests_dir, exist_ok=True)

    base_name = (
        f"equity_{symbol_l}_ma{ma_window:03d}_"
        f"tp{takeprofit_pct}_sl{stoploss_pct}.csv"
    )
    out_csv_path = os.path.join(backtests_dir, base_name)
    trades_df.to_csv(out_csv_path, index=False)
    print(f"Zapisano historię equity do: {out_csv_path}")

    # ===== WYKRES EQUITY (oś X: nr transakcji + data wejścia) =====
    fig, ax = plt.subplots(figsize=(12, 6))
    ax.plot(trades_df["TradeNo"], trades_df["EquityAfter"])
    ax.set_title(
        f"Equity curve: {symbol_u}, MA({ma_window}), "
        f"TP={takeprofit_pct}%, SL={stoploss_pct}%"
    )
    ax.set_ylabel("Equity (zysk skumulowany)")
    ax.set_xlabel("Nr transakcji | data wejścia")

    # ustawiamy etykiety X z numerem i datą
    # (nie dla każdej transakcji, bo byłoby nieczytelnie – bierzemy kilka co N)
    n_labels = 12  # ile etykiet maksymalnie
    step = max(1, len(trades_df) // n_labels)
    tick_indices = trades_df.index[::step]

    tick_positions = trades_df.loc[tick_indices, "TradeNo"]
    tick_labels = [
        f"{int(trades_df.loc[i, 'TradeNo'])}\n{trades_df.loc[i, 'EntryDate'].date()}"
        for i in tick_indices
    ]

    ax.set_xticks(tick_positions)
    ax.set_xticklabels(tick_labels, rotation=45, ha="right")

    plt.tight_layout()

    png_name = (
        f"equity_{symbol_l}_ma{ma_window:03d}_"
        f"tp{takeprofit_pct}_sl{stoploss_pct}.png"
    )
    out_png_path = os.path.join(backtests_dir, png_name)
    plt.savefig(out_png_path, dpi=150)
    plt.close(fig)

    print(f"Zapisano wykres equity do: {out_png_path}")


if __name__ == "__main__":
    run_backtest_for_symbol(
        SYMBOL,
        MA_WINDOW,
        DATA_DIR,
        TAKEPROFIT_PCT,
        STOPLOSS_PCT,
        STAKE_PER_TRADE,
        MAX_HOLDING_DAYS,
    )
