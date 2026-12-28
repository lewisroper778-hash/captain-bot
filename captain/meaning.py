"""Turns a sentence into numbers that are close together when the meanings are, so that memories can be found by what they're about.

The model is all-MiniLM-L6-v2, and it runs inside Dave. It used to run in Ollama, but where there was only room for one model there, every message pushed Gemma out of memory and
loaded it again. Now Gemma has Ollama to itself.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import re
import threading
import time
import unicodedata
from collections.abc import Callable
from pathlib import Path

log = logging.getLogger(__name__)
FOLDER = Path(os.environ.get("MEANING_DIR", "/opt/meaning"))       # put there when the image is built
LONGEST = 256                                                       # word pieces. More than this and the end is left off
Vector = tuple[float, ...]


class Reader:
    """The model and the way it splits words up. Loaded when it's first needed."""

    def __init__(self, folder: Path = FOLDER):
        self.folder, self.lock, self.model, self.pieces = folder, threading.Lock(), None, {}

    def there(self) -> bool:
        return (self.folder / "model.onnx").is_file() and (self.folder / "tokenizer.json").is_file()

    def _load(self) -> None:
        import onnxruntime
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 1                            # it's quick enough, and the other cores are Gemma's
        options.enable_cpu_mem_arena = False                        # hand memory back afterwards
        self.pieces = json.loads((self.folder / "tokenizer.json").read_text("utf-8"))["model"]["vocab"]
        self.model = onnxruntime.InferenceSession(str(self.folder / "model.onnx"), options, providers=["CPUExecutionProvider"])

    def split(self, text: str) -> list[int]:
        """Word pieces, the way BERT does it: lower case, no accents, punctuation on its own, longest known piece first."""
        plain = "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")
        spaced = []
        for c in plain:
            kind, code = unicodedata.category(c), ord(c)
            if c in "\t\n\r" or kind == "Zs":
                spaced.append(" ")
            elif code in (0, 0xFFFD) or kind[0] == "C":
                continue
            elif kind[0] == "P" or 33 <= code <= 47 or 58 <= code <= 64 or 91 <= code <= 96 or 123 <= code <= 126 or 0x4E00 <= code <= 0x9FFF or 0x3400 <= code <= 0x4DBF or 0xF900 <= code <= 0xFAFF:
                spaced.append(f" {c} ")
            else:
                spaced.append(c)
        found = [self.pieces["[CLS]"]]
        for word in "".join(spaced).split():
            parts, start = [], 0
            while start < len(word) and len(word) <= 100:
                end = len(word)
                while end > start and ("##" if start else "") + word[start:end] not in self.pieces:
                    end -= 1
                if end == start:
                    parts = []
                    break
                parts.append(self.pieces[("##" if start else "") + word[start:end]])
                start = end
            found += parts or [self.pieces["[UNK]"]]
            if len(found) >= LONGEST:
                break
        return found[:LONGEST - 1] + [self.pieces["[SEP]"]]

    def read(self, texts: list[str]) -> list[Vector]:
        import numpy
        with self.lock:
            if self.model is None:
                self._load()
            wants = {i.name for i in self.model.get_inputs()}
            found = []
            for text in texts:                                      # one at a time, so that a long one doesn't pad out the rest
                ids = numpy.array([self.split(text)], dtype=numpy.int64)
                given = {"input_ids": ids, "attention_mask": numpy.ones_like(ids), "token_type_ids": numpy.zeros_like(ids)}
                found.append(tuple(self.model.run(None, {k: v for k, v in given.items() if k in wants})[0][0].mean(axis=0).tolist()))
            return found


class Meaning:
    """What sentences mean, each a list of numbers of length 1. If that can't be worked out, recall falls back to matching words."""

    def __init__(self, read: Callable[[list[str]], list[Vector]] | None):
        self.read = read
        self.rest_until = 0.0
        self.recent: dict[str, Vector] = {}

    @classmethod
    def inside(cls, folder: Path = FOLDER) -> "Meaning":
        reader = Reader(folder)
        if not reader.there():
            log.warning("The model for finding memories by meaning isn't installed, so he'll match words instead.")
        return cls(reader.read if reader.there() else None)

    @property
    def works(self) -> bool:
        return bool(self.read) and time.monotonic() >= self.rest_until

    async def of(self, texts: list[str]) -> list[Vector | None]:
        texts = [re.sub(r"\s+", " ", t)[:900] for t in texts]
        new = [t for t in dict.fromkeys(texts) if t not in self.recent]
        if new and self.works:
            try:
                vectors = await asyncio.to_thread(self.read, new)
                if len(vectors) != len(new):
                    raise ValueError("wrong number of answers")
                if len(self.recent) > 400:
                    self.recent.clear()
                for text, vector in zip(new, vectors):
                    size = math.sqrt(sum(v * v for v in vector)) or 1.0
                    self.recent[text] = tuple(v / size for v in vector)
            except Exception as error:                              # whatever goes wrong here, he can still answer
                self.rest_until = time.monotonic() + 60
                log.warning("Remembering by words for now, not meaning (%s: %s)", type(error).__name__, error)
        return [self.recent.get(t) for t in texts]
