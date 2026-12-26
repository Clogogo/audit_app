"""Canonical school-name handling shared by all creation paths."""
import unicodedata


def clean_school_name(value: str) -> str:
    """Normalize Unicode and collapse whitespace while preserving display case."""
    return " ".join(unicodedata.normalize("NFKC", value).split())


def normalize_school_name(value: str) -> str:
    """Return the unique lookup key for a school name."""
    return clean_school_name(value).casefold()
