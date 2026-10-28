import pandas as pd
from pc_price_pipeline.categories.category import Category
from pc_price_pipeline.transform.transformer import Transformer
from pc_price_pipeline.transform.normalize import normalize_text

# ---- listings --------------------------------------------------------------

NEWEGG_MEMORY = "https://www.newegg.ca/p/pl?N=100007610%204814%208000"

# ---- patterns --------------------------------------------------------------

MEMORY_BRAND_PATTERN = r"(?i)^(?:Refurbished\s+|Open Box\s+|Memory module\s+)?((?:G.SKILL)|\w+)"
MEMORY_MODEL_LINE_PATTERN = r"(?i)^(?:Refurbished\s+|Open Box\s+|Memory module\s+)?(?:\w+|G\.SKILL)(?<=)\s+(.*?)\s+(?=\b(?:\d{1,3}\w*?)\b)"
MEMORY_TYPE_PATTERN = r"(?i)(DDR\dX?)"
MEMORY_SPEED_PATTERN = r"(?i)(\b(?!DDR\d ?-?)(?:\d{4})\b|(?:\d{4}(?=MT/s))|(?:\d{4}(?=MHz)))"
MEMORY_CAPACITY_PATTERN = r"(?i)(?i)(\d+ ?GB)"
MEMORY_MODULES_PATTERN = r"(?i)(\d x \d+GB)"
MEMORY_CAS_LATENCY_PATTERN = r"(?i)(CL\d{2})"
MEMORY_COLOR_PATTERN = r"(?i)(?:\b(Black|White|Red|Blue|Green|Yellow|Silver|Gray|Grey|Orange|Purple)\b)"

# ---- schema ----------------------------------------------------------------

DIM_MEMORY_SPECS = [
    {"name": "product_key", "type": "STRING"},
    {"name": "model_line", "type": "STRING"},
    {"name": "memory_type", "type": "STRING"},
    {"name": "capacity", "type": "STRING"},
    {"name": "speed", "type": "STRING"},
    {"name": "modules", "type": "STRING"},
    {"name": "cas_latency", "type": "STRING"},
    {"name": "color", "type": "STRING"},
    {"name": "needs_review", "type": "BOOL"},
]

# ---- normalization ---------------------------------------------------------

INVALID_BRAND_OR_MODEL = r"(?i)(?:\d{2,4}(?:GB|MHZ))"
MEMORY_MODEL_LINE_GENERIC = r"(?i)\b(?:RAM MODULE|MEMORY|DDR\dX?L?|SDRAM|DRAM|RAM|MODULE|\d+GB|GROUP)\b"


def normalize_memory_specs(df: pd.DataFrame) -> pd.DataFrame:
    df["product_brand"] = df["product_brand"].apply(normalize_text)
    df.loc[df["product_brand"].str.contains("TEAM", na=False), "product_brand"] = "TEAM GROUP"

    df["memory_type"] = df["memory_type"].apply(normalize_text)
    df["capacity"] = df["capacity"].apply(normalize_text).str.replace(' ', '')
    df["modules"] = df["modules"].apply(normalize_text)
    df["speed"] = df["speed"].apply(normalize_text)
    df["model_line"] = df["model_line"].apply(normalize_text)
    df["color"] = df["color"].apply(normalize_text)

    # Backfill CAS latency from the URL when extraction produced a blank value.
    blank_cas_latency = df["cas_latency"].isna() | df["cas_latency"].eq("")
    df.loc[blank_cas_latency, "cas_latency"] = df.loc[
        blank_cas_latency, "source_url"
    ].str.extract(MEMORY_CAS_LATENCY_PATTERN).iloc[:, 0]
    df["cas_latency"] = df["cas_latency"].apply(normalize_text)

    # Get rid of unrealistic brand or model-line values.
    mask_invalid_brand = df["product_brand"].str.contains(INVALID_BRAND_OR_MODEL, na=False, regex=True)

    df.loc[mask_invalid_brand, "product_brand"] = df.loc[
        mask_invalid_brand, "raw_name"].str.replace(INVALID_BRAND_OR_MODEL, "", regex=True).str.strip().str.extract(MEMORY_BRAND_PATTERN).iloc[:, 0]

    df["model_line"] = df["model_line"].str.replace(MEMORY_MODEL_LINE_GENERIC, "", regex=True)
    df["model_line"] = df["model_line"].str.split(r"(?i)\s*\(FOR ", n=1, regex=True).str[0]
    df["model_line"] = df["model_line"].str.split(r"(?i)\s+FOR\s+", n=1, regex=True).str[0]
    df["model_line"] = df["model_line"].str.split(r"(?i)\s*SERIES", n=1, regex=True).str[0]
    df["model_line"] = df["model_line"].str.replace(r"\s+", " ", regex=True).str.strip()

    mask_invalid_model_line = df["model_line"].str.contains(INVALID_BRAND_OR_MODEL, na=False, regex=True)
    model_line_equals_brand = df["model_line"].eq(df["product_brand"])

    df.loc[mask_invalid_model_line | model_line_equals_brand, "model_line"] = None

    return df

# ---- transformer -----------------------------------------------------------

class MemoryTransformer(Transformer):
    brand_pattern = MEMORY_BRAND_PATTERN
    specs_schema = DIM_MEMORY_SPECS

    def get_name(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Extracts the product name from the raw name series.
        Prerequisite: Requires get_specs to be called first to extract the chipset and memory fields.
        """

        df["product_name"] = (
            df["product_brand"].fillna("") + " " +
            df["model_line"].fillna("") + " " +
            df["memory_type"].fillna("") + " " +
            df["capacity"].fillna("") + " " +
            df["speed"].fillna("") + " " +
            df["modules"].fillna("") + " " +
            df["cas_latency"].fillna("") + " " +
            df["color"].fillna("")
        ).str.replace(r"\s+", " ", regex=True).str.strip()

        return df

    def get_specs(self, df: pd.DataFrame) -> pd.DataFrame:
        """Extracts the product's specs from the current dataframe and adds them as new columns."""

        df["model_line"] = df["raw_name"].str.extract(MEMORY_MODEL_LINE_PATTERN).iloc[:, 0]
        df["memory_type"] = df["raw_name"].str.extract(MEMORY_TYPE_PATTERN)
        df["capacity"] = df["raw_name"].str.extract(MEMORY_CAPACITY_PATTERN)
        df["speed"] = df["raw_name"].str.extract(MEMORY_SPEED_PATTERN)
        df["modules"] = df["raw_name"].str.extract(MEMORY_MODULES_PATTERN)
        df["cas_latency"] = df["raw_name"].str.extract(MEMORY_CAS_LATENCY_PATTERN)
        df["color"] = df["source_url"].str.extract(MEMORY_COLOR_PATTERN).iloc[:, 0]

        df = normalize_memory_specs(df)
        df["needs_review"] = df[["model_line", "memory_type", "capacity", "speed", "modules", "cas_latency"]].isnull().any(axis=1)

        return df

# ---- category --------------------------------------------------------------

MEMORY = Category(
    name="memory",
    plural="memory",
    listings={"newegg": [NEWEGG_MEMORY]},
    transformer=MemoryTransformer(),
)
