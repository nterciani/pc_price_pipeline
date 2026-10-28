import pandas as pd
from functools import lru_cache
from sentence_transformers import SentenceTransformer

EMBEDDING_MODEL_NAME = "jinaai/jina-embeddings-v3-hf"


@lru_cache(maxsize=1)
def get_embedding_model() -> SentenceTransformer:
    """ Returns a cached instance of the embedding model. """
    return SentenceTransformer(
        EMBEDDING_MODEL_NAME,
        trust_remote_code=True
    )


def generate_product_embeddings(df: pd.DataFrame) -> pd.DataFrame:
    """ Generates embeddings based on the dataframe's product_name and inserts
    them into a product_embedding column.
    """
    model = get_embedding_model()

    raw_names = df["product_name"].fillna("").tolist()

    embeddings_matrix = model.encode(
        raw_names,
        task="text-matching",
        prompt_name="text-matching",
        normalize_embeddings=True,
    )

    df["product_embedding"] = [vec.tolist() for vec in embeddings_matrix]

    return df