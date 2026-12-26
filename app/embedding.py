"""Local MiniLM ONNX sentence embeddings with mean pooling and L2 normalization."""
from functools import lru_cache
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"


class MiniLM:
    def __init__(self, directory: Path):
        model, tokenizer = directory / "model.onnx", directory / "tokenizer.json"
        if not model.is_file() or not tokenizer.is_file():
            raise RuntimeError("Local embedding model missing. Run python -m scripts.build_retrieval --download.")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = ort.InferenceSession(str(model), sess_options=options, providers=["CPUExecutionProvider"])
        self.tokenizer = Tokenizer.from_file(str(tokenizer))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        self.inputs = {i.name for i in self.session.get_inputs()}

    def encode(self, texts, batch_size=64):
        vectors = []
        for start in range(0, len(texts), batch_size):
            batch = self.tokenizer.encode_batch(texts[start:start + batch_size])
            ids = np.asarray([v.ids for v in batch], dtype=np.int64)
            mask = np.asarray([v.attention_mask for v in batch], dtype=np.int64)
            inputs = {"input_ids": ids, "attention_mask": mask,
                      "token_type_ids": np.asarray([v.type_ids for v in batch], dtype=np.int64)}
            hidden = self.session.run(None, {k: v for k, v in inputs.items() if k in self.inputs})[0]
            weights = mask[..., None].astype(np.float32)
            pooled = (hidden * weights).sum(axis=1) / np.maximum(weights.sum(axis=1), 1e-9)
            pooled /= np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-9)
            vectors.append(pooled.astype(np.float32))
        return np.concatenate(vectors, axis=0) if vectors else np.empty((0, 384), dtype=np.float32)


@lru_cache(maxsize=2)
def get_encoder(directory: Path):
    return MiniLM(directory)
