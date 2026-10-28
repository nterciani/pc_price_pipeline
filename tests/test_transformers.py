import pytest

from pc_price_pipeline.categories.cpu import CpuTransformer
from pc_price_pipeline.transform.cleaner import clean_raw_data
from pc_price_pipeline.transform.transformer import Transformer
from pc_price_pipeline.warehouse.schemas import FACT_VECTOR_SEARCH_SCHEMA, StarTables


def test_base_transformer_cannot_be_instantiated():
    with pytest.raises(TypeError):
        Transformer()


def test_subclass_must_implement_both_hooks():
    class MissingGetName(Transformer):
        brand_pattern = ""
        specs_schema = []

        def get_specs(self, df):
            return df

    with pytest.raises(TypeError):
        MissingGetName()


def test_to_star_returns_four_frames_without_external_services(raw_listing):
    raw = raw_listing(
        "AMD Ryzen 7 5800X 8-Core 3.8 GHz Socket AM4 105W Processor",
        "CPU",
    )
    transformer = CpuTransformer()
    intermediate = transformer.to_intermediate(clean_raw_data(raw))

    # the columns the transformed asset adds between to_intermediate and to_star
    intermediate["product_embedding"] = [[0.1, 0.2]]
    intermediate["match_confidence"] = 1.0
    intermediate["match_method"] = "exact"
    intermediate["is_approved"] = True

    tables = transformer.to_star(intermediate)

    assert isinstance(tables, StarTables)
    assert len(tables) == 4
    assert "product_key" in tables.dim_products.columns
    assert "product_key" in tables.dim_specs.columns
    assert "price" in tables.fact_prices.columns
    assert [column["name"] for column in FACT_VECTOR_SEARCH_SCHEMA] == list(tables.fact_vector_search.columns)
