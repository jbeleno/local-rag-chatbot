"""The two neural models of the search: one embeds, the other compares.

They are fixed on purpose: the weights and thresholds of ``retriever.py`` were measured
with this pair. To try others, change them here and run ``python -m evals``.
"""

from typing import Protocol

import numpy as np

from app.retrieval.onnx_model import ModelFiles, OnnxModel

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
    tokenizer=(E5_SMALL.repo, E5_SMALL.revision),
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
        return np.array([self._embed(f"passage: {text}") for text in texts])

    def embed_query(self, text: str) -> np.ndarray:
        return self._embed(f"query: {text}")

    def _embed(self, text: str) -> np.ndarray:
        pooled: np.ndarray = self.model.run(text).mean(axis=0)
        pooled /= np.linalg.norm(pooled)
        return pooled


class OnnxReranker:
    """Cross-encoder: reads the question and the passage together."""

    def __init__(self) -> None:
        self.model = OnnxModel(MMARCO_MINILM)

    def score(self, query: str, passages: list[str]) -> list[float]:
        return [self.model.run((query, passage)).item() for passage in passages]
