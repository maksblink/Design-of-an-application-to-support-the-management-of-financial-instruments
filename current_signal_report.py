import os
import glob
import re
import pandas as pd


def _prices_path(symbol: str, data_dir: str) -> str:
    symbol_upper = symbol.upper()
    symbol_lower = symbol.lower()
    return os.path.join(data_dir, symbol_upper, "prices", f"{symbol_lower}_1d_prices.csv")


def _signals_pattern(symbol: str, data_dir: str) -> str:
    symbol_upper = symbol.upper()
    symbol_lower = symbol.lower()
    signals_dir = os.path.join(data_dir, symbol_upper, "signals")
    return os.path.join(signals_dir, f"{symbol_lower}_1d_ma_*_signals.csv")


def _extract_window_from_filename(path: str) -> int:
    """
    aapl_1d_ma_005_signals.csv -> 5
    """
    base = os.path.basename(path)
    m = re.match(r".+_1d_ma_(\d+)_signals\.csv", base)
    if not m:
        return 0
    return int(m.group(1))


def _load_last_price_date(symbol: str, data_dir: str = "data") -> pd.Timestamp:
    """
    Zwraca ostatnią datę notowań z pliku prices.
    """
    prices_path = _prices_path(symbol, data_dir)
    if not os.path.exists(prices_path):
        raise FileNotFoundError(f"Nie znaleziono pliku z cenami: {prices_path}")

    df = pd.read_csv(prices_path)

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
    df = df.dropna(subset=["Date"])
    return df["Date"].max()


def _detect_horizons_from_columns(df: pd.DataFrame) -> list[int]:
    """
    Wyciąga wszystkie X z kolumn How_much_up_next_Xd / How_much_down_next_Xd.
    """
    horizons = set()
    for col in df.columns:
        m_up = re.match(r"How_much_up_next_(\d+)d$", col)
        m_down = re.match(r"How_much_down_next_(\d+)d$", col)
        if m_up:
            horizons.add(int(m_up.group(1)))
        if m_down:
            horizons.add(int(m_down.group(1)))
    return sorted(horizons)


def _analyze_signals_file(
    signals_path: str,
    last_price_date: pd.Timestamp,
    horizons=None,
    max_days_since_signal: int | None = None,
):
    """
    Analizuje JEDEN plik *_signals.csv:

    - sprawdza, kiedy był ostatni sygnał (Signal == True),
    - jeśli był nie dalej niż max_days_since_signal dni temu,
      zwraca statystyki historyczne dla wszystkich dostępnych horyzontów.
    """
    df = pd.read_csv(signals_path)
    if "Date" not in df.columns or "Signal" not in df.columns:
        return None

    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df = df.dropna(subset=["Date"])

    # Zamieniamy Signal na prawdziwy bool (może być True / False / string)
    def to_bool(x):
        if isinstance(x, bool):
            return x
        if isinstance(x, str):
            return x.strip().lower() == "true"
        return False

    df["Signal_bool"] = df["Signal"].apply(to_bool)

    mask_true = df["Signal_bool"]
    if not mask_true.any():
        return None

    # jeśli horyzonty nie podane z zewnątrz – wykryj z kolumn
    if horizons is None:
        horizons = _detect_horizons_from_columns(df)

    if not horizons:
        return None

    # jeśli max_days_since_signal nie podane – użyj maksymalnego horyzontu
    if max_days_since_signal is None:
        max_days_since_signal = max(horizons)

    last_signal_date = df.loc[mask_true, "Date"].max()
    days_since_signal = (last_price_date - last_signal_date).days

    # jeżeli sygnał jest zbyt stary lub z przyszłości – pomijamy
    if days_since_signal < 0 or days_since_signal > max_days_since_signal:
        return None

    stats_per_horizon = {}

    for d in horizons:
        up_col = f"How_much_up_next_{d}d"
        down_col = f"How_much_down_next_{d}d"

        if up_col not in df.columns or down_col not in df.columns:
            continue

        subset = df.loc[mask_true, [up_col, down_col]].replace(
            {"na": None, "ned": None}
        )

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


def report_current_signals_for_symbol(
    symbol: str,
    data_dir: str = "data",
    horizons=None,
    max_days_since_signal: int | None = None,
):
    """
    Główny raport:

    - sprawdza, czy w ostatnich max_days_since_signal dniach
      (domyślnie: max dostępny horyzont z pliku) pojawił się sygnał
      w którymkolwiek z plików *_signals.csv,
    - dla każdego takiego MA wypisuje oczekiwany wzrost / spadek
      i prawdopodobieństwa na podstawie historii,
    - horyzonty są automatycznie wykrywane z kolumn *_next_Xd,
      chyba że podasz własną listę w parametrze horizons.
    """
    last_price_date = _load_last_price_date(symbol, data_dir=data_dir)
    print(f"Ostatnia dostępna sesja: {last_price_date.date()}")

    pattern = _signals_pattern(symbol, data_dir)
    signals_files = sorted(glob.glob(pattern))

    if not signals_files:
        print("Brak plików sygnałów.")
        return

    active = []
    for path in signals_files:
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
        # jeśli max_days_since_signal było None, to w środku przyjęto max(horizons)
        eff_max = max_days_since_signal if max_days_since_signal is not None else "max_horizon"
        print(
            f"Brak świeżych sygnałów w ostatnich {eff_max} dniach "
            f"dla {symbol.upper()}."
        )
        return

    print(
        f"\nZnaleziono {len(active)} aktywnych sygnałów "
        f"dla {symbol.upper()}:\n"
    )

    # ładniej: sortujemy po długości okna MA
    active = sorted(active, key=lambda x: x["window_days"])

    for sig in active:
        w = sig["window_days"]
        last_date = sig["last_signal_date"].date()
        delta = sig["days_since_signal"]

        print(f"=== MA({w}) ===")
        print(f"  Ostatni sygnał: {last_date}  ( {delta} dni temu )")

        for d in sorted(sig["stats_per_horizon"]):
            s = sig["stats_per_horizon"][d]
            print(
                f"    Horyzont {d} dni:"
                f"  średni maks. WZROST: {s['avg_up_pct']:.2f}%"
                f"  (prawd. wzrostu > 0%: {s['p_profit']*100:.1f}%)"
            )
            print(
                f"                 średni maks. SPADEK: {s['avg_down_pct']:.2f}%"
                f"  (prawd. spadku < 0%: {s['p_loss']*100:.1f}%)"
                f"  | liczba sygnałów w historii: {s['n_signals']}"
            )
        print()

    print("Koniec raportu.\n")


if __name__ == "__main__":
    # Najprostsze odpalenie – wszystko auto:
    report_current_signals_for_symbol(
        "AAPL",
        data_dir="data",
        horizons=None,          # None => auto-wykrywanie: 1..10, 1..50 itd.
        max_days_since_signal=None,  # None => max(horyzontów) z pliku
    )
