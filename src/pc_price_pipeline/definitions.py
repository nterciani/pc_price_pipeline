import os
from dagster import Definitions

from .assets.factory import build_category_assets
from .categories import CATEGORIES
from .scrapers import SCRAPERS
from .jobs import daily_etl_job
from .warehouse.resource import BigQueryResource

all_assets = [asset for category in CATEGORIES for asset in build_category_assets(category, SCRAPERS)]

defs = Definitions(
    assets=all_assets,
    jobs=[daily_etl_job],
    resources={
        "bigquery": BigQueryResource(project_id=os.getenv("GCP_PROJECT_ID", "pc-price-pipeline")),
    },
)
