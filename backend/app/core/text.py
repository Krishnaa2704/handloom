import re
import secrets
import unicodedata


def slugify(value: str, max_length: int = 200) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"[^a-zA-Z0-9]+", "-", value).strip("-").lower()
    return value[:max_length].strip("-") or "item"


def random_suffix(n: int = 4) -> str:
    return secrets.token_hex(n // 2 + 1)[:n]
