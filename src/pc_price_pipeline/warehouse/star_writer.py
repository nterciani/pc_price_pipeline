import os
import uuid
import pandas as pd
from pandas_gbq import to_gbq
from google.cloud import bigquery
from google.api_core.exceptions import NotFound
from pc_price_pipeline.warehouse.merge import build_merge_query
from pc_price_pipeline.warehouse.resource import BigQueryResource
from pc_price_pipeline.warehouse.schemas import (
    StarTables,
    DIM_PRODUCTS_SCHEMA,
    FACT_PRICES_SCHEMA,
    FACT_VECTOR_SEARCH_SCHEMA,
)


def get_staging_table_name(table_name: str) -> str:
    """Return a staging name unique to this process and invocation."""
    return f"{table_name}_{os.getpid()}_{uuid.uuid4().hex}"


def write_df_to_staging(bq: BigQueryResource, df: pd.DataFrame, schema: list[dict], staging_table_name: str):
    table = bq.table(f"staging_{staging_table_name}")

    if df.empty:
        raise ValueError(f"{table} is empty — aborting BigQuery write")

    to_gbq(
        df,
        destination_table=table,
        project_id=bq.project_id,
        table_schema=schema,
        if_exists="replace",
        credentials=bq.credentials(),
    )


def drop_staging(bq: BigQueryResource, staging_table_name: str):
    bq.client().delete_table(bq.table(f"staging_{staging_table_name}"), not_found_ok=True)


def ensure_table_exists(bq: BigQueryResource, table_name: str, schema: list[dict]):
    client = bq.client()
    table_id = bq.table(table_name)
    try:
        client.get_table(table_id)
    except NotFound:
        table = bigquery.Table(f"{client.project}.{table_id}")
        table.schema = schema
        client.create_table(table)


def write_star(bq: BigQueryResource, df: pd.DataFrame, table_name: str, schema: list[dict]):
    """Upserts df into a star table: write to a staging table, MERGE it in, then drop the staging table."""
    staging_table_name = get_staging_table_name(table_name)

    write_df_to_staging(bq, df, schema, staging_table_name)
    ensure_table_exists(bq, table_name, schema)

    query = build_merge_query(
        table=bq.table(table_name),
        staging_table=bq.table(f"staging_{staging_table_name}"),
        columns=[col["name"] for col in schema],
        table_name=table_name,
    )
    bq.client().query(query).result()
    drop_staging(bq, staging_table_name)


def write_star_tables(bq: BigQueryResource, tables: StarTables, specs_table: str, specs_schema: list[dict]):
    write_star(bq, tables.dim_products, "dim_products", DIM_PRODUCTS_SCHEMA)
    write_star(bq, tables.dim_specs, specs_table, specs_schema)
    write_star(bq, tables.fact_prices, "fact_prices", FACT_PRICES_SCHEMA)
    write_star(bq, tables.fact_vector_search, "fact_vector_search", FACT_VECTOR_SEARCH_SCHEMA)
