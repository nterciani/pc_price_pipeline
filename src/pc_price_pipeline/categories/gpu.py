import pandas as pd
from pc_price_pipeline.categories.category import Category
from pc_price_pipeline.transform.transformer import Transformer
from pc_price_pipeline.transform.normalize import normalize_text

# ---- listings --------------------------------------------------------------

NEWEGG_GPUS = "https://www.newegg.ca/p/pl?N=100007708%208000&ComboBundle=true"

# ---- patterns --------------------------------------------------------------

GPU_BRAND_PATTERN = r"(?i)^(?:Refurbished\s+|Open Box\s+)?(\w+)"
GPU_MODEL_LINE_PATTERN = r"(?i)^(?:Refurbished\s+|Open Box\s+)?(?:\w+)(?<=)\s+(.*?)\s+(?=\b(?:Radeon|Geforce|Arc|AMD|NVIDIA)\b)"
GPU_CHIPSET_PATTERN_NVIDIA = r"(?:(?:GeForce\s?)(?:RTX|GTX|GT)?\s?(?:\d{2,4})(?:[\s-]+(?:Ti SUPER|Ti|SUPER|FE))?|RTX A\d{2,4})"
GPU_CHIPSET_PATTERN_AMD = r"(?:(?:Radeon\s?|AMD\s?)(?:RX\s|HD\s|AI Pro R)?(?:\d{2,4})(?:[\s-]+(?:XT|XTX|GRE))?|RX \d{2,4} (?:XT|XTX|GRE)?)"
GPU_CHIPSET_PATTERN_INTEL = r"(?:(?:Arc\s+)?(?:A|B)(?:\d+))"
GPU_CHIPSET_PATTERN = r"(?i)" + GPU_CHIPSET_PATTERN_NVIDIA + "|" + GPU_CHIPSET_PATTERN_AMD + "|" + GPU_CHIPSET_PATTERN_INTEL
GPU_MEMORY_PATTERN = r"(?i)((?!0)\d+\s?(?:GB|MB)|(?!0)\d+G)"
GPU_MEMORY_TYPE_PATTERN = r"(?i)(G?DDR\dX?)"
GPU_OVERCLOCKED_PATTERN = r"(?i)(?<!Non-)(?:Overclocked| OC|OC Edition|OC Edition|OC Version|Overclocked Edition|Overclocked Version)"

# ---- schema ----------------------------------------------------------------

DIM_GPU_SPECS = [
    {"name": "product_key", "type": "STRING"},
    {"name": "model_line", "type": "STRING"},
    {"name": "chipset", "type": "STRING"},
    {"name": "memory", "type": "STRING"},
    {"name": "memory_type", "type": "STRING"},
    {"name": "overclocked", "type": "BOOL"},
    {"name": "needs_review", "type": "BOOL"},
]

# ---- normalization ---------------------------------------------------------

MEMORY_MAP = {
    r"(\d+)\s*G$": r"\1GB",
    r"(\d+) GB": r"\1GB",
}

CHIPSET_MAP = {
    r"(RTX|GTX|GT)(\d+)": r"\1 \2",
    r"AMD RX (\d+) (XT|XTX|GRE)?": r"RADEON RX \1 \2",
    r"^RX (\d+) (XT|XTX|GRE)?$": r"RADEON RX \1 \2",
}

GPU_MODEL_LINE_SUFFIX = r"(?i)\s+\b(?:NVIDIA|RADEON|GEFORCE|RTX|GTX|G[- ]?SYNC|SUPPORT)\b.*$"


def normalize_gpu_specs(df: pd.DataFrame) -> pd.DataFrame:
    df["product_brand"] = df["product_brand"].apply(normalize_text)

    df["chipset"] = df["chipset"].apply(normalize_text)
    df["chipset"] = df["chipset"].replace(CHIPSET_MAP, regex=True)

    df["memory"] = df["memory"].apply(normalize_text)
    df["memory"] = df["memory"].replace(MEMORY_MAP, regex=True)

    # get rid of unrealistic memory values
    df['mem_val'] = df['memory'].str.extract(r'(\d+)').astype(float)
    df = df[df['mem_val'] < 512]
    df = df.drop(columns=['mem_val'])

    df["model_line"] = df["model_line"].apply(normalize_text)
    mask_nvidia_founder = df["raw_name"].str.contains(r"(?i)Founders Edition", na=False)

    df["model_line"] = df["model_line"].str.replace(GPU_MODEL_LINE_SUFFIX, "", regex=True)
    df["model_line"] = df["model_line"].str.replace(
        r"(?i)\s+OC\s+(?:EDITION|VERSION)\b.*$", " OC", regex=True
    )
    df["model_line"] = df["model_line"].str.replace(r"\s+", " ", regex=True).str.strip()
    df["model_line"] = df["model_line"].replace(r"^$", None, regex=True)
    df.loc[df["model_line"].str.len().ge(30), "model_line"] = None
    df.loc[mask_nvidia_founder, "model_line"] = "FOUNDERS EDITION"

    df["memory_type"] = df["memory_type"].apply(normalize_text)

    return df

# ---- transformer -----------------------------------------------------------

class GpuTransformer(Transformer):
    brand_pattern = GPU_BRAND_PATTERN
    specs_schema = DIM_GPU_SPECS

    def get_name(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Extracts the product name from the raw name series.
        Prerequisite: Requires get_specs to be called first to extract the chipset and memory fields.
        """

        df["product_name"] = (
            df["product_brand"] + " " +
            df["model_line"].fillna("") + " " +
            df["chipset"].fillna("") + " " +
            df["memory"].fillna("")
        ).str.replace(r"\s+", " ", regex=True).str.strip()
        df["product_name"] += df["overclocked"].fillna(False).map({True: " OC", False: ""})

        return df

    def get_specs(self, df: pd.DataFrame) -> pd.DataFrame:
        """Extracts the product's specs from the current dataframe and adds them as new columns."""

        df["chipset"] = df["raw_name"].str.findall(GPU_CHIPSET_PATTERN).str[0]
        df["memory"] = df["raw_name"].str.extract(GPU_MEMORY_PATTERN)
        df["memory_type"] = df["raw_name"].str.extract(GPU_MEMORY_TYPE_PATTERN)
        df["model_line"] = df["raw_name"].str.extract(GPU_MODEL_LINE_PATTERN).iloc[:, 0]
        df["overclocked"] = df["raw_name"].str.contains(GPU_OVERCLOCKED_PATTERN, case=False, na=False)

        df = normalize_gpu_specs(df)
        df["needs_review"] = df[["chipset", "memory", "memory_type", "model_line"]].isnull().any(axis=1)

        return df

# ---- category --------------------------------------------------------------

GPU = Category(
    name="gpu",
    plural="gpus",
    listings={"newegg": [NEWEGG_GPUS]},
    transformer=GpuTransformer(),
)
