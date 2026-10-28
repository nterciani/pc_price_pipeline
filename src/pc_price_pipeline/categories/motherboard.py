import pandas as pd
from pc_price_pipeline.categories.category import Category
from pc_price_pipeline.transform.transformer import Transformer
from pc_price_pipeline.transform.normalize import normalize_text

# ---- listings --------------------------------------------------------------

NEWEGG_AMD_MOTHERBOARDS = "https://www.newegg.ca/p/pl?N=100007624%20601413462%20601413455%208000&ComboBundle=true"
NEWEGG_INTEL_MOTHERBOARDS = "https://www.newegg.ca/p/pl?N=100007626%208000%20601413471%20601458446&ComboBundle=true"

# ---- patterns --------------------------------------------------------------

MOTHERBOARD_BRAND_PATTERN = r"(?i)^(?:Refurbished\s+|Open Box\s+)?(\w+)"
MOTHERBOARD_SOCKET_PATTERN = r"(?i)((?:AM\d)|(?:LGA\s?\d+)|(?:sTR\w?\d)|(?:SP\w?\d)|(?:sWRX8))"
MOTHERBOARD_CHIPSET_PATTERN = r"(?i)([A-Z]\d{3}E?A?)"
MOTHERBOARD_MEMORY_TYPE_PATTERN = r"(?i)(DDR\dX?)"
MOTHERBOARD_MODEL_LINE_PATTERN = r"(?i)^(?:Refurbished\s+|Open Box\s+|Memory module\s+)?(?:\w+)(?<=)\s+(.*?)\s+(?=\b(?:AM4|AM5|AMD|LGA ?\d+|Intel|Micro\s?-?ATX|mATX|Mini-ITX|ITX|ATX)\b)"
MOTHERBOARD_FORM_FACTOR_PATTERN = r"(?i)(Micro\s?-?ATX|mATX|Mini-ITX|ITX|ATX)"

# ---- schema ----------------------------------------------------------------

DIM_MOTHERBOARD_SPECS = [
    {"name": "product_key", "type": "STRING"},
    {"name": "model_line", "type": "STRING"},
    {"name": "socket", "type": "STRING"},
    {"name": "form_factor", "type": "STRING"},
    {"name": "chipset", "type": "STRING"},
    {"name": "memory_type", "type": "STRING"},
    {"name": "wifi", "type": "BOOL"},
    {"name": "needs_review", "type": "BOOL"},
]

# ---- normalization ---------------------------------------------------------

FORM_FACTOR_MAP = {"MATX": "MICRO ATX", "ITX": "MINI ITX"}
MOTHERBOARD_MODEL_LINE_SUFFIX = r"(?i)\s+\bMOTHERBOARD\b.*$"
MOTHERBOARD_MEMORY_SUFFIX = r"(?i)\s+\bDDR\dX?\b.*$"
MOTHERBOARD_REVISION_SUFFIX = r"(?i)\s*\(REV\.?\s*[\d.]+\)\s*$"


def normalize_motherboard_specs(df: pd.DataFrame) -> pd.DataFrame:
    df["product_brand"] = df["product_brand"].apply(normalize_text)
    df["socket"] = df["socket"].apply(normalize_text)

    # backfall null form factors onto link
    df["form_factor"] = df["form_factor"].fillna(df["source_url"].str.extract(MOTHERBOARD_FORM_FACTOR_PATTERN).iloc[:, 0])

    df["form_factor"] = df["form_factor"].apply(normalize_text)
    df["form_factor"] = df["form_factor"].replace(FORM_FACTOR_MAP)

    df["chipset"] = df["chipset"].apply(normalize_text)
    df["memory_type"] = df["memory_type"].apply(normalize_text)

    df["model_line"] = df["model_line"].apply(normalize_text)
    df["model_line"] = df["model_line"].str.replace(MOTHERBOARD_REVISION_SUFFIX, "", regex=True)
    df["model_line"] = df["model_line"].str.replace(MOTHERBOARD_MODEL_LINE_SUFFIX, "", regex=True)
    df["model_line"] = df["model_line"].str.replace(MOTHERBOARD_MEMORY_SUFFIX, "", regex=True)
    df["model_line"] = df["model_line"].str.replace(r"\s*[,\-]+\s*$", "", regex=True)
    df["model_line"] = df["model_line"].str.replace(r"\s+", " ", regex=True).str.strip()

    return df

# ---- transformer -----------------------------------------------------------

class MotherboardTransformer(Transformer):
    brand_pattern = MOTHERBOARD_BRAND_PATTERN
    specs_schema = DIM_MOTHERBOARD_SPECS

    def get_name(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Extracts the product name from the raw name series.
        Prerequisite: Requires get_specs to be called first to extract the chipset and memory fields.
        """

        df["product_name"] = (
            df["product_brand"].fillna("") + " " +
            df["model_line"].fillna("") + " " +
            df["chipset"].fillna("") + " " +
            df["socket"].fillna("") + " " +
            df["form_factor"].fillna("")
        ).str.replace(r"\s+", " ", regex=True).str.strip()

        return df

    def get_specs(self, df: pd.DataFrame) -> pd.DataFrame:
        """Extracts the product's specs from the current dataframe and adds them as new columns."""

        df["model_line"] = df["raw_name"].str.extract(MOTHERBOARD_MODEL_LINE_PATTERN).iloc[:, 0]
        df["chipset"] = df["raw_name"].str.extract(MOTHERBOARD_CHIPSET_PATTERN)
        df["socket"] = df["raw_name"].str.extract(MOTHERBOARD_SOCKET_PATTERN)
        df["form_factor"] = df["raw_name"].str.extract(MOTHERBOARD_FORM_FACTOR_PATTERN)
        df["memory_type"] = df["raw_name"].str.extract(MOTHERBOARD_MEMORY_TYPE_PATTERN)
        df["wifi"] = df["raw_name"].str.contains("WiFi|Wi-Fi", case=False)

        df = normalize_motherboard_specs(df)
        df["needs_review"] = df[["model_line", "chipset", "socket", "form_factor", "memory_type", "wifi"]].isnull().any(axis=1)

        return df

# ---- category --------------------------------------------------------------

MOTHERBOARD = Category(
    name="motherboard",
    plural="motherboards",
    listings={"newegg": [NEWEGG_AMD_MOTHERBOARDS, NEWEGG_INTEL_MOTHERBOARDS]},
    transformer=MotherboardTransformer(),
)
