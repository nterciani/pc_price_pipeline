# PC Market Viewer

An educational data engineering project that collects PC component prices,
normalizes product metadata, matches products over time, and stores the results
in BigQuery for historical analysis.

The pipeline currently runs daily through Dagster and GitHub Actions. Its main
source is Newegg Canada.

## Current Architecture

```text
Newegg Canada
      |
      v
curl + BeautifulSoup scraper
      |
      v
Dagster assets, one chain per component category
      |
      +--> raw prices
      +--> cleaned prices
      +--> category-specific product attributes
      +--> product embeddings and vector matching
      |
      v
BigQuery Warehouse (star schema)
      |
      v
 SQL Analytics
      |
      v
   Power BI
```

## Project Structure

```text
src/pc_price_pipeline/
├── definitions.py       # Dagster entry point: builds every category's assets
├── jobs.py              # daily_etl_job
├── assets/
│   └── factory.py       # build_category_assets(): raw -> cleaned -> transformed -> store
├── categories/          # one file per component type (cpu, gpu, memory, motherboard, psu, storage)
├── scrapers/
│   ├── scraper.py       # Scraper interface
│   └── newegg/          # NeweggCurlScraper (curl_cffi + BeautifulSoup, pagination)
├── transform/           # Transformer base class, cleaning, product keys, text normalization
├── matching/            # product embeddings and BigQuery vector-search matching
├── warehouse/           # BigQuery resource, star-schema definitions, MERGE builder, writer
└── analytics/           # SQL views and the Power BI report
tests/                   # pytest suite (transformers, scrapers, asset wiring, MERGE SQL)
docs/images/             # dashboard screenshots used in this README
```

### How the pieces fit

- **Category** (`categories/<name>.py`) holds everything specific to a component type:
  listing URLs per retailer, the regex patterns, the spec schema, normalization,
  and a `Transformer` subclass that extracts specs and builds the product name.
- **Asset factory** turns a `Category` into four Dagster assets named
  `raw_<plural>`, `cleaned_<plural>`, `transformed_<plural>` and `store_<plural>`
  (for example `raw_gpus`). Every category shares the same chain, so only the
  category file differs.
- **Scrapers** implement `Scraper.fetch_response(category, url)` and declare a
  `retailer` key. The raw asset runs each scraper over the category's listings
  for that retailer.
- **Transformer** is pure DataFrame logic: `to_intermediate()` extracts specs and
  keys, and `to_star()` splits the result into the four warehouse tables.
  Embeddings and product matching run between the two steps in the
  `transformed` asset because they need BigQuery and the model.
- **Warehouse** isolates BigQuery access behind a Dagster resource, so the rest
  of the code does not need GCP credentials to import or test.

### Extending the pipeline

- **New component category:** add `categories/<name>.py` (patterns, specs schema,
  `Transformer` subclass, and a `Category`) and register it in `CATEGORIES` in
  `categories/__init__.py`.
- **New retailer:** add a `Scraper` subclass with a unique `retailer` key, add it
  to `SCRAPERS` in `scrapers/__init__.py`, and add that retailer's listing URLs
  to each category's `listings`. Asset names do not change.

## Implemented Features

### Extraction

- Scrapes CPUs, GPUs, motherboards, memory, PSUs, and storage.
- Records product name, price, retailer, category, timestamp, and source URL.
- Supports scheduled daily ingestion through Dagster and GitHub Actions.

### Transformation

- Cleans prices, names, timestamps, URLs, and duplicate observations.
- Extracts category-specific attributes from product titles.
- Supports CPU, GPU, memory, motherboard, PSU, and storage schemas.
- Generates stable product keys from normalized product attributes.
- Flags records that need review when metadata extraction is incomplete.

### Warehouse Model

The pipeline uses a shared BigQuery star-schema model:

- `dim_products`: product name, brand, category, and embedding.
- `dim_*_specs`: category-specific product attributes.
- `dim_retailers`: retailer name, domain, country.
- `fact_prices`: historical price observations by product and retailer.
- `fact_vector_search`: product matching confidence, method, and approval state.

Raw and intermediate data are also retained within the pipeline to provide
traceabliliy between extraction and transformed data.

### Product Matching

- Loads the embedding model once per Python process with `lru_cache`.
- Generates normalized product embeddings.
- Uses BigQuery vector search to match incoming listings against existing products.
- Stores matching metadata for review and validation.
- Allows recurring listings to be associated with the same product across price observations.

### Orchestration and Automation

- Dagster assets are generated per component category by an asset factory and grouped by category.
- `daily_etl_job` selects the complete set of pipeline assets.
- GitHub Actions runs the ingestion pipeline daily and supports manual executions.

## Data Flow

1. Scrape raw Newegg listings.
2. Clean and validate common price fields.
3. Extract product names and category specifications.
4. Generate product keys and embeddings.
5. Match incoming products against existing BigQuery products.
6. Separate product, specification, price, retailer, and matching data into warehouse tables.
7. Append the current price observations to fact_prices
8. Run SQL analytics against the historical pricing data.
9. Visualize market trends and price changes in Power BI.

## Analytics and Power BI

The project includes a dedicated analytics layer on top of the BigQuery warehouse.

### SQL Analytics
The `src/pc_price_pipeline/analytics/` directory contains reusable SQL queries for preparing data for analysis:

- `price_history.sql` — creates the historical price view used to analyze product prices over time.
- `daily_product_prices.sql` — prepares daily product price data for identifying significant day-to-day price changes.

Additional calculations and interactive measures are handled in Power BI using DAX.

### Power BI Dashboard

The resulting dataset is connected to Power BI to provide an interactive view of the PC component market.

The dashboard currently includes analysis such as:

- Historical product price trends
- Current prices and price changes
- Largest recent price drops
- Product/category filtering
- Retailer and product comparisons (retailer comparison will be added in the future)
- Interactive date and category analysis

### Dashboard Preview

<img src="docs/images/Dashboard.png" alt="Dashboard" width="900">

<img src="docs/images/Dashboard2.png" alt="Dashboard2" width="900">

The dashboard provides a user-facing analytics layer on top of the same BigQuery data warehouse used by the pipeline.

## Development

Requires Python 3.10+ and access to a GCP project with BigQuery.

```bash
pip install -e ".[dev]"

pytest                          # unit tests; no GCP credentials needed
dagster dev                     # open the Dagster UI (loads pc_price_pipeline.definitions)
dagster job execute -m pc_price_pipeline.definitions -j daily_etl_job
```

Running the pipeline needs `GCP_PROJECT_ID` and Application Default Credentials
(or `GOOGLE_APPLICATION_CREDENTIALS`) for BigQuery.

## Project Goals

The project is designed to explore how a real-world data pipeline can turn frequently changing retail listings into a structured historical dataset suitable for analytics.

The current system focuses on:

- Reliable daily data ingestion
- Product normalization and entity matching
- Historical price tracking
- Cloud data warehousing
- SQL-based analytics
- Interactive business intelligence through Power BI

Future work may extend the platform with additional retailers, APIs, and AI-powered analysis over the historical product and pricing data.