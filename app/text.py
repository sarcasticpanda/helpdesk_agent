import unicodedata


# Invisible characters that can hide text or reverse how it reads: zero-width space,
# direction marks, bidi embeddings, overrides and isolates, word joiner, and BOM.
# The zero-width non-joiner and joiner (U+200C, U+200D) stay, because Hindi and
# Bangla spelling needs them.
INVISIBLE = frozenset("​‎‏‪‫‬‭‮⁠⁦⁧⁨⁩﻿")


def clean_text(value, *, multiline: bool = False) -> str:
    """Return trimmed text without control characters such as NUL, invisible bidi characters, or lone surrogates.

    Multiline text keeps newlines and tabs. Single-line text collapses all
    whitespace to single spaces. Non-string values (for example an uploaded
    file sent where text was expected) become an empty string.
    """
    if not isinstance(value, str):
        return ""
    kept = "\n\t" if multiline else ""
    text = "".join(ch for ch in value if ch in kept or (ch not in INVISIBLE and unicodedata.category(ch) not in ("Cc", "Cs")))
    return text.strip() if multiline else " ".join(text.split())


def word_tokens(text: str) -> list[str]:
    """Split text into words, keeping Hindi and Bangla vowel signs with their letters.

    Python's ``\\w`` does not match combining marks, so ``re.findall(r"\\w+")`` breaks
    "धन्यवाद" into "धन", "यव", "द". Letters and digits start or continue a word;
    marks only continue one.
    """
    tokens: list[str] = []
    token: list[str] = []
    for character in text:
        kind = unicodedata.category(character)[0]
        if kind in ("L", "N") or (kind == "M" and token):
            token.append(character)
        elif token:
            tokens.append("".join(token))
            token.clear()
    if token:
        tokens.append("".join(token))
    return tokens
