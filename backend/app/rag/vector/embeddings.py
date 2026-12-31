"""Load the same pinned CPU embedding model for indexing and queries."""

from pathlib import Path
from typing import Protocol

MODEL_NAME = "BAAI/bge-small-en-v1.5"
MODEL_REPO = "Qdrant/bge-small-en-v1.5-onnx-Q"
MODEL_REVISION = "aa8f8b060edb00e03bfdd08813a2949946c8ba55"
MODEL_FILES = (
    "config.json",
    "model_optimized.onnx",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "vocab.txt",
)


class Embedder(Protocol):
    """Encode passages and search queries in the same vector space."""

    identity: str

    def passages(self, texts: list[str]) -> list[list[float]]:
        """Return one vector for each passage, in the original order."""
        ...

    def query(self, text: str) -> list[float]:
        """Return the search vector for a single query."""
        ...


class BgeEmbedder:
    """Run the pinned quantized ONNX model locally, without a GPU or hosted API."""

    identity = f"{MODEL_REPO}@{MODEL_REVISION}:retrieval-v1"

    def __init__(
        self, cache_dir: Path, threads: int = 2, *, local_only: bool = False
    ) -> None:
        """Resolve the model into the local cache and open one CPU session."""
        from fastembed import TextEmbedding
        from huggingface_hub import snapshot_download

        if threads < 1:
            raise ValueError("Embedding threads must be positive.")
        model_dir = snapshot_download(
            MODEL_REPO,
            revision=MODEL_REVISION,
            allow_patterns=MODEL_FILES,
            cache_dir=cache_dir,
            token=False,
            local_files_only=local_only,
        )
        self._model = TextEmbedding(
            model_name=MODEL_NAME,
            specific_model_path=model_dir,
            local_files_only=True,
            threads=threads,
        )

    def passages(self, texts: list[str]) -> list[list[float]]:
        """Encode a batch of document chunks."""
        return [vector.tolist() for vector in self._model.passage_embed(texts)]

    def query(self, text: str) -> list[float]:
        """Encode a bounded query using BGE's retrieval instruction."""
        instruction = "Represent this sentence for searching relevant passages: "
        return next(self._model.query_embed(instruction + text)).tolist()
