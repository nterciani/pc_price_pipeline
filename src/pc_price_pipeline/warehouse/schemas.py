import pandas as pd
from typing import NamedTuple

RAW_PRICES_SCHEMA = [
    {"name": "raw_name", "type": "STRING"},
    {"name": "raw_price", "type": "FLOAT"},
    {"name": "store", "type": "STRING"},
    {"name": "category", "type": "STRING"},
    {"name": "scraped_at", "type": "TIMESTAMP"},
    {"name": "source_url", "type": "STRING"},
]

FACT_PRICES_SCHEMA = [
    {"name": "price_date", "type": "TIMESTAMP"},
    {"name": "product_key", "type": "STRING"},
    {"name": "retailer_key", "type": "STRING"},
    {"name": "product_category", "type": "STRING"},
    {"name": "price", "type": "FLOAT"},
    {"name": "source_url", "type": "STRING"},
]

FACT_VECTOR_SEARCH_SCHEMA = [
    {"name": "product_key", "type": "STRING"},
    {"name": "raw_name", "type": "STRING"},
    {"name": "product_category", "type": "STRING"},
    {"name": "match_confidence", "type": "FLOAT"},
    {"name": "match_method", "type": "STRING"},
    {"name": "is_approved", "type": "BOOLEAN"},
    {"name": "scraped_at", "type": "TIMESTAMP"},
]

DIM_PRODUCTS_SCHEMA = [
    {"name": "product_key", "type": "STRING"},
    {"name": "product_embedding", "type": "FLOAT64", "mode": "REPEATED"},
    {"name": "product_name", "type": "STRING"},
    {"name": "product_brand", "type": "STRING"},
    {"name": "product_category", "type": "STRING"},
]

DIM_RETAILERS_SCHEMA = [
    {"name": "retailer_key", "type": "STRING"}, # ex: bestbuy_us, bestbuy_ca
    {"name": "retailer_name", "type": "STRING"}, # ex: Best Buy
    {"name": "retailer_domain", "type": "STRING"}, # ex: bestbuy.com, bestbuy.ca
    {"name": "retailer_country", "type": "STRING"}, # ex: UNITED STATES, CANADA
]


class StarTables(NamedTuple):
    """The four tables a category transforms into, written to BigQuery together."""
    dim_products: pd.DataFrame
    dim_specs: pd.DataFrame
    fact_prices: pd.DataFrame
    fact_vector_search: pd.DataFrame


# Columns that identify a row when merging a staging table into each star table.
# Tables not listed here (dim_products, dim_*_specs) merge on product_key.
DEFAULT_MERGE_KEYS = ["product_key"]
MERGE_KEYS = {
    "raw_prices": ["raw_name", "scraped_at", "source_url"],
    "fact_prices": ["product_key", "retailer_key", "price_date", "source_url"],
    "fact_vector_search": ["product_key", "raw_name", "scraped_at"],
}
