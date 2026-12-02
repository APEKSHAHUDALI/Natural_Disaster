"""Intent classification.

Default backend: TF-IDF (word 1-2 grams + char 3-5 grams) nearest-template
cosine similarity — no model download, no PyTorch, ~1 ms per query. The
legacy engine required ``sentence-transformers`` (+ ~2 GB of PyTorch) and
silently downloaded a model at first query. Embeddings remain available as an
opt-in (``DI_USE_EMBEDDINGS=1``) when the package is installed.
"""
from __future__ import annotations

import logging
import re

import numpy as np

from .vocab import INTENT_TEMPLATES

log = logging.getLogger(__name__)

_FLAT: list[tuple[str, str]] = [(intent, t) for intent, ts in INTENT_TEMPLATES.items() for t in ts]


def _normalise(text: str) -> str:
    t = text.lower()
    t = re.sub(r"\b(19|20)\d{2}\b", " year ", t)
    t = re.sub(r"\d+(\.\d+)?", " n ", t)
    return re.sub(r"\s+", " ", t).strip()


class IntentClassifier:
    THRESHOLD = 0.22

    def __init__(self, use_embeddings: bool = False) -> None:
        self.backend = "tfidf"
        self._model = None
        if use_embeddings:
            try:
                from sentence_transformers import SentenceTransformer  # type: ignore

                self._model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
                self._emb = self._model.encode([t for _, t in _FLAT], normalize_embeddings=True)
                self.backend = "minilm"
                self.THRESHOLD = 0.38
            except Exception as exc:  # pragma: no cover - optional dependency
                log.warning("Embeddings unavailable (%s); falling back to TF-IDF", exc)
        if self._model is None:
            from scipy.sparse import hstack
            from sklearn.feature_extraction.text import TfidfVectorizer

            self._word = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
            self._char = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
            corpus = [_normalise(t) for _, t in _FLAT]
            self._hstack = hstack
            self._matrix = self._l2(hstack([self._word.fit_transform(corpus), self._char.fit_transform(corpus)]).tocsr())

    @staticmethod
    def _l2(m):
        from sklearn.preprocessing import normalize

        return normalize(m)

    def _similarities(self, texts: list[str]) -> np.ndarray:
        if self._model is not None:
            q = self._model.encode(texts, normalize_embeddings=True)
            return (q @ self._emb.T).max(axis=0)
        norm = [_normalise(t) for t in texts]
        q = self._l2(self._hstack([self._word.transform(norm), self._char.transform(norm)]).tocsr())
        return np.asarray((q @ self._matrix.T).max(axis=0).todense()).ravel()

    def classify(self, question: str, neutral: str | None = None) -> tuple[str, float, list[tuple[str, float]]]:
        texts = [question] + ([neutral] if neutral and neutral != question else [])
        sims = self._similarities(texts)
        scores: dict[str, list[float]] = {}
        for idx, (intent, _) in enumerate(_FLAT):
            scores.setdefault(intent, []).append(float(sims[idx]))
        ranked = []
        for intent, vals in scores.items():
            top = sorted(vals, reverse=True)
            ranked.append((intent, 0.7 * top[0] + 0.3 * (sum(top[:3]) / min(3, len(top)))))
        ranked.sort(key=lambda kv: -kv[1])
        best, score = ranked[0]
        if score < self.THRESHOLD:
            return "UNCLEAR", score, ranked[:3]
        return best, score, ranked[:3]
