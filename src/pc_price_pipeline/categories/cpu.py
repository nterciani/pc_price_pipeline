import pandas as pd
from pc_price_pipeline.categories.category import Category
from pc_price_pipeline.transform.transformer import Transformer
from pc_price_pipeline.transform.normalize import normalize_text

# ---- listings --------------------------------------------------------------

NEWEGG_CPUS = "https://www.newegg.ca/p/pl?N=100007670%204814%208000&ComboBundle=true"

# ---- patterns --------------------------------------------------------------

CPU_NAME_PATTERN = r"(?i)^(AMD Ryzen \d \w*|Intel Core Ultra \d+ \w*(?: Plus)?|Intel Core i\d+-\d+\w*|AMD Ryzen Threadripper ?(PRO)? \d*\w*|Intel Pentium \w*)"
CPU_BRAND_PATTERN = r"(?i)^(AMD|Intel)"
CPU_SOCKET_PATTERN = r"(?i)((?:AM\d)|(?:LGA \d+)|(?:sTR\w?\d)|(?:SP\w?\d)|(?:sWRX8))"
CPU_CORES_PATTERN = r"(?i)(\d+(?= ?-?(?:Cores|Core)))"
CPU_CLOCK_SPEED_PATTERN = r"(?i)(\d+\.?\d* ?(?:GHz|MHz))"
CPU_THREADS_PATTERN = r"(?i)(\d+(?= ?-?(?:Threads|Thread)))"
CPU_INTEGRATED_GRAPHICS_PATTERN = r"(?i)((?:Intel ?-?U?HD Graphics \d+|Iris|Radeon(?: HD \d+\w?| Vega \d+)?|Intel Xe))"
CPU_TDP_PATTERN = r"(?i)(\d+ ?W(?:att)?(?= ))"

# ---- schema ----------------------------------------------------------------

DIM_CPU_SPECS = [
    {"name": "product_key", "type": "STRING"},
    {"name": "socket", "type": "STRING"},
    {"name": "core_count", "type": "STRING"},
    {"name": "core_clock", "type": "STRING"},
    {"name": "thread_count", "type": "STRING"},
    {"name": "integrated_graphics", "type": "STRING"},
    {"name": "tdp", "type": "STRING"},
    {"name": "needs_review", "type": "BOOL"},
]

# ---- normalization ---------------------------------------------------------

def normalize_cpu_specs(df: pd.DataFrame) -> pd.DataFrame:
    df["product_brand"] = df["product_brand"].apply(normalize_text)
    df["socket"] = df["socket"].apply(normalize_text)

    return df

# ---- transformer -----------------------------------------------------------

class CpuTransformer(Transformer):
    brand_pattern = CPU_BRAND_PATTERN
    specs_schema = DIM_CPU_SPECS

    def get_name(self, df: pd.DataFrame) -> pd.DataFrame:
        """Extracts the product name from the raw name series."""
        df["product_name"] = df["raw_name"].str.extract(CPU_NAME_PATTERN).iloc[:, 0].str.upper()
        return df

    def get_specs(self, df: pd.DataFrame) -> pd.DataFrame:
        """Extracts the product's specs from the current dataframe and adds them as new columns."""

        df["socket"] = df["raw_name"].str.extract(CPU_SOCKET_PATTERN)
        df["core_count"] = df["raw_name"].str.extract(CPU_CORES_PATTERN)
        df["core_clock"] = df["raw_name"].str.extract(CPU_CLOCK_SPEED_PATTERN)
        df["thread_count"] = df["raw_name"].str.extract(CPU_THREADS_PATTERN)
        df["integrated_graphics"] = df["raw_name"].str.extract(CPU_INTEGRATED_GRAPHICS_PATTERN).iloc[:, 0]
        df["tdp"] = df["raw_name"].str.extract(CPU_TDP_PATTERN)

        df = normalize_cpu_specs(df)
        df["needs_review"] = df[["socket", "core_count", "core_clock", "thread_count", "integrated_graphics", "tdp"]].isnull().any(axis=1)

        return df

    def get_product_key_columns(self, df: pd.DataFrame) -> list[str]:
        return ["product_name", *super().get_product_key_columns(df)]

# ---- category --------------------------------------------------------------

CPU = Category(
    name="cpu",
    plural="cpus",
    listings={"newegg": [NEWEGG_CPUS]},
    transformer=CpuTransformer(),
)
