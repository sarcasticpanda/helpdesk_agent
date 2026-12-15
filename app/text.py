import unicodedata


def clean_text(value, *, multiline: bool = False) -> str:
    """Return trimmed text without control characters such as NUL.

    Multiline text keeps newlines and tabs. Single-line text collapses all
    whitespace to single spaces. Non-string values (for example an uploaded
    file sent where text was expected) become an empty string.
    """
    if not isinstance(value, str):
        return ""
    kept = "\n\t" if multiline else ""
    text = "".join(ch for ch in value if ch in kept or unicodedata.category(ch) != "Cc")
    return text.strip() if multiline else " ".join(text.split())
