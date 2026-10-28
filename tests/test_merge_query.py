from pc_price_pipeline.warehouse.merge import build_merge_query
from pc_price_pipeline.warehouse.schemas import FACT_PRICES_SCHEMA


def test_fact_prices_merges_on_its_natural_key():
    query = build_merge_query(
        "ds.fact_prices", "ds.staging_x", [c["name"] for c in FACT_PRICES_SCHEMA], "fact_prices"
    )

    assert "PARTITION BY product_key, retailer_key, price_date, source_url" in query
    assert "target.retailer_key = source.retailer_key" in query
    assert "FROM `ds.staging_x`" in query


def test_unlisted_tables_merge_on_product_key():
    query = build_merge_query("ds.dim_cpu_specs", "ds.staging_x", ["product_key", "socket"], "dim_cpu_specs")

    assert "PARTITION BY product_key\n" in query
    assert "ON target.product_key = source.product_key\n" in query
