"""Text helpers used by several layers."""

import re
import unicodedata

_PUNCTUATION = str.maketrans({"‘": "'", "’": "'", "“": '"',
                              "”": '"', "–": "-", "—": "-"})


def normalize(text):
    """Level out spacing and typography so only real wording differences count."""
    return " ".join(unicodedata.normalize("NFKC", text).translate(_PUNCTUATION).split())


def same_title(a, b):
    return normalize(a).casefold() == normalize(b).casefold()


def stems(text):
    """Word beginnings, enough to see whether two texts share any subject matter."""
    return {w[:5] for w in re.findall(r"[^\W\d_]{4,}", normalize(text).casefold())}


def years_in(text):
    return {int(y) for y in re.findall(r"(?<!\d)(?:19|20|21)\d\d(?!\d)", text)}
