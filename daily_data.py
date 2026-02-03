import os
import pandas as pd


def update_daily_prices(symbol: str, outfile: str) -> bool:
    """
    Aktualizuje plik CSV z dziennymi danymi:
    - jeśli plik nie istnieje -> pobiera całą historię i zapisuje
    - jeśli plik istnieje -> dopisuje tylko brakujące dni

    :param symbol: np. "AAPL"
    :param outfile: pełna ścieżka, np. "data/AAPL/prices/aapl_1d_prices.csv"
    :return: True, jeśli plik zmieniono (dodano nowe wiersze lub utworzono nowy)
    """

    code = symbol.lower() + ".us"
    url = f"https://stooq.pl/q/d/l/?s={code}&i=d"

    print("Pobieram dane z:", url)
    df_new = pd.read_csv(url)

    df_new = df_new.rename(
        columns={
            "Data": "Date",
            "Otwarcie": "Open",
            "Najwyzszy": "High",
            "Najnizszy": "Low",
            "Zamkniecie": "Close",
            "Wolumen": "Volume",
        }
    )

    df_new["Date"] = pd.to_datetime(df_new["Date"])
    df_new = df_new.sort_values("Date")

    updated = False

    if os.path.exists(outfile):
        print(f"Plik {outfile} istnieje – wczytuję stare dane.")
        df_old = pd.read_csv(outfile)
        df_old["Date"] = pd.to_datetime(df_old["Date"])
        df_old = df_old.sort_values("Date")

        last_date = df_old["Date"].max()
        print("Ostatnia data w pliku:", last_date.date())

        df_increment = df_new[df_new["Date"] > last_date]

        if df_increment.empty:
            print("Brak nowych danych – plik jest już aktualny.")
            df_all = df_old
            updated = False
        else:
            print(f"Nowe wiersze do dodania: {len(df_increment)}")
            df_all = pd.concat([df_old, df_increment], ignore_index=True)
            updated = True
    else:
        print(f"Plik {outfile} nie istnieje – tworzę nowy.")
        df_all = df_new
        updated = True

    df_all = df_all.sort_values("Date")

    # zapewniamy istnienie katalogu
    out_dir = os.path.dirname(outfile)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    df_all.to_csv(outfile, index=False)

    print(f"Zapisano {len(df_all)} wierszy do pliku: {outfile}")
    print(
        "Zakres dat:",
        df_all["Date"].min().date(),
        "->",
        df_all["Date"].max().date(),
    )

    return updated


if __name__ == "__main__":
    update_daily_prices(
        symbol="AAPL",
        outfile=os.path.join("data", "AAPL", "prices", "aapl_1d_prices.csv"),
    )
