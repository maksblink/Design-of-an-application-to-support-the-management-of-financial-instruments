import os
import streamlit as st
import pandas as pd

from daily_data import update_daily_prices
from ma_features import build_ma_file_for_window
from ma_signals import build_ma_signal_file
from ma_stats import generate_signal_statistics_report
from plot_ma_charts import plot_all_mas_for_symbol


import os
import glob
import re
from typing import List

import pandas as pd
import matplotlib.pyplot as plt

import streamlit as st


# ==========================
# Konfiguracja strony
# ==========================
st.set_page_config(
    page_title="MA Signals & Backtest",
    layout="wide",
)


# ==========================
# Ścieżki pomocnicze
# ==========================

def _prices_path(symbol: str, data_dir: str) -> str:
    sym_u = symbol.upper()
    sym_l = symbol.lower()
    return os.path.join(data_dir, sym_u, "prices", f"{sym_l}_1d_prices.csv")


def _ma_path(symbol: str, window_days: int, data_dir: str) -> str:
    sym_u = symbol.upper()
    sym_l = symbol.lower()
    return os.path.join(data_dir, sym_u, "ma", f"{sym_l}_1d_ma_{window_days:03d}.csv")


def _signals_path(symbol: str, window_days: int, data_dir: str) -> str:
    sym_u = symbol.upper()
    sym_l = symbol.lower()
    return os.path.join(data_dir, sym_u, "signals", f"{sym_l}_1d_ma_{window_days:03d}_signals.csv")


def _signals_pattern(symbol: str, data_dir: str) -> str:
    sym_u = symbol.upper()
    sym_l = symbol.lower()
    signals_dir = os.path.join(data_dir, sym_u, "signals")
    return os.path.join(signals_dir, f"{sym_l}_1d_ma_*_signals.csv")


def _extract_window_from_filename(path: str) -> int:
    base = os.path.basename(path)
    m = re.match(r".+_1d_ma_(\d+)_signals\.csv", base)
    if not m:
        return 0
    return int(m.group(1))


def run_full_pipeline_streamlit(
    symbol: str,
    data_dir: str,
    min_window: int,
    max_window: int,
):
    """
    W Streamlicie odpalamy cały pipeline:
    - update dziennych danych
    - przeliczenie MA dla okien [min_window..max_window]
    - sygnały
    - statystyki
    - wykresy MA

    Funkcje wewnętrzne (update_daily_prices, build_ma_file_for_window itd.)
    mają już swój własny mechanizm liczenia tylko „nowych” danych.
    """

    symbol_upper = symbol.upper()
    symbol_lower = symbol.lower()

    # Ścieżki bazowe
    prices_dir = os.path.join(data_dir, symbol_upper, "prices")
    ma_dir = os.path.join(data_dir, symbol_upper, "ma")
    signals_dir = os.path.join(data_dir, symbol_upper, "signals")
    stats_dir = os.path.join(data_dir, symbol_upper, "stats")

    os.makedirs(prices_dir, exist_ok=True)
    os.makedirs(ma_dir, exist_ok=True)
    os.makedirs(signals_dir, exist_ok=True)
    os.makedirs(stats_dir, exist_ok=True)

    prices_file = os.path.join(prices_dir, f"{symbol_lower}_1d_prices.csv")

    # ---- Krok 1: update dziennych danych ----
    st.write(f"📥 Aktualizuję dane dzienne dla **{symbol_upper}**...")
    updated = update_daily_prices(symbol=symbol_upper, outfile=prices_file)

    if updated:
        st.success("✅ Dane dzienne zaktualizowane.")
    else:
        st.info("ℹ️ Brak nowych danych – plik z cenami był już aktualny.")

    # ---- Krok 2–4: MA, sygnały, statystyki ----
    total_steps = (max_window - min_window + 1) + 1  # +1 na wykresy
    step = 0
    progress = st.progress(0.0, text="Start pipeline...")

    for w in range(min_window, max_window + 1):
        step += 1
        progress.progress(step / total_steps, text=f"Liczenie MA({w}) / sygnałów / statystyk...")

        # 2. MA
        ma_file = build_ma_file_for_window(
            input_file=prices_file,
            window_days=w,
            output_dir=ma_dir,
        )

        # 3. Sygnały
        signals_file = build_ma_signal_file(
            ma_file=ma_file,
            daily_prices_file=prices_file,
            output_dir=signals_dir,
        )

        # 4. Statystyki (np. sygnały -> *_stats.csv w katalogu stats)
        stats_filename = os.path.basename(signals_file).replace(".csv", "_stats.csv")
        stats_path = os.path.join(stats_dir, stats_filename)
        generate_signal_statistics_report(
            input_file=signals_file,
            output_file=stats_path,
        )

    # ---- Krok 5: Wykresy MA ----
    step += 1
    progress.progress(step / total_steps, text="Generowanie wykresów MA...")
    plot_ma_charts_for_streamlit(symbol_upper, data_dir)

    progress.progress(1.0, text="✅ Pipeline zakończony")
    st.success("✔️ Pełny pipeline zakończony pomyślnie.")


def plot_ma_charts_for_streamlit(symbol: str, data_dir: str = "data"):
    """
    Mała nakładka na Twoją funkcję do wykresów,
    jeżeli w plot_ma_charts.py masz np. plot_all_mas_for_symbol().
    """
    try:
        plot_all_mas_for_symbol(symbol, data_dir=data_dir)
    except Exception as e:
        st.warning(f"Nie udało się wygenerować wykresów MA: {e}")



# ==========================
# Ładowanie danych cenowych i MA
# ==========================

def load_prices(symbol: str, data_dir: str = "data") -> pd.DataFrame:
    path = _prices_path(symbol, data_dir)
    df = pd.read_csv(path)
    df = df.rename(
        columns={
            "Data": "Date",
            "Otwarcie": "Open",
            "Najwyzszy": "High",
            "Najnizszy": "Low",
            "Zamkniecie": "Close",
            "Wolumen": "Volume",
        }
    )
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df = df.dropna(subset=["Date", "Close"]).sort_values("Date").reset_index(drop=True)
    return df


def build_ma_file(symbol: str, window_days: int, data_dir: str = "data") -> str:
    """
    Prosta funkcja generująca plik z MA na podstawie cen dziennych.
    Zapisuje do: data/SYMBOL/ma/symbol_1d_ma_XXX.csv
    Kolumny: Date, Average
    """
    prices = load_prices(symbol, data_dir)
    df = prices[["Date", "Close"]].copy()
    df["Average"] = df["Close"].rolling(window=window_days, min_periods=1).mean()
    df = df[["Date", "Average"]]

    out_path = _ma_path(symbol, window_days, data_dir)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    df.to_csv(out_path, index=False)
    return out_path


# ==========================
# Budowa pliku sygnałów MA
# ==========================

def build_ma_signal_file(ma_file: str, daily_prices_file: str, output_dir: str) -> str:
    """
    Na bazie pliku MA (Average) i dziennych cen buduje plik z sygnałami
    + przyszłymi % ruchami (1..10 dni).

    Logika sygnału (po wyjściu z lokalnego minimum):
    - najpierw szukamy lokalnych minimów średniej: prev > curr < next
    - sygnał BUY pojawia się dzień PO minimum, czyli na świecy "next"
      (wychodzimy z dołka).
    - pierwszy i ostatni dzień -> Signal = "ned"
    """
    match = re.match(r"(.+?)_1d_ma_(\d+)\.csv", os.path.basename(ma_file))
    if not match:
        raise ValueError("ma_file name must be like: TICKER_1d_ma_XXX.csv")

    ticker = match.group(1)
    window_days = int(match.group(2))  # tylko w nazwie wyjściowej

    # ---- MA ----
    df = pd.read_csv(ma_file)
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df["Average"] = pd.to_numeric(df["Average"], errors="coerce")
    df = df.dropna(subset=["Date"]).sort_values("Date").reset_index(drop=True)

    # ceny
    prices = pd.read_csv(daily_prices_file)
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
    prices = prices.dropna(subset=["Date", "Close", "High", "Low"])
    prices = prices.sort_values("Date").set_index("Date")

    n = len(df)

    # najpierw ustalamy wektor sygnałów (True/False/"ned")
    signals: List[object] = ["ned"] * n
    for i in range(1, n - 1):
        prev_avg = df.loc[i - 1, "Average"]
        curr_avg = df.loc[i, "Average"]
        next_avg = df.loc[i + 1, "Average"]

        if pd.isna(prev_avg) or pd.isna(curr_avg) or pd.isna(next_avg):
            continue

        # jeśli i jest dnem (prev > curr < next), to sygnał jest na i+1
        if prev_avg > curr_avg and curr_avg < next_avg:
            if i + 1 < n:
                signals[i + 1] = True

    # jeśli po takim oznaczeniu jakieś miejsce nadal ma "ned" i nie jest True,
    # ustawiamy False (zwykły dzień bez sygnału)
    for i in range(n):
        if signals[i] == "ned":
            # pierwszy i ostatni dzień zostają "ned"
            if i == 0 or i == n - 1:
                continue
            signals[i] = False

    # --- budowanie wynikowych kolumn ---
    cols = ["Date", "Signal"]
    cols += [f"How_much_up_next_{d}d" for d in range(1, 11)]
    cols += [f"How_much_down_next_{d}d" for d in range(1, 11)]

    rows = []

    for i in range(n):
        current_date = df.loc[i, "Date"]
        signal = signals[i]

        row = {"Date": current_date, "Signal": signal}

        if signal is True:
            # liczymy future ruchy
            try:
                current_close = prices.loc[current_date, "Close"]
                if isinstance(current_close, pd.Series):
                    current_close = current_close.iloc[0]
            except KeyError:
                for d in range(1, 11):
                    row[f"How_much_up_next_{d}d"] = "ned"
                    row[f"How_much_down_next_{d}d"] = "ned"
                rows.append(row)
                continue

            for d in range(1, 11):
                future_index = i + d
                if future_index < n:
                    future_highs = []
                    future_lows = []
                    for u in range(d):
                        future_date = df.loc[i + u + 1, "Date"]
                        if future_date in prices.index:
                            ph = prices.loc[future_date, "High"]
                            pl = prices.loc[future_date, "Low"]
                            if isinstance(ph, pd.Series):
                                ph = ph.max()
                            if isinstance(pl, pd.Series):
                                pl = pl.min()
                            future_highs.append(ph)
                            future_lows.append(pl)

                    if future_highs and future_lows:
                        future_high = max(future_highs)
                        future_low = min(future_lows)
                        row[f"How_much_up_next_{d}d"] = (
                            (future_high - current_close) / current_close
                        ) * 100.0
                        row[f"How_much_down_next_{d}d"] = (
                            (future_low - current_close) / current_close
                        ) * 100.0
                    else:
                        row[f"How_much_up_next_{d}d"] = "ned"
                        row[f"How_much_down_next_{d}d"] = "ned"
                else:
                    row[f"How_much_up_next_{d}d"] = "ned"
                    row[f"How_much_down_next_{d}d"] = "ned"

        elif signal is False:
            for d in range(1, 11):
                row[f"How_much_up_next_{d}d"] = "na"
                row[f"How_much_down_next_{d}d"] = "na"
        else:
            for d in range(1, 11):
                row[f"How_much_up_next_{d}d"] = "ned"
                row[f"How_much_down_next_{d}d"] = "ned"

        rows.append(row)

    out_df = pd.DataFrame(rows, columns=cols)
    os.makedirs(output_dir, exist_ok=True)
    out_name = f"{ticker}_1d_ma_{window_days:03d}_signals.csv"
    out_path = os.path.join(output_dir, out_name)
    out_df.to_csv(out_path, index=False)
    return out_path


# ==========================
# Analiza bieżących sygnałów (statystyki historyczne)
# ==========================

def _load_last_price_date(symbol: str, data_dir: str = "data") -> pd.Timestamp:
    prices = load_prices(symbol, data_dir)
    return prices["Date"].max()


def _to_bool_signal(x):
    if isinstance(x, bool):
        return x
    if isinstance(x, str):
        return x.strip().lower() == "true"
    return False


def _analyze_signals_file(
    signals_path: str,
    last_price_date: pd.Timestamp,
    horizons=(1, 3, 5, 10),
    max_days_since_signal: int = 3,
):
    df = pd.read_csv(signals_path)
    if "Date" not in df.columns or "Signal" not in df.columns:
        return None

    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df = df.dropna(subset=["Date"])

    df["Signal_bool"] = df["Signal"].apply(_to_bool_signal)

    mask_true = df["Signal_bool"]
    if not mask_true.any():
        return None

    last_signal_date = df.loc[mask_true, "Date"].max()
    days_since_signal = (last_price_date - last_signal_date).days

    if days_since_signal < 0 or days_since_signal > max_days_since_signal:
        return None

    stats_per_horizon = {}

    for d in horizons:
        up_col = f"How_much_up_next_{d}d"
        down_col = f"How_much_down_next_{d}d"
        if up_col not in df.columns or down_col not in df.columns:
            continue

        subset = df.loc[mask_true, [up_col, down_col]].replace({"na": None, "ned": None})

        up = pd.to_numeric(subset[up_col], errors="coerce").dropna()
        down = pd.to_numeric(subset[down_col], errors="coerce").dropna()

        if up.empty or down.empty:
            continue

        avg_up = up.mean()
        avg_down = down.mean()
        p_profit = float((up > 0).sum()) / len(up)
        p_loss = float((down < 0).sum()) / len(down)

        stats_per_horizon[d] = {
            "avg_up_pct": avg_up,
            "avg_down_pct": avg_down,
            "p_profit": p_profit,
            "p_loss": p_loss,
            "n_signals": len(up),
        }

    if not stats_per_horizon:
        return None

    return {
        "signals_path": signals_path,
        "last_signal_date": last_signal_date,
        "days_since_signal": days_since_signal,
        "stats_per_horizon": stats_per_horizon,
    }


def analyze_current_signals_for_symbol(
    symbol: str,
    data_dir: str = "data",
    horizons=(1, 3, 5, 10),
    max_days_since_signal: int = 3,
):
    last_price_date = _load_last_price_date(symbol, data_dir=data_dir)
    pattern = _signals_pattern(symbol, data_dir)
    files = sorted(glob.glob(pattern))

    active = []
    for path in files:
        res = _analyze_signals_file(
            path,
            last_price_date=last_price_date,
            horizons=horizons,
            max_days_since_signal=max_days_since_signal,
        )
        if res is not None:
            res["window_days"] = _extract_window_from_filename(path)
            active.append(res)

    if not active:
        return last_price_date, []

    active = sorted(active, key=lambda x: x["window_days"])
    return last_price_date, active


# ==========================
# Backtest
# ==========================

def run_backtest_for_symbol(
    symbol: str,
    ma_window: int,
    data_dir: str,
    takeprofit_pct: float,
    stoploss_pct: float,
    stake_per_trade: float,
    max_holding_days: int,
):
    sym_u = symbol.upper()

    signals_file = _signals_path(symbol, ma_window, data_dir)
    prices_file = _prices_path(symbol, data_dir)

    if not os.path.exists(signals_file):
        raise FileNotFoundError(f"Brak pliku z sygnałami: {signals_file}")
    if not os.path.exists(prices_file):
        raise FileNotFoundError(f"Brak pliku z cenami: {prices_file}")

    sigs = pd.read_csv(signals_file)
    sigs["Date"] = pd.to_datetime(sigs["Date"], errors="coerce")
    sigs = sigs.dropna(subset=["Date"]).sort_values("Date").reset_index(drop=True)
    sigs["Signal_bool"] = sigs["Signal"].apply(_to_bool_signal)

    prices = load_prices(symbol, data_dir)
    prices = prices.set_index("Date")

    entries = sigs[sigs["Signal_bool"]].copy().reset_index(drop=True)

    all_trades = []
    equity = 0.0

    tp_hits = 0
    sl_hits = 0
    time_exits = 0
    max_single_loss = 0.0

    for trade_no, row in entries.iterrows():
        trade_no += 1
        entry_date = row["Date"]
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

        for d in range(1, max_holding_days + 1):
            up_col = f"How_much_up_next_{d}d"
            down_col = f"How_much_down_next_{d}d"
            if up_col not in sigs.columns or down_col not in sigs.columns:
                break

            up_val = row[up_col]
            down_val = row[down_col]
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
                exit_date = entry_date
                ret_pct = 0.0
                holding_days = 0
            time_exits += 1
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
        return None, None

    trades_df = pd.DataFrame(all_trades)

    n_trades = len(trades_df)
    total_pnl = trades_df["PnL"].sum()
    avg_pnl_per_trade = trades_df["PnL"].mean()
    avg_pct_per_trade = trades_df["ReturnPct"].mean()

    eq_series = trades_df["EquityAfter"]
    running_max = eq_series.cummax()
    drawdowns = running_max - eq_series
    max_drawdown = drawdowns.max()
    max_drawdown_pct = (max_drawdown / running_max.max()) * 100.0 if running_max.max() != 0 else 0.0

    stats = {
        "symbol": sym_u,
        "ma_window": ma_window,
        "n_trades": n_trades,
        "tp_hits": tp_hits,
        "sl_hits": sl_hits,
        "time_exits": time_exits,
        "total_pnl": total_pnl,
        "avg_pnl_per_trade": avg_pnl_per_trade,
        "avg_pct_per_trade": avg_pct_per_trade,
        "max_single_loss": max_single_loss,
        "max_drawdown": max_drawdown,
        "max_drawdown_pct": max_drawdown_pct,
        "takeprofit_pct": takeprofit_pct,
        "stoploss_pct": stoploss_pct,
        "stake_per_trade": stake_per_trade,
        "max_holding_days": max_holding_days,
    }
    return stats, trades_df


# ==========================
# Wykresy
# ==========================

def plot_price_with_ma(symbol: str, window_days: int, data_dir: str = "data"):
    prices = load_prices(symbol, data_dir)
    ma_path = _ma_path(symbol, window_days, data_dir)
    if os.path.exists(ma_path):
        ma_df = pd.read_csv(ma_path)
        ma_df["Date"] = pd.to_datetime(ma_df["Date"], errors="coerce")
        ma_df = ma_df.dropna(subset=["Date"])
    else:
        ma_df = None

    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(prices["Date"], prices["Close"], label="Close")

    if ma_df is not None and "Average" in ma_df.columns:
        ax.plot(ma_df["Date"], ma_df["Average"], label=f"MA({window_days})")

    ax.set_title(f"{symbol.upper()} - Close + MA({window_days})")
    ax.set_xlabel("Date")
    ax.set_ylabel("Price")
    ax.legend()
    fig.tight_layout()
    return fig


def plot_equity_curve(trades_df: pd.DataFrame):
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(trades_df["TradeNo"], trades_df["EquityAfter"], marker="o", linewidth=1)
    ax.set_title("Equity curve")
    ax.set_xlabel("Trade # / Entry date")
    ax.set_ylabel("Equity (PnL skumulowany)")

    if "EntryDate" in trades_df.columns:
        dates = pd.to_datetime(trades_df["EntryDate"])
        if len(dates) > 0:
            step = max(1, len(dates) // 10)
            ax.set_xticks(trades_df["TradeNo"][::step])
            labels = [d.strftime("%Y-%m-%d") for d in dates[::step]]
            ax.set_xticklabels(labels, rotation=45, ha="right")

    fig.tight_layout()
    return fig


# ==========================
# UI Streamlit
# ==========================

def main():
    st.title("📈 MA Signals & Backtest Dashboard")

    with st.sidebar:
        st.header("Ustawienia główne")
        symbol = st.text_input("Symbol", "AAPL").upper()
        data_dir = st.text_input("Folder danych", "data")
        st.markdown("---")
        st.caption(
            "Struktura danych:\n"
            "data/SYMBOL/prices/symbol_1d_prices.csv\n"
            "data/SYMBOL/ma/symbol_1d_ma_XXX.csv\n"
            "data/SYMBOL/signals/symbol_1d_ma_XXX_signals.csv"
        )

    tab_ma, tab_signals, tab_backtest = st.tabs(
        ["Średnie & sygnały", "Aktualne sygnały", "Backtest"]
    )

    st.sidebar.markdown("---")
    st.sidebar.subheader("🚀 Pełny pipeline")

    pipeline_min_window = st.sidebar.number_input(
        "MA od (dni)",
        min_value=1,
        max_value=300,
        value=1,
        step=1,
        key="pipeline_min_window",
    )

    pipeline_max_window = st.sidebar.number_input(
        "MA do (dni)",
        min_value=pipeline_min_window,
        max_value=300,
        value=5,
        step=1,
        key="pipeline_max_window",
    )

    if st.sidebar.button("Uruchom wszystko (update + MA + sygnały + statystyki + wykresy)",
                         key="btn_full_pipeline"):
        run_full_pipeline_streamlit(
            symbol=symbol,
            data_dir=data_dir,
            min_window=int(pipeline_min_window),
            max_window=int(pipeline_max_window),
        )

    st.sidebar.markdown("---")



    # ====== Zakładka: Średnie & sygnały ======
    with tab_ma:
        st.subheader("Generowanie MA i plików sygnałów")

        col1, col2 = st.columns(2)

        with col1:
            window_days = st.number_input(
                "Okno MA (dni)",
                min_value=1,
                max_value=300,
                value=5,
                step=1,
                key="ma_window_ma_tab",
            )

            if st.button("Policz MA dla tego okna"):
                try:
                    path = build_ma_file(symbol, window_days, data_dir)
                    st.success(f"Wygenerowano plik MA: {path}")
                except Exception as e:
                    st.error(f"Błąd przy liczeniu MA: {e}")

            st.markdown("---")
            if st.button("Pokaż wykres Close + MA"):
                try:
                    fig = plot_price_with_ma(symbol, window_days, data_dir)
                    st.pyplot(fig)
                except Exception as e:
                    st.error(f"Błąd przy rysowaniu wykresu: {e}")

        with col2:
            st.markdown("#### Generowanie pliku sygnałów dla MA")
            st.write("Upewnij się, że plik MA istnieje (po lewej możesz go policzyć).")
            if st.button("Zbuduj plik sygnałów dla tej MA"):
                try:
                    ma_file = _ma_path(symbol, window_days, data_dir)
                    prices_file = _prices_path(symbol, data_dir)
                    out_dir = os.path.join(data_dir, symbol.upper(), "signals")
                    out_path = build_ma_signal_file(ma_file, prices_file, out_dir)
                    st.success(f"Zapisano sygnały do: {out_path}")
                except Exception as e:
                    st.error(f"Błąd przy budowaniu pliku sygnałów: {e}")

    # ====== Zakładka: Aktualne sygnały ======
    with tab_signals:
        st.subheader("Aktualne sygnały a historia")

        col1, col2 = st.columns(2)
        with col1:
            max_days_since_signal = st.slider(
                "Ile dni wstecz szukamy ostatniego sygnału?",
                min_value=1,
                max_value=20,
                value=3,
            )
        with col2:
            horizons = st.multiselect(
                "Które horyzonty analizować (dni)?",
                options=[1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
                default=[1, 3, 5, 10],
            )

        if st.button("Przelicz aktualne sygnały"):
            try:
                last_date, active = analyze_current_signals_for_symbol(
                    symbol,
                    data_dir=data_dir,
                    horizons=tuple(horizons),
                    max_days_since_signal=max_days_since_signal,
                )
                st.write(f"Ostatnia dostępna sesja w cenach: **{last_date.date()}**")

                if not active:
                    st.info("Brak świeżych sygnałów w wybranym oknie czasowym.")
                else:
                    for sig in active:
                        w = sig["window_days"]
                        last_sig_date = sig["last_signal_date"].date()
                        days_ago = sig["days_since_signal"]
                        st.markdown(f"### MA({w}) – ostatni sygnał: {last_sig_date} ({days_ago} dni temu)")

                        rows = []
                        for d, s in sorted(sig["stats_per_horizon"].items()):
                            rows.append(
                                {
                                    "Horyzont (dni)": d,
                                    "Średni max WZROST [%]": round(s["avg_up_pct"], 2),
                                    "P(wzrostu > 0%) [%]": round(s["p_profit"] * 100.0, 1),
                                    "Średni max SPADEK [%]": round(s["avg_down_pct"], 2),
                                    "P(spadku < 0%) [%]": round(s["p_loss"] * 100.0, 1),
                                    "Liczba sygnałów": s["n_signals"],
                                }
                            )
                        st.table(pd.DataFrame(rows))
            except Exception as e:
                st.error(f"Błąd przy analizie sygnałów: {e}")

    # ====== Zakładka: Backtest ======
    with tab_backtest:
        st.subheader("Symulacja strategii (backtest)")

        col1, col2, col3 = st.columns(3)
        with col1:
            ma_window = st.number_input(
                "Okno MA (dni)",
                min_value=1,
                max_value=300,
                value=5,
                step=1,
                key="ma_window_backtest",
            )

            takeprofit_pct = st.number_input("Take profit [%]", min_value=0.1, max_value=200.0, value=3.5, step=0.1)
        with col2:
            stoploss_pct = st.number_input("Stop loss [%]", min_value=0.1, max_value=200.0, value=2.0, step=0.1)
            max_holding_days = st.number_input("Maks. liczba dni w pozycji", min_value=1, max_value=60, value=10, step=1)
        with col3:
            stake_per_trade = st.number_input("Wielkość pozycji (kwota na trade)", min_value=1.0, max_value=1_000_000.0, value=100.0, step=10.0)

        if st.button("Uruchom backtest"):
            try:
                stats, trades_df = run_backtest_for_symbol(
                    symbol,
                    int(ma_window),
                    data_dir,
                    float(takeprofit_pct),
                    float(stoploss_pct),
                    float(stake_per_trade),
                    int(max_holding_days),
                )
                if stats is None:
                    st.warning("Brak transakcji do przetestowania (prawdopodobnie brak sygnałów).")
                else:
                    st.markdown("### Podsumowanie")
                    col_a, col_b, col_c = st.columns(3)
                    with col_a:
                        st.metric("Liczba transakcji", stats["n_trades"])
                        st.metric("TP trafione", stats["tp_hits"])
                        st.metric("SL trafione", stats["sl_hits"])
                        st.metric("Wyjścia po czasie", stats["time_exits"])
                    with col_b:
                        st.metric("Łączny wynik [PLN]", f"{stats['total_pnl']:.2f}")
                        st.metric("Śr. wynik / trade [PLN]", f"{stats['avg_pnl_per_trade']:.2f}")
                        st.metric("Śr. wynik / trade [%]", f"{stats['avg_pct_per_trade']:.2f}")
                    with col_c:
                        st.metric("Największa strata na trade [PLN]", f"{stats['max_single_loss']:.2f}")
                        st.metric("Max DD [PLN]", f"{stats['max_drawdown']:.2f}")
                        st.metric("Max DD [%]", f"{stats['max_drawdown_pct']:.2f}")

                    st.markdown("### Wykres equity")
                    fig_eq = plot_equity_curve(trades_df)
                    st.pyplot(fig_eq)

                    st.markdown("### Szczegóły transakcji")
                    st.dataframe(trades_df)

                    csv_bytes = trades_df.to_csv(index=False).encode("utf-8")
                    st.download_button(
                        "Pobierz CSV z transakcjami",
                        data=csv_bytes,
                        file_name=f"trades_{symbol.lower()}_ma{int(ma_window):03d}_tp{takeprofit_pct}_sl{stoploss_pct}.csv",
                        mime="text/csv",
                    )
            except Exception as e:
                st.error(f"Błąd przy backteście: {e}")


if __name__ == "__main__":
    main()
