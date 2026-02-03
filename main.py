import os
from daily_data import update_daily_prices
from ma_features import build_ma_file_for_window
from ma_signals import build_ma_signal_file
from ma_stats import generate_signal_statistics_report
from tqdm.auto import tqdm
from current_signal_report import report_current_signals_for_symbol


def run_pipeline_for_symbol(symbol: str, min_d: int = 1, max_d: int = 100):
    symbol_upper = symbol.upper()
    symbol_lower = symbol.lower()

    # 0. Struktura katalogów
    base_dir = "data"
    symbol_dir = os.path.join(base_dir, symbol_upper)
    prices_dir = os.path.join(symbol_dir, "prices")
    ma_dir = os.path.join(symbol_dir, "ma")
    signals_dir = os.path.join(symbol_dir, "signals")
    stats_dir = os.path.join(symbol_dir, "stats")

    # Tworzymy katalogi (jeśli nie istnieją)
    for d in [base_dir, symbol_dir, prices_dir, ma_dir, signals_dir, stats_dir]:
        os.makedirs(d, exist_ok=True)

    # 1. Aktualizujemy dzienne dane
    daily_file = os.path.join(prices_dir, f"{symbol_lower}_1d_prices.csv")
    print(f"Aktualizuję dane dzienne dla {symbol} -> {daily_file}")
    updated = update_daily_prices(symbol=symbol, outfile=daily_file)

    # 2. Jeśli NIE ma nowych danych, nie mielimy dalej
    if not updated:
        print("\nBrak nowych danych – pomijam liczenie MA, sygnałów i statystyk.")
        return

    # 3. Są nowe dane -> liczymy MA / sygnały / statystyki
    total_windows = max_d - min_d + 1
    print(f"\nUruchamiam pipeline dla MA({min_d}..{max_d}) dni (NOWE dane).")

    for d in tqdm(
        range(min_d, max_d + 1),
        desc=f"MA windows for {symbol}",
        unit="window",
        total=total_windows,
        dynamic_ncols=True,
    ):
        # 3a. Moving Average dla danego okna
        ma_file = build_ma_file_for_window(
            input_file=daily_file,
            window_days=d,
            output_dir=ma_dir,
        )

        # 3b. Sygnały oparte na tej średniej
        signals_file = build_ma_signal_file(
            ma_file=ma_file,
            daily_prices_file=daily_file,
            output_dir=signals_dir,
        )

        # 3c. Statystyki dla wygenerowanych sygnałów
        stats_filename = os.path.basename(signals_file).replace(".csv", "_stats.csv")
        stats_file = os.path.join(stats_dir, stats_filename)

        # upewniamy się, że katalog na statystyki istnieje
        os.makedirs(os.path.dirname(stats_file), exist_ok=True)

        generate_signal_statistics_report(
            input_file=signals_file,
            output_file=stats_file,
        )

    print(f"\nWszystko gotowe dla {symbol} (MA {min_d}–{max_d} dni).")


if __name__ == "__main__":
    run_pipeline_for_symbol("AAPL", min_d=1, max_d=5)
    report_current_signals_for_symbol("AAPL", data_dir="data")

