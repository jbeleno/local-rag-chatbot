"""Run a Hugging Face text model exported to ONNX, without PyTorch."""

import logging
import platform
import threading
from dataclasses import dataclass

import numpy as np
import onnxruntime as ort
from huggingface_hub import hf_hub_download
from tokenizers import Encoding, Tokenizer

logger = logging.getLogger(__name__)

_MAX_TOKENS = 512

TextInput = str | tuple[str, str]


@dataclass(frozen=True, slots=True)
class ModelFiles:
    """Where the weights are. ``arm`` is an 8-bit file that loses accuracy on older x86 chips."""

    repo: str
    revision: str
    weights: str
    arm: str

    @property
    def weights_file(self) -> str:
        is_arm = platform.machine().lower() in ("arm64", "aarch64")
        return self.arm if is_arm else self.weights


class OnnxModel:
    """Loads on first use, so the app starts before the weights are downloaded."""

    def __init__(self, files: ModelFiles):
        self.files = files
        self._lock = threading.Lock()
        self._loaded: tuple[ort.InferenceSession, Tokenizer] | None = None

    def load(self) -> tuple[ort.InferenceSession, Tokenizer]:
        with self._lock:
            if self._loaded is None:
                logger.info("Loading %s (%s)", self.files.repo, self.files.weights_file)
                self._loaded = (self._open_session(), self._open_tokenizer())
        return self._loaded

    def run(self, batch: list[TextInput]) -> tuple[np.ndarray, np.ndarray]:
        """First output of the model and the attention mask."""
        session, tokenizer = self.load()
        encodings: list[Encoding] = tokenizer.encode_batch(batch)
        ids = np.array([e.ids for e in encodings], dtype=np.int64)
        mask = np.array([e.attention_mask for e in encodings], dtype=np.int64)
        feeds = {"input_ids": ids, "attention_mask": mask}
        if any(i.name == "token_type_ids" for i in session.get_inputs()):
            feeds["token_type_ids"] = np.array([e.type_ids for e in encodings], dtype=np.int64)
        return session.run(None, feeds)[0], mask

    def _open_session(self) -> ort.InferenceSession:
        options = ort.SessionOptions()
        options.log_severity_level = 3
        path = self._download(self.files.weights_file)
        return ort.InferenceSession(path, options, providers=["CPUExecutionProvider"])

    def _open_tokenizer(self) -> Tokenizer:
        tokenizer = Tokenizer.from_file(self._download("tokenizer.json"))
        padding = tokenizer.padding or {}
        tokenizer.enable_truncation(_MAX_TOKENS)
        tokenizer.enable_padding(
            pad_id=padding.get("pad_id", tokenizer.token_to_id("<pad>") or 0),
            pad_token=padding.get("pad_token", "<pad>"),
        )
        return tokenizer

    def _download(self, filename: str) -> str:
        return hf_hub_download(self.files.repo, filename, revision=self.files.revision)
