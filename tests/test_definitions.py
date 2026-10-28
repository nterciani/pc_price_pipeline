from pc_price_pipeline.categories import CATEGORIES
from pc_price_pipeline.definitions import defs


def test_definitions_load_every_category_chain():
    keys = {key.to_user_string() for key in defs.resolve_asset_graph().get_all_asset_keys()}

    assert len(keys) == 4 * len(CATEGORIES)
    assert {"raw_cpus", "store_storage", "transformed_motherboards"} <= keys


def test_daily_job_is_registered():
    assert defs.resolve_job_def("daily_etl_job")
