import pandas as pd
import dagster as dg
from typing import Sequence
from pc_price_pipeline.scrapers.scraper import Scraper
from pc_price_pipeline.categories.category import Category
from pc_price_pipeline.transform.cleaner import clean_raw_data
from pc_price_pipeline.warehouse.resource import BigQueryResource
from pc_price_pipeline.matching.embeddings import generate_product_embeddings
from pc_price_pipeline.warehouse.schemas import RAW_PRICES_SCHEMA, StarTables
from pc_price_pipeline.warehouse.star_writer import write_star, write_star_tables
from pc_price_pipeline.matching.product_matching import match_intermediate_to_existing_products


def build_category_assets(category: Category, scrapers: Sequence[Scraper]) -> list[dg.AssetsDefinition]:
    """
    Builds the raw -> cleaned -> transformed -> store asset chain for one category.
    Asset names are f"{stage}_{category.plural}", e.g. raw_gpus, cleaned_gpus.
    The raw asset runs every scraper over the category's listings for that scraper's retailer,
    so adding a retailer never changes the asset names.
    """
    retailers = [scraper.retailer for scraper in scrapers]
    if len(set(retailers)) != len(retailers):
        raise ValueError(f"Two scrapers share a retailer: {retailers}")
    unscraped = set(category.listings) - set(retailers)
    if unscraped:
        raise ValueError(f"{category.name} has listings for {sorted(unscraped)} but no scraper for them")

    group = category.plural
    raw_key = f"raw_{category.plural}"
    cleaned_key = f"cleaned_{category.plural}"
    transformed_key = f"transformed_{category.plural}"

    @dg.asset(name=raw_key, group_name=group)
    def raw(bigquery: BigQueryResource) -> pd.DataFrame:
        """
        Gathers raw pricing data scraped from online marketplaces.
        This data is unvalidated and may contain errors.
        """
        rows = [
            row
            for scraper in scrapers
            for url in category.listings.get(scraper.retailer, [])
            for row in scraper.fetch_response(category.label, url)
        ]
        raw_df = pd.DataFrame(rows)

        write_star(bigquery, raw_df, "raw_prices", RAW_PRICES_SCHEMA)

        return raw_df

    @dg.asset(name=cleaned_key, group_name=group, ins={"raw_df": dg.AssetIn(raw_key)})
    def cleaned(raw_df: pd.DataFrame) -> pd.DataFrame:
        return clean_raw_data(raw_df)

    @dg.asset(name=transformed_key, group_name=group, ins={"cleaned_df": dg.AssetIn(cleaned_key)})
    def transformed(bigquery: BigQueryResource, cleaned_df: pd.DataFrame) -> StarTables:
        """
        Transforms cleaned data into the star-schema tables: dim_products, dim_*_specs,
        fact_prices and fact_vector_search.
        """
        transformer = category.transformer

        df = transformer.to_intermediate(cleaned_df)
        df = generate_product_embeddings(df)
        df = match_intermediate_to_existing_products(bigquery, df)

        return transformer.to_star(df)

    @dg.asset(name=f"store_{category.plural}", group_name=group, ins={"tables": dg.AssetIn(transformed_key)})
    def store(bigquery: BigQueryResource, tables: StarTables) -> None:
        write_star_tables(bigquery, tables, category.specs_table, category.transformer.specs_schema)

    return [raw, cleaned, transformed, store]
