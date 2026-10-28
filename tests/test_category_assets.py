import pytest
import pandas as pd
import dagster as dg
from dataclasses import replace
from unittest.mock import MagicMock, create_autospec, patch
from pc_price_pipeline.categories import CATEGORIES
from pc_price_pipeline.assets.factory import build_category_assets
from pc_price_pipeline.scrapers.newegg.newegg_scraper_curl import NeweggCurlScraper
from pc_price_pipeline.warehouse.resource import BigQueryResource
from pc_price_pipeline.warehouse.schemas import StarTables

ROW = {
    "raw_name": "AMD Ryzen 7 5800X 8-Core 3.8 GHz Socket AM4 105W Processor",
    "raw_price": 100.0,
    "store": "Newegg",
    "category": "CPU",
    "scraped_at": pd.Timestamp("2026-01-25 22:07:35", tz="UTC"),
    "source_url": "https://example.com/p",
}


@pytest.fixture
def scraper():
    # autospec keeps the fake honest: calling fetch_response with the wrong arguments fails
    return fake_scraper("newegg", spec=NeweggCurlScraper)


def fake_scraper(retailer, spec=NeweggCurlScraper):
    fake = create_autospec(spec, instance=True)
    fake.retailer = retailer
    fake.fetch_response.side_effect = lambda category, url: iter([{**ROW, "source_url": url}])
    return fake


def get_category(name):
    return next(category for category in CATEGORIES if category.name == name)


@pytest.mark.parametrize("category", CATEGORIES, ids=lambda category: category.name)
def test_category_builds_four_assets_with_stable_names(category, scraper):
    assets = build_category_assets(category, [scraper])

    keys = [key.to_user_string() for asset in assets for key in asset.keys]
    assert keys == [
        f"raw_{category.plural}",
        f"cleaned_{category.plural}",
        f"transformed_{category.plural}",
        f"store_{category.plural}",
    ]


@pytest.mark.parametrize("category", CATEGORIES, ids=lambda category: category.name)
def test_category_specs_table_matches_its_schema_name(category):
    assert category.specs_table == f"dim_{category.name}_specs"
    assert category.listings


def test_raw_asset_scrapes_every_url_and_writes_raw_prices(scraper):
    category = get_category("motherboard")  # has two listing urls
    raw_asset = build_category_assets(category, [scraper])[0]
    bigquery = MagicMock()

    with patch("pc_price_pipeline.assets.factory.write_star") as write_star:
        result = raw_asset(bigquery=bigquery)

    urls = category.listings["newegg"]
    assert [call.args for call in scraper.fetch_response.call_args_list] == [("MOTHERBOARD", url) for url in urls]
    assert len(result) == len(urls)
    assert write_star.call_args.args[0] is bigquery
    assert write_star.call_args.args[2] == "raw_prices"


def test_category_chain_materializes_from_scrape_to_store(scraper):
    category = get_category("cpu")
    assets = build_category_assets(category, [scraper])

    def fake_embeddings(df):
        df["product_embedding"] = [[0.1, 0.2]] * len(df)
        return df

    def fake_matching(bigquery, df):
        return df.assign(match_confidence=1.0, match_method="exact_match", is_approved=True)

    with patch("pc_price_pipeline.assets.factory.write_star"), \
         patch("pc_price_pipeline.assets.factory.write_star_tables") as write_star_tables, \
         patch("pc_price_pipeline.assets.factory.generate_product_embeddings", side_effect=fake_embeddings), \
         patch("pc_price_pipeline.assets.factory.match_intermediate_to_existing_products", side_effect=fake_matching):
        result = dg.materialize(assets, resources={"bigquery": BigQueryResource(project_id="test")})

    assert result.success

    _, tables, specs_table, specs_schema = write_star_tables.call_args.args
    assert isinstance(tables, StarTables)
    assert tables.dim_products.iloc[0]["product_name"] == "AMD RYZEN 7 5800X"
    assert tables.fact_prices.iloc[0]["price"] == 100.0
    assert tables.fact_prices.iloc[0]["retailer_key"] == "newegg"
    assert specs_table == "dim_cpu_specs"
    assert specs_schema == category.transformer.specs_schema


def test_every_scraper_runs_over_its_own_retailers_listings():
    cpu = get_category("cpu")
    category = replace(cpu, listings={"newegg": ["https://newegg/1"], "bestbuy": ["https://bestbuy/1", "https://bestbuy/2"]})
    newegg, bestbuy = fake_scraper("newegg"), fake_scraper("bestbuy")
    raw_asset = build_category_assets(category, [newegg, bestbuy])[0]

    with patch("pc_price_pipeline.assets.factory.write_star"):
        result = raw_asset(bigquery=MagicMock())

    assert [call.args[1] for call in newegg.fetch_response.call_args_list] == ["https://newegg/1"]
    assert [call.args[1] for call in bestbuy.fetch_response.call_args_list] == ["https://bestbuy/1", "https://bestbuy/2"]
    assert result["source_url"].tolist() == ["https://newegg/1", "https://bestbuy/1", "https://bestbuy/2"]


def test_adding_a_scraper_does_not_change_asset_names(scraper):
    category = get_category("gpu")
    one = build_category_assets(category, [scraper])
    two = build_category_assets(category, [scraper, fake_scraper("bestbuy")])

    assert [asset.key for asset in one] == [asset.key for asset in two]


def test_scraper_that_handles_no_listings_is_skipped(scraper):
    category = get_category("cpu")
    idle = fake_scraper("bestbuy")
    raw_asset = build_category_assets(category, [scraper, idle])[0]

    with patch("pc_price_pipeline.assets.factory.write_star"):
        raw_asset(bigquery=MagicMock())

    idle.fetch_response.assert_not_called()


def test_listings_for_a_retailer_without_a_scraper_are_an_error(scraper):
    category = replace(get_category("cpu"), listings={"newegg": ["u"], "bestbuy": ["u"]})

    with pytest.raises(ValueError, match="bestbuy"):
        build_category_assets(category, [scraper])


def test_two_scrapers_for_the_same_retailer_are_an_error(scraper):
    with pytest.raises(ValueError, match="share a retailer"):
        build_category_assets(get_category("cpu"), [scraper, fake_scraper("newegg")])
