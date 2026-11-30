"""Embeddings: a small learned model that runs locally, with no API key."""

import numpy as np

from .. import config
from ..errors import LLMError


class Embedder:
    _model = None

    def encode(self, texts):
        if Embedder._model is None:
            from model2vec import StaticModel

            try:
                Embedder._model = StaticModel.from_pretrained(config.EMBEDDING_MODEL)
            except Exception as error:  # the download can fail in many ways
                raise LLMError(f"embeddings: model not available ({error})") from error
        return unit(np.asarray(Embedder._model.encode(list(texts)), dtype=np.float32))


def unit(vectors):
    lengths = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / np.where(lengths == 0, 1, lengths)


def nearest(embedder, text, rows, limit=3, minimum=config.SIMILAR):
    """The rows whose event text is closest to text, best first."""
    if not rows:
        return []
    vectors = embedder.encode([text] + [r["event"] for r in rows])
    scores = vectors[1:] @ vectors[0]
    order = np.argsort(-scores)[:limit]
    return [rows[i] for i in order if scores[i] >= minimum]
