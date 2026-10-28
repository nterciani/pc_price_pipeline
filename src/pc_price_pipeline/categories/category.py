from dataclasses import dataclass
from pc_price_pipeline.transform.transformer import Transformer


@dataclass(frozen=True)
class Category:
    name: str                   # "gpu": dim_gpu_specs, scraped category label "GPU"
    plural: str                 # "gpus": asset names (raw_gpus, ...) and Dagster group
    listings: dict[str, list[str]]  # retailer -> listing pages to scrape, keys match Scraper.retailer
    transformer: Transformer

    @property
    def label(self) -> str:
        return self.name.upper()

    @property
    def specs_table(self) -> str:
        return f"dim_{self.name}_specs"
