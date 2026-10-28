import pandas as pd
from pc_price_pipeline.categories.category import Category
from pc_price_pipeline.transform.normalize import normalize_text
from pc_price_pipeline.transform.transformer import Transformer

# ---- listings --------------------------------------------------------------

NEWEGG_STORAGE_INTERNAL_SSD = "https://www.newegg.ca/p/pl?N=100011700%204814%208000"
NEWEGG_STORAGE_INTERNAL_HDD = "https://www.newegg.ca/p/pl?N=100167537%204814%208000"

# ---- patterns --------------------------------------------------------------

STORAGE_BRAND_PATTERN = r"(?i)(?:Refurbished\s+|Open Box\s+)?(G.SKILL|Team Group|SK hynix|Western Digital|WD \w+(?: Plus| Pro)?|\w+)"
STORAGE_MODEL_LINE_PATTERN = r"(?i)^(?:Refurbished\s+|Open Box\s+|Memory module\s+)?(?:\w+(?: Group| Digital(?: \w+ WD)?| SSD| Power| hynix| electronics| memory| technology)?)(?<=)\s+(.*?)\s+(?=\b(?:\d+ ?(?:MB|GB|TB)|SSD|M\.2|NVMe|PCie|NAS|2\.5|SATA)\b)"
STORAGE_CAPACITY_PATTERN = r"(?i)(\d+ ?(?:GB|TB))"
STORAGE_FORM_FACTOR_PATTERN = r"(?i)(\d\.\d(?:\"|”)|\d\.\d ?-?(?:Inch|In)|M\.2(?:(?:-| )\d{2,4})?)"
STORAGE_INTERFACE_PATTERN = r"(?i)(PCI(?:e®?|-? ?Express(?: NVMe)?) (?:\d\.0|gen ?\d(?:\.0)?(?: NVMe)?)(?: ?X\d)?|m?SATA|SAS|Gen\d(?: NVMe| PCIe)|PCIe NVMe|SA510)"
STORAGE_TYPE_PATTERN = r"(?i)(SSD|HDD|Hard Disk Drive|Solid State Drive|Hard Drive)"

# ---- schema ----------------------------------------------------------------

DIM_STORAGE_SPECS = [
    {"name": "product_key", "type": "STRING"},
    {"name": "model_line", "type": "STRING"},
    {"name": "capacity", "type": "STRING"},
    {"name": "storage_type", "type": "STRING"},
    {"name": "form_factor", "type": "STRING"},
    {"name": "heatsink", "type": "BOOL"},
    {"name": "interface", "type": "STRING"},
    {"name": "needs_review", "type": "BOOL"},
]

# ---- normalization ---------------------------------------------------------

BRAND_MAP = {
    r"WD (?:BLUE|BLACK|RED|PURPLE|GOLD|GREEN) ?(?:PRO|PLUS)?": "WESTERN DIGITAL",
    r"WD WD\w+": "WESTERN DIGITAL",
}

INTERFACE_MAP = {
    r"PCI EXPRESS (?:NVME )?(\d\.0) (X\d)": r"PCIE \1 \2",
    r"PCI EXPRESS (?:NVME )?(\d\.0)": r"PCIE \1",
    r"PCIE GEN ?(\d)(?:\.0)? ?(X\d)": r"PCIE \1.0 \2",
    r"PCIE GEN ?(\d)(?:\.0)?(?: NVME)": r"PCIE \1.0",
    r"PCIE® (\d\.0) ?(X\d)": r"PCIE \1 \2",
    r"(?:PCIE )?GEN(\d)(?: NVME| PCIE)?": r"PCIE \1.0",
    r"PCIE (\d\.0) NVME": r"PCIE \1",
    r"PCIE NVME": r"PCIE",
    r"PCIE (\d\.0)(X\d)": r"PCIE \1 \2",
}

FORM_FACTOR_MAP = {
    r"(\d\.\d) ?\w+": r'\1"',
    r"(\d\.\d)”": r'\1"',
}

STORAGE_TYPE_MAP = {
    r"(?i)(?:SOLID STATE DRIVE|SSD)": "SSD",
    r"(?i)(?:HARD DISK DRIVE|HARD DRIVE|HDD)": "HDD",
}

MODEL_MAP = {
    r"W HEATSINK": "WITH HEATSINK",
    r"\S*-\S*": "",
    r"\d+G(?:B)?|\d+MB|\d+TB": "",
    r"®|™|©": "",
    r"SERIES": "",
    r"WD\w+": "",
    r"WD ": "",
    r"HD\w+": "",
    r"MG\w{4,}": "",
    r"ST\w+": "",
}

STORAGE_MODEL_LINE_SUFFIX = r"(?i)\s+\b(?:\d+(?:\.\d+)?\s*(?:MB|GB|TB)|SSD|HDD|SOLID\s+STATE\s+DRIVE|HARD\s+(?:DISK\s+)?DRIVE|M\.2(?:\s+\d{2,4})?|NVME|NMVE|GEN\s*\d+(?:\.\d+)?|SATA|PCI(?:E|-?\s*EXPRESS)|INTERNAL|WITH\s+HEATSINK|HEATSINK|SERIES|\d{4}\s+RPM(?:\s+SAS)?)\b.*$"


def normalize_storage_specs(df: pd.DataFrame) -> pd.DataFrame:
    df["product_brand"] = df["product_brand"].apply(normalize_text)
    df["product_brand"] = df["product_brand"].replace(BRAND_MAP, regex=True)

    products_to_drop = df["product_brand"].str.contains(r"\d+(?:MG|GB|TB)?", na=False)
    df = df[~products_to_drop].copy()

    df["capacity"] = df["capacity"].apply(normalize_text)

    df["model_line"] = df["model_line"].apply(normalize_text)
    df["model_line"] = df["model_line"].str.replace(STORAGE_MODEL_LINE_SUFFIX, "", regex=True)
    df["model_line"] = df["model_line"].replace(MODEL_MAP, regex=True).str.strip()
    df["model_line"] = df["model_line"].str.replace(r"\s+", " ", regex=True).str.strip()

    df["form_factor"] = df["form_factor"].apply(normalize_text)
    df["form_factor"] = df["form_factor"].astype(str).replace(FORM_FACTOR_MAP, regex=True)

    df["interface"] = df["interface"].apply(normalize_text)
    df["interface"] = df["interface"].replace(INTERFACE_MAP, regex=True)

    df["storage_type"] = df["storage_type"].apply(normalize_text)
    df["storage_type"] = df["storage_type"].replace(STORAGE_TYPE_MAP, regex=True)

    return df

# ---- transformer -----------------------------------------------------------

class StorageTransformer(Transformer):
    brand_pattern = STORAGE_BRAND_PATTERN
    specs_schema = DIM_STORAGE_SPECS

    def get_name(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Extracts the product name from the raw name series.
        Prerequisite: Requires get_specs to be called first to extract the chipset and memory fields.
        """

        df["product_name"] = (
            df["product_brand"] + " " +
            df["model_line"].fillna("") + " " +
            df["capacity"].fillna("") + " " +
            df["form_factor"].fillna("") + " " +
            df["interface"].fillna("") + " " +
            df["storage_type"].fillna("")
        ).str.replace(r"\s+", " ", regex=True).str.strip()

        return df

    def get_specs(self, df: pd.DataFrame) -> pd.DataFrame:
        """Extracts the product's specs from the current dataframe and adds them as new columns."""

        df["model_line"] = df["raw_name"].str.replace(r"(?i)SSD", " ", regex=True).str.extract(STORAGE_MODEL_LINE_PATTERN).iloc[:, 0]
        df["capacity"] = df["raw_name"].str.extract(STORAGE_CAPACITY_PATTERN)
        df["form_factor"] = df["raw_name"].str.extract(STORAGE_FORM_FACTOR_PATTERN)

        interfaces = df["raw_name"].str.findall(STORAGE_INTERFACE_PATTERN)
        df["interface"] = interfaces.map(lambda x: max(x, key=len) if x else None) # keep longest interface name

        df["storage_type"] = df["raw_name"].str.extract(STORAGE_TYPE_PATTERN)
        df["heatsink"] = df["raw_name"].str.contains("HEATSINK|HEAT SINK", case=False)

        df = normalize_storage_specs(df)
        df["needs_review"] = df[["model_line", "capacity", "form_factor", "interface", "storage_type", "heatsink"]].isnull().any(axis=1)

        return df

# ---- category --------------------------------------------------------------

STORAGE = Category(
    name="storage",
    plural="storage",
    listings={"newegg": [NEWEGG_STORAGE_INTERNAL_SSD, NEWEGG_STORAGE_INTERNAL_HDD]},
    transformer=StorageTransformer(),
)
