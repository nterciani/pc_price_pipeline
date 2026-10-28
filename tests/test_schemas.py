import pytest

from pc_price_pipeline.categories import CATEGORIES
from pc_price_pipeline.warehouse import schemas

SHARED_SCHEMA_NAMES = [
    "RAW_PRICES_SCHEMA",
    "DIM_PRODUCTS_SCHEMA",
    "FACT_PRICES_SCHEMA",
    "FACT_VECTOR_SEARCH_SCHEMA",
    "DIM_RETAILERS_SCHEMA",
]


def assert_valid_schema(schema):
    names = [column["name"] for column in schema]

    assert names
    assert len(names) == len(set(names))
    assert all("type" in column for column in schema)


@pytest.mark.parametrize("schema_name", SHARED_SCHEMA_NAMES)
def test_shared_schema_has_unique_named_columns(schema_name):
    assert_valid_schema(getattr(schemas, schema_name))


@pytest.mark.parametrize("category", CATEGORIES, ids=lambda category: category.name)
def test_category_specs_schema_has_unique_named_columns(category):
    assert_valid_schema(category.transformer.specs_schema)


@pytest.mark.parametrize("category", CATEGORIES, ids=lambda category: category.name)
def test_category_specs_schema_has_the_join_key_and_review_flag(category):
    names = [column["name"] for column in category.transformer.specs_schema]

    assert names[0] == "product_key"
    assert "needs_review" in names


def test_fact_price_schema_contains_star_schema_keys():
    names = {column["name"] for column in schemas.FACT_PRICES_SCHEMA}

    assert {"price_date", "product_key", "retailer_key", "price"} <= names


def test_merge_keys_are_columns_of_their_tables():
    tables = {
        "raw_prices": schemas.RAW_PRICES_SCHEMA,
        "fact_prices": schemas.FACT_PRICES_SCHEMA,
        "fact_vector_search": schemas.FACT_VECTOR_SEARCH_SCHEMA,
    }

    for table_name, keys in schemas.MERGE_KEYS.items():
        columns = {column["name"] for column in tables[table_name]}

        assert set(keys) <= columns
