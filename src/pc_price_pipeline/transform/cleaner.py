import pandas as pd

def clean_raw_data(df: pd.DataFrame) -> pd.DataFrame:
    """
    Cleans and validates raw pricing data.
    Removes invalid rows and standardizes formats.
    """
    df = df.copy()

    df["price"] = df["raw_price"]
    df = df.dropna(subset=["price"])
    df = df[df["price"] > 0]

    df["raw_name"] = df["raw_name"].str.replace(r'\s+', ' ', regex=True).str.strip()

    df = df[~df['source_url'].str.contains('ComboDeal', na=False)]

    df["scrape_window"] = df["scraped_at"].dt.floor("1h")

    df = df.drop_duplicates(
        subset=["raw_name", "store", "source_url", "scrape_window"]
    )

    df = df.drop(columns=["scrape_window"])
    
    df = df[
        [
            "raw_name",
            "price",
            "store",
            "category",
            "scraped_at",
            "source_url",
        ]
    ]

    return df
