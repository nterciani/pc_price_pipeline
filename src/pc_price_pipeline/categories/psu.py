import pandas as pd
from pc_price_pipeline.categories.category import Category
from pc_price_pipeline.transform.transformer import Transformer
from pc_price_pipeline.transform.normalize import normalize_text

# ---- listings --------------------------------------------------------------

NEWEGG_PSUS = "https://www.newegg.ca/p/pl?N=100007656%204814%208000"

# ---- patterns --------------------------------------------------------------

PSU_BRAND_PATTERN = r"(?i)(?:Refurbished\s+|Open Box\s+|Memory module\s+)?(Lian Li|Cooler Master|Super Flower|be quiet!?|Fractal Design|Dark Power|In ?-?win|\w+)"
PSU_MODEL_LINE_PATTERN = r"(?i)(?:Refurbished\s+|Open Box\s+|Memory module\s+)?(?:\w+(?: Flower| technology| Li| quiet!?| Master| Design| Power | ?-?win)?)(?<=)\s+(.*?)\s+(?=\b(?:ATX|SFX(?:-L)?|TFX|\d+ ?W(?:att)?|Cybenetics|80 ?Plus|80\+ |Fully|Platinum|PCIE ?\d|Series)\b)"
PSU_TYPE_PATTERN = r"(?i)(ATX|SFX(?:-L)?|TFX)"
PSU_EFFICIENCY_PATTERN = r"(?i)(80\s?(?:PLUS®?|\+)\s\w+|Cybenetics\s\w+|BRONZE|SILVER|GOLD|PLATINUM|TITANIUM)"
PSU_WATTAGE_PATTERN = r"(?i)(\d{3,}\s?W(?:att)?|RM\d+|CX\d+|SL-\d+G|SF\d+|HX\d+|C\d+)"
PSU_MODULAR_PATTERN = r"(?i)(?<!Non-)Modular"
PSU_COLOR_PATTERN = r"(?i)(?:\b(Black|White|Red|Blue|Green|Yellow|Gray|Grey|Orange|Purple)\b)"

# ---- schema ----------------------------------------------------------------

DIM_PSU_SPECS = [
    {"name": "product_key", "type": "STRING"},
    {"name": "model_line", "type": "STRING"},
    {"name": "psu_type", "type": "STRING"},
    {"name": "wattage", "type": "STRING"},
    {"name": "modular", "type": "BOOL"},
    {"name": "efficiency_rating", "type": "STRING"},
    {"name": "color", "type": "STRING"},
    {"name": "needs_review", "type": "BOOL"},
]

# ---- normalization ---------------------------------------------------------

WATTAGE_MAP = {
    r"(?:[A-Z\-\s]+)?(\d+)(?:[A-Z\s]+)?": r"\1W"
}

EFFICIENCY_MAP = {
    r"CYBENETICS ?(BRONZE|SILVER|GOLD|PLATINUM|TITANIUM)": r"CYBENETICS \1",
    r"(?i)^(?!CYBENETICS)(?:80)? ?(?:PLUS®?|\+)? ?(BRONZE|SILVER|GOLD|PLATINUM|TITANIUM)": r"80+ \1",
    r"80 PLUS": r"80+",
}

PSU_MODEL_LINE_SUFFIX = r"(?i)\s+\b(?:ATX(?:\s*3(?:\.\s*1)?)?|SFX(?:-?L)?|TFX|\d{3,4}\s*W(?:ATT)?|80\s*(?:PLUS|\+)\s+(?:BRONZE|SILVER|GOLD|PLATINUM|TITANIUM)|CYBENETICS\s+\w+|FULLY\s+MODULAR|MODULAR|FRENCH\s+VERSION)\b.*$"
PSU_REVISION_SUFFIX = r"\s*\(\d{4}\)\s*$"
PSU_GENERIC_MODEL_LINE = r"(?i)\b(?:IS\s+A\s+POWER\s+SUPPLY|POWER\s+SUPPLY\s+WITH)\b"


def normalize_psu_specs(df: pd.DataFrame) -> pd.DataFrame:
    df["product_brand"] = df["product_brand"].apply(normalize_text)

    # backfall null psu types onto link
    df["psu_type"] = df["psu_type"].fillna(df["source_url"].str.extract(PSU_TYPE_PATTERN).iloc[:, 0])

    df["psu_type"] = df["psu_type"].apply(normalize_text).str.replace("SFX L", "SFX-L")

    df["model_line"] = df["model_line"].apply(normalize_text)
    df["model_line"] = df["model_line"].str.replace(PSU_GENERIC_MODEL_LINE, "", regex=True)
    df["model_line"] = df["model_line"].str.replace(r"(?i)\bPOWER\s+SUPPLY\b", "", regex=True)
    df["model_line"] = df["model_line"].str.replace(PSU_REVISION_SUFFIX, "", regex=True)
    df["model_line"] = df["model_line"].str.replace(PSU_MODEL_LINE_SUFFIX, "", regex=True)
    df["model_line"] = df["model_line"].str.replace(r"\s+", " ", regex=True).str.strip()

    df["efficiency_rating"] = df["efficiency_rating"].apply(normalize_text)
    df["efficiency_rating"] = df["efficiency_rating"].astype(str).replace(EFFICIENCY_MAP, regex=True).str.replace(" CERTIFIED", "")

    df["wattage"] = df["wattage"].apply(normalize_text).str.replace(" ", "")
    df["wattage"] = df["wattage"].replace(WATTAGE_MAP, regex=True)

    return df

# ---- transformer -----------------------------------------------------------

class PsuTransformer(Transformer):
    brand_pattern = PSU_BRAND_PATTERN
    specs_schema = DIM_PSU_SPECS

    def get_name(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Extracts the product name from the raw name series.
        Prerequisite: Requires get_specs to be called first to extract the chipset and memory fields.
        """

        df["product_name"] = (
            df["product_brand"].fillna("") + " " +
            df["model_line"].fillna("") + " " +
            df["wattage"].fillna("") + " " +
            df["efficiency_rating"].fillna("") + " " +
            df["psu_type"].fillna("") + " " +
            df["color"].fillna("")
        ).str.replace(r"\s+", " ", regex=True).str.strip()

        return df

    def get_specs(self, df: pd.DataFrame) -> pd.DataFrame:
        """Extracts the product's specs from the current dataframe and adds them as new columns."""

        df["model_line"] = df["raw_name"].str.extract(PSU_MODEL_LINE_PATTERN).iloc[:, 0]
        df["psu_type"] = df["raw_name"].str.extract(PSU_TYPE_PATTERN).iloc[:, 0]
        df["efficiency_rating"] = df["raw_name"].str.extract(PSU_EFFICIENCY_PATTERN)
        df["wattage"] = df["raw_name"].str.extract(PSU_WATTAGE_PATTERN)
        df["modular"] = df["raw_name"].str.contains(PSU_MODULAR_PATTERN, regex=True)
        df["color"] = df["source_url"].str.extract(PSU_COLOR_PATTERN).iloc[:, 0]

        df = normalize_psu_specs(df)
        df["needs_review"] = df[["model_line", "psu_type", "efficiency_rating", "wattage", "modular", "color"]].isnull().any(axis=1)

        return df

# ---- category --------------------------------------------------------------

PSU = Category(
    name="psu",
    plural="psus",
    listings={"newegg": [NEWEGG_PSUS]},
    transformer=PsuTransformer(),
)
