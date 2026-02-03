import os
import pandas as pd


def build_ma_file_for_window(input_file: str, window_days: int, output_dir: str) -> str:
    """
    Tworzy plik z moving average (średnią Close) z ostatnich window_days.
    Zapisuje w output_dir, np. data/AAPL/ma/aapl_1d_ma_005.csv
    """
    df = pd.read_csv(input_file)

    df = df.dropna(subset=["Date"])
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df["Close"] = pd.to_numeric(df["Close"], errors="coerce")

    df = df.dropna(subset=["Date", "Close"])
    df = df.sort_values("Date").reset_index(drop=True)

    rows = []
    for i in range(len(df)):
        current_date = df.loc[i, "Date"]
        start_idx = max(0, i - window_days + 1)
        window = df.iloc[start_idx : i + 1]

        if len(window) < window_days:
            avg_close = "ned"
            next_day = False
        else:
            avg_close = f"{window['Close'].mean():.15f}"
            date_diffs = window["Date"].diff().dt.days.dropna()
            next_day = (date_diffs > 1).any()

        rows.append([current_date, avg_close, next_day])

    output_df = pd.DataFrame(rows, columns=["Date", "Average", "Next_day"])

    ticker = os.path.basename(input_file).split("_")[0]
    fname = f"{ticker}_1d_ma_{window_days:03d}.csv"
    out_path = os.path.join(output_dir, fname)

    os.makedirs(output_dir, exist_ok=True)
    output_df.to_csv(out_path, index=False)
    print(f"Saved MA({window_days}) to {out_path}")
    return out_path
