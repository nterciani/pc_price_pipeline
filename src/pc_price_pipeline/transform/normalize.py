def normalize_text(s: str | None) -> str | None:
    if not isinstance(s, str):
        return None

    normalized = " ".join(s.split())

    return (
        normalized.upper()
         .replace("-", " ")
         .replace("_", " ")
         .replace("/", " ")
         .replace(",", " ")
         .strip()
    )