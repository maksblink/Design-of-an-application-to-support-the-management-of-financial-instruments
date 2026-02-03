import os
import re
import pandas as pd


def build_ma_signal_file(ma_file: str, daily_prices_file: str, output_dir: str) -> str:
    """
    Na bazie pliku MA (Average) i dziennych cen buduje plik z sygnałami
    + przyszłymi % ruchami (1..10 dni).

    Logika sygnału (NOWA):
    - najpierw wykrywamy lokalne minima (pivot-low) na średniej:
        pivot-low w dniu T0: Average(T-1) > Average(T0) < Average(T+1)
    - SYGNAŁ ustawiamy na NASTĘPNY DZIEŃ po lokalnym minimum:
        sygnał w dniu T1 = T0 + 1
      czyli "wchodzimy w pozycję", kiedy średnia zaczyna wychodzić z dołka
    - dni, dla których nie możemy ocenić kształtu (za mało punktów / NaN):
        Signal = "ned"
    - dni z poprawnymi danymi, ale bez sygnału: Signal = False

    window_days używamy tylko do nazewnictwa pliku wynikowego:
    TICKER_1d_ma_XXX_signals.csv
    """

    # ---- Nazewnictwo: wyciągamy ticker i okno MA z nazwy pliku ----
    match = re.match(r"(.+?)_1d_ma_(\d+)\.csv", os.path.basename(ma_file))
    if not match:
        raise ValueError("ma_file name must be like: TICKER_1d_ma_XXX.csv")

    ticker = match.group(1)
    window_days = int(match.group(2))  # używane już tylko do nazwy pliku

    # ---- Wczytujemy MA ----
    df = pd.read_csv(ma_file)
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    # kolumna Average może mieć np. "ned" -> konwersja na NaN
    df["Average"] = pd.to_numeric(df["Average"], errors="coerce")
    df = (
        df.dropna(subset=["Date"])
          .sort_values("Date")
          .reset_index(drop=True)
    )

    # ---- Wczytujemy ceny dzienne ----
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

    # ---- Kolumny wyjściowe ----
    cols = ["Date", "Signal"]
    cols += [f"How_much_up_next_{d}d" for d in range(1, 11)]
    cols += [f"How_much_down_next_{d}d" for d in range(1, 11)]

    n = len(df)

    # ---- 1. WYKRYWAMY pivot-low NA ŚREDNIEJ (w dniu T0) ----
    pivot_low = [False] * n
    for i in range(1, n - 1):
        prev_avg = df.loc[i - 1, "Average"]
        curr_avg = df.loc[i, "Average"]
        next_avg = df.loc[i + 1, "Average"]

        # jeśli gdzieś NaN -> nie da się ocenić
        if pd.isna(prev_avg) or pd.isna(curr_avg) or pd.isna(next_avg):
            continue

        if (prev_avg > curr_avg) and (curr_avg < next_avg):
            pivot_low[i] = True  # lokalne minimum na dniu i

    # ---- 2. BUDUJEMY WIERSZE: sygnał dzień PO lokalnym minimum ----
    rows = []

    for i in range(n):
        current_date = df.loc[i, "Date"]

        # Domyślnie: brak sygnału
        signal = False

        # Dla sygnału w dniu i patrzymy na pivot-low w dniu (i-1),
        # bo sygnał ma być "wyjście z dołka".
        if i == 0 or i == n - 1:
            # pierwszy i ostatni dzień – nie oceniamy
            signal = "ned"
        else:
            # potrzebujemy trójki (i-2, i-1, i) do oceny pivot-low na i-1
            # => i musi być >= 2
            if i < 2:
                signal = "ned"
            else:
                # sprawdzamy, czy dzień (i-1) był pivot-low
                # ALE upewniamy się, że trójka (i-2, i-1, i) ma sensowne dane
                prev_prev = df.loc[i - 2, "Average"]
                prev = df.loc[i - 1, "Average"]
                curr = df.loc[i, "Average"]

                if pd.isna(prev_prev) or pd.isna(prev) or pd.isna(curr):
                    signal = "ned"
                else:
                    # pivot-low wcześniej wyliczony na (i-1)
                    is_after_pivot = pivot_low[i - 1]
                    signal = bool(is_after_pivot)

        row = {"Date": current_date, "Signal": signal}

        # ---- 3. LICZENIE PRZYSZŁYCH RUCHÓW DLA DNI Z SYGNAŁEM ----
        if signal is True:
            # Mamy sygnał -> liczymy przyszłe ruchy od aktualnego close
            try:
                current_close = prices.loc[current_date, "Close"]
                if isinstance(current_close, pd.Series):
                    current_close = current_close.iloc[0]
            except KeyError:
                # Brak ceny dla tej daty -> nie da się policzyć, oznaczamy "ned"
                for d in range(1, 11):
                    row[f"How_much_up_next_{d}d"] = "ned"
                    row[f"How_much_down_next_{d}d"] = "ned"
                rows.append(row)
                continue

            # Dla każdego horyzontu 1..10 dni liczymy max High i min Low z kolejnych dni
            for d in range(1, 11):
                future_index = i + d
                if future_index < n:
                    future_highs = []
                    future_lows = []

                    # Zbieramy High/Low z kolejnych d dni po sygnale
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
                    # Za krótka seria, brak danych dalej
                    row[f"How_much_up_next_{d}d"] = "ned"
                    row[f"How_much_down_next_{d}d"] = "ned"

        elif signal is False:
            # Dzień normalny, bez sygnału -> oznaczamy "na"
            for d in range(1, 11):
                row[f"How_much_up_next_{d}d"] = "na"
                row[f"How_much_down_next_{d}d"] = "na"
        else:
            # signal == "ned" -> nie liczymy nic, wszystko "ned"
            for d in range(1, 11):
                row[f"How_much_up_next_{d}d"] = "ned"
                row[f"How_much_down_next_{d}d"] = "ned"

        rows.append(row)

    out_df = pd.DataFrame(rows, columns=cols)

    # ---- Nazwa pliku wynikowego (tu używamy window_days) ----
    fname = f"{ticker}_1d_ma_{window_days:03d}_signals.csv"
    out_path = os.path.join(output_dir, fname)

    os.makedirs(output_dir, exist_ok=True)
    out_df.to_csv(out_path, index=False)
    print(f"Saved signals to {out_path}")
    return out_path
