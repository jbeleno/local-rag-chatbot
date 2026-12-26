"""The two neural models of the search: one embeds, the other compares.

They are fixed on purpose: the weights and thresholds of ``retriever.py`` were measured
with this pair. To try others, change them here and run ``python -m evals``.
"""

from typing import Protocol

import numpy as np

from app.retrieval.onnx_model import ModelFiles, OnnxModel

_BATCH = 16

E5_SMALL = ModelFiles(
    repo="intfloat/multilingual-e5-small",
    weights="onnx/model.onnx",
    arm="onnx/model_qint8_avx512_vnni.onnx",
    revision="614241f622f53c4eeff9890bdc4f31cfecc418b3",
)
MMARCO_MINILM = ModelFiles(
    repo="cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
    weights="onnx/model_quint8_avx2.onnx",
    arm="onnx/model_qint8_arm64.onnx",
    revision="1427fd652930e4ba29e8149678df786c240d8825",
)


class Embedder(Protocol):
    signature: str

    def embed_passages(self, texts: list[str]) -> np.ndarray: ...
    def embed_query(self, text: str) -> np.ndarray: ...


class Reranker(Protocol):
    def score(self, query: str, passages: list[str]) -> list[float]: ...


class OnnxEmbedder:
    """Mean-pooled, unit-length sentence vectors."""

    signature = E5_SMALL.repo

    def __init__(self) -> None:
        self.model = OnnxModel(E5_SMALL)

    # E5 is trained with these two prefixes and loses accuracy without them
    def embed_passages(self, texts: list[str]) -> np.ndarray:
        return self._embed([f"passage: {text}" for text in texts])

    def embed_query(self, text: str) -> np.ndarray:
        vector: np.ndarray = self._embed([f"query: {text}"])[0]
        return vector

    def _embed(self, texts: list[str]) -> np.ndarray:
        # Texts of similar length share a batch, which keeps the padding small
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        vectors: list[np.ndarray] = [np.empty(0)] * len(texts)
        for start in range(0, len(order), _BATCH):
            batch = order[start : start + _BATCH]
            hidden, mask = self.model.run([texts[i] for i in batch])
            weights = mask[..., None]
            pooled = (hidden * weights).sum(axis=1) / weights.sum(axis=1)
            pooled /= np.linalg.norm(pooled, axis=1, keepdims=True)
            for i, vector in zip(batch, pooled, strict=True):
                vectors[i] = vector
        return np.array(vectors, dtype=np.float32)


class OnnxReranker:
    """Cross-encoder: reads the question and the passage together."""

    def __init__(self) -> None:
        self.model = OnnxModel(MMARCO_MINILM)

    def score(self, query: str, passages: list[str]) -> list[float]:
        order = sorted(range(len(passages)), key=lambda i: len(passages[i]))
        scores = [0.0] * len(passages)
        for start in range(0, len(order), _BATCH):
            batch = order[start : start + _BATCH]
            logits, _ = self.model.run([(query, passages[i]) for i in batch])
            for i, logit in zip(batch, logits.reshape(-1), strict=True):
                scores[i] = float(logit)
        return scores
