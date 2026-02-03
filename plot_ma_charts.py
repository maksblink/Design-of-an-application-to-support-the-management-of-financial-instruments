import os
import re
import glob
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.dates import AutoDateLocator, AutoDateFormatter


def load_daily_prices(symbol: str, data_dir: str = "data") -> pd.DataFrame:
    """
    Ładuje dzienne ceny z:
        data/<SYMBOL>/prices/<symbol>_1d_prices.csv
    i zwraca DataFrame z kolumnami Date, Close (posortowany po dacie).
    """
    symbol_upper = symbol.upper()
    symbol_lower = symbol.lower()

    prices_path = os.path.join(
        data_dir, symbol_upper, "prices", f"{symbol_lower}_1d_prices.csv"
    )

    if not os.path.exists(prices_path):
        raise FileNotFoundError(f"Nie znaleziono pliku z cenami: {prices_path}")

    df = pd.read_csv(prices_path)

    # Na wszelki wypadek wspieramy polskie nagłówki ze Stooq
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
    df["Close"] = pd.to_numeric(df["Close"], errors="coerce")
    df = df.dropna(subset=["Date", "Close"])
    df = df.sort_values("Date").reset_index(drop=True)

    return df[["Date", "Close"]]


def _extract_window_from_filename(path: str) -> int:
    """
    Z nazwy pliku typu: aapl_1d_ma_005.csv -> 5
    """
    base = os.path.basename(path)
    m = re.match(r".+_1d_ma_(\d+)\.csv", base)
    if not m:
        return 0
    return int(m.group(1))


def plot_close_vs_ma(
    symbol: str,
    daily_df: pd.DataFrame,
    ma_path: str,
    plots_dir: str,
    last_n: int = 250,
) -> None:
    """
    Rysuje wykres Close vs MA(X) dla jednego pliku MA
    i zapisuje PNG do plots_dir.
    """
    window_days = _extract_window_from_filename(ma_path)

    ma_df = pd.read_csv(ma_path)
    ma_df["Date"] = pd.to_datetime(ma_df["Date"], errors="coerce")
    ma_df["Average"] = pd.to_numeric(ma_df["Average"], errors="coerce")
    ma_df = ma_df.dropna(subset=["Date", "Average"])

    # Łączymy po dacie
    merged = pd.merge(
        daily_df, ma_df[["Date", "Average"]], on="Date", how="inner"
    ).sort_values("Date")

    # Bierzemy tylko ostatnie N dni (żeby nie rysować całej historii od 1984)
    if last_n is not None and last_n > 0:
        merged = merged.tail(last_n)

    if merged.empty:
        print(f"Brak wspólnych dat dla {ma_path}, pomijam.")
        return

    fig, ax = plt.subplots(figsize=(12, 6))

    ax.plot(merged["Date"], merged["Close"], label="Close")
    ax.plot(merged["Date"], merged["Average"], label=f"MA({window_days})")

    ax.set_title(f"{symbol.upper()} – Close vs MA({window_days})")
    ax.set_xlabel("Date")
    ax.set_ylabel("Price")

    # Ładne daty na osi X
    locator = AutoDateLocator()
    formatter = AutoDateFormatter(locator)
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(formatter)
    fig.autofmt_xdate()

    ax.grid(True, linestyle="--", alpha=0.3)
    ax.legend()

    os.makedirs(plots_dir, exist_ok=True)
    out_name = os.path.basename(ma_path).replace(".csv", "_plot.png")
    out_path = os.path.join(plots_dir, out_name)

    fig.tight_layout()
    fig.savefig(out_path, dpi=120)
    plt.close(fig)

    print(f"Saved plot: {out_path}")


def plot_all_mas_for_symbol(symbol: str, data_dir: str = "data", last_n: int = 250):
    """
    Dla danego symbolu:
    - ładuje dzienne ceny z prices/
    - znajduje wszystkie pliki MA w ma/
    - generuje wykresy Close vs MA(X) do plots/
    """
    symbol_upper = symbol.upper()
    symbol_lower = symbol.lower()

    base_dir = os.path.join(data_dir, symbol_upper)
    ma_dir = os.path.join(base_dir, "ma")
    plots_dir = os.path.join(base_dir, "plots")

    daily_df = load_daily_prices(symbol, data_dir=data_dir)

    pattern = os.path.join(ma_dir, f"{symbol_lower}_1d_ma_*.csv")
    ma_files = sorted(glob.glob(pattern))

    if not ma_files:
        print(f"Nie znaleziono plików MA w {ma_dir}")
        return

    for ma_path in ma_files:
        plot_close_vs_ma(
            symbol=symbol,
            daily_df=daily_df,
            ma_path=ma_path,
            plots_dir=plots_dir,
            last_n=last_n,
        )


if __name__ == "__main__":
    # np. dla AAPL:
    plot_all_mas_for_symbol("AAPL", data_dir="data", last_n=250)
