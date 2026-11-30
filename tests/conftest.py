import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from slated.knowledge import database, embeddings  # noqa: E402


@pytest.fixture
def conn():
    connection = database.open_db(":memory:")
    yield connection
    connection.close()


class WordEmbedder:
    """Deterministic stand-in: texts sharing words are close. No download needed."""

    def encode(self, texts):
        vectors = np.zeros((len(texts), 512), dtype=np.float32)
        for i, text in enumerate(texts):
            for word in text.lower().split():
                vectors[i, sum(ord(c) * 31 ** k for k, c in enumerate(word)) % 512] += 1
        return embeddings.unit(vectors)


@pytest.fixture
def embedder():
    return WordEmbedder()


@pytest.fixture
def make():
    def build(**changes):
        event = {"known_id": None, "event": "High-risk rules apply", "year": 2027, "month": 12,
                 "day": 2, "date_text": "02 Dec 2027", "date_start": "2027-12-02",
                 "date_end": "2027-12-02", "commitment": "committed", "commitment_phrase": "apply",
                 "quote": "02 Dec 2027 Rules for high-risk systems apply"}
        return {**event, **changes}
    return build
