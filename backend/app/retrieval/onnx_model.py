"""Run a Hugging Face text model exported to ONNX, without PyTorch.

One text at a time: on a CPU it is faster than a padded batch, and a text always gets the
same result, whatever comes with it.
"""

import logging
import os
import platform
import threading
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import onnxruntime as ort
from huggingface_hub import hf_hub_download
from tokenizers import Tokenizer

logger = logging.getLogger(__name__)

_MAX_TOKENS = 512
# More threads only add the slow cores and leave less room for Ollama
_THREADS = min(4, os.cpu_count() or 1)

TextInput = str | tuple[str, str]


@dataclass(frozen=True, slots=True)
class ModelFiles:
    """Where the weights are. ``arm`` is an 8-bit file that loses accuracy on older x86 chips."""

    repo: str
    revision: str
    weights: str
    arm: str
    # Repository and revision of the tokenizer, when it is the one of another model
    tokenizer: tuple[str, str] | None = None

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
                source = self.files.tokenizer or (self.files.repo, self.files.revision)
                self._loaded = (self._open_session(), _open_tokenizer(*source))
        return self._loaded

    def run(self, text: TextInput) -> np.ndarray:
        """First output of the model for one text, or for a pair of them."""
        session, tokenizer = self.load()
        encoding = tokenizer.encode(*text) if isinstance(text, tuple) else tokenizer.encode(text)
        inputs = {
            "input_ids": encoding.ids,
            "attention_mask": encoding.attention_mask,
            "token_type_ids": encoding.type_ids,
        }
        wanted = {i.name for i in session.get_inputs()}
        feeds = {k: np.array([v], dtype=np.int64) for k, v in inputs.items() if k in wanted}
        output: np.ndarray = session.run(None, feeds)[0][0]
        return output

    def _open_session(self) -> ort.InferenceSession:
        options = ort.SessionOptions()
        options.log_severity_level = 3
        options.intra_op_num_threads = _THREADS
        path = hf_hub_download(
            self.files.repo, self.files.weights_file, revision=self.files.revision
        )
        return ort.InferenceSession(path, options, providers=["CPUExecutionProvider"])


@lru_cache
def _open_tokenizer(repo: str, revision: str) -> Tokenizer:
    """One copy for every model that uses it: each takes some 200 MB."""
    tokenizer = Tokenizer.from_file(hf_hub_download(repo, "tokenizer.json", revision=revision))
    tokenizer.no_padding()
    tokenizer.enable_truncation(_MAX_TOKENS)
    return tokenizer
