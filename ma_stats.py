import pandas as pd
import csv
from typing import Iterable, Optional


# --- Pomocnicze: interpretacja wartości w kolumnie "Signal" --- #

def is_signal_true(signal) -> bool:
    """Zwraca True, jeśli wartość sygnału oznacza 'prawdziwy' sygnał."""
    return (signal is True) or (signal == "True")


def is_signal_false(signal) -> bool:
    """Zwraca True, jeśli wartość sygnału oznacza 'fałszywy' sygnał."""
    return (signal is False) or (signal == "False")


# --- 1. Proste statystyki sygnałów --- #

def write_signal_summary(df: pd.DataFrame, output_writer: csv.writer) -> None:
    """Zapisuje do CSV liczbę sygnałów True / False."""
    true_count = df["Signal"].apply(is_signal_true).sum()
    false_count = df["Signal"].apply(is_signal_false).sum()

    output_writer.writerow(["Signal Summary"])
    output_writer.writerow(["True", true_count])
    output_writer.writerow(["False", false_count])


# --- 2. Rozkład sygnałów po godzinach --- #

def write_signal_hour_distribution(df: pd.DataFrame, output_writer: csv.writer) -> None:
    """
    Zapisuje rozkład sygnałów True po godzinach.
    Przy danych dziennych większość sygnałów wyląduje w godzinie 0.
    """
    if "Date" not in df:
        raise ValueError("Column 'Date' is required for hour distribution.")

    df = df.copy()
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df["Hour"] = df["Date"].dt.hour

    true_mask = df["Signal"].apply(is_signal_true)
    hour_distribution = (
        df[true_mask].groupby("Hour").size().reindex(range(24), fill_value=0)
    )

    output_writer.writerow(["Signal Distribution by Hour"])
    for hour, count in hour_distribution.items():
        output_writer.writerow([hour, count])


# --- 3. Rozkład sygnałów po dniach tygodnia --- #

def write_signal_weekday_distribution(df: pd.DataFrame, output_writer: csv.writer) -> None:
    """
    Zapisuje rozkład sygnałów True po dniu tygodnia:
    0 = poniedziałek, ..., 6 = niedziela.
    """
    if "Date" not in df:
        raise ValueError("Column 'Date' is required for weekday distribution.")

    df = df.copy()
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df["DayOfWeek"] = df["Date"].dt.dayofweek

    true_mask = df["Signal"].apply(is_signal_true)
    day_distribution = (
        df[true_mask].groupby("DayOfWeek").size().reindex(range(7), fill_value=0)
    )

    output_writer.writerow(["Signal Distribution by DayOfWeek (0=Mon,...,6=Sun)"])
    for day, count in day_distribution.items():
        output_writer.writerow([day, count])


# --- 4. Skuteczność sygnałów dla jednego progu --- #

def write_signal_success_rate_for_threshold(
    signal_true_df: pd.DataFrame,
    columns_to_check: list[str],
    threshold: float,
    output_writer: csv.writer,
) -> None:
    """
    Dla danego progu (np. -10.0) liczy ile razy dla sygnałów True
    dany procentowy ruch (kolumny How_much_...) był >= threshold
    i ile razy < threshold.
    """
    success_counts = {
        col: {
            "True": (signal_true_df[col] >= threshold).sum(),
            "False": (signal_true_df[col] < threshold).sum(),
        }
        for col in columns_to_check
    }

    output_writer.writerow([f"Signal Success Rate (Threshold: {threshold})"])
    for col, counts in success_counts.items():
        output_writer.writerow(
            [col, "True", counts["True"], "False", counts["False"]]
        )


# --- 5. Główna funkcja: pełny raport statystyk --- #

def generate_signal_statistics_report(
    input_file: str,
    output_file: str,
    thresholds: Optional[Iterable[float]] = None,
) -> None:
    """
    Tworzy pełny raport statystyk sygnałów:
    - podsumowanie liczby sygnałów True/False
    - rozkład po godzinach
    - rozkład po dniach tygodnia
    - skuteczność sygnałów dla różnych progów
    """
    # low_memory=False -> brak DtypeWarning przy mieszanych typach kolumn
    df = pd.read_csv(input_file, low_memory=False)

    # Domyślny zakres progów: od -25.0 do 25.0 co 0.1 (501 progów)
    if thresholds is None:
        thresholds = [round(x * 0.1, 1) for x in range(-50, 51)]

    with open(output_file, mode="w", newline="") as file:
        writer = csv.writer(file)

        # 1. Podstawowe statystyki sygnałów
        write_signal_summary(df, writer)
        writer.writerow([])

        # 2. Rozkład sygnałów po godzinach
        write_signal_hour_distribution(df, writer)
        writer.writerow([])

        # 3. Rozkład sygnałów po dniach tygodnia
        write_signal_weekday_distribution(df, writer)
        writer.writerow([])

        # ---- Przygotowanie do obliczeń skuteczności (raz, nie w każdej pętli) ---- #
        columns_to_check = [
            col
            for col in df.columns
            if col.startswith("How_much_up_") or col.startswith("How_much_down_")
        ]

        signal_true_df = df[df["Signal"].apply(is_signal_true)].copy()

        for col in columns_to_check:
            signal_true_df[col] = pd.to_numeric(signal_true_df[col], errors="coerce")

        # 4. Skuteczność dla kolejnych progów (już na przetworzonym DataFrame)
        for threshold in thresholds:
            write_signal_success_rate_for_threshold(
                signal_true_df, columns_to_check, threshold, writer
            )
            writer.writerow([])
