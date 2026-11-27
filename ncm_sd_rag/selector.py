"""Offline inference from the v0.1.0 checkpoint."""
import hashlib
import io
from importlib.resources import files
from types import MappingProxyType

import numpy as np

from .features import best_and_confidence, encode
from .network import CONTEXT_WIDTH, ENCODER_WIDTH, SLOTS, parameter_shapes, probabilities

MODEL_NAME = "navīkṛtam"
MODEL_ID = "navikrtam-1m-v0.1.2"
WEIGHTS_SHA256 = "79d5e6cee8e1524a9702c81f0a473befe0ca849b4b66ad1989fd437bdf81640a"
WEIGHTS_BYTES = 4_083_880
THRESHOLD = 0.93


def _load_weights(raw):
    if len(raw) != WEIGHTS_BYTES or hashlib.sha256(raw).hexdigest() != WEIGHTS_SHA256:
        raise ValueError("Packaged weights failed the v0.1.0 SHA-256 check")
    shapes = parameter_shapes(ENCODER_WIDTH, CONTEXT_WIDTH)
    with np.load(io.BytesIO(raw), allow_pickle=False) as archive:
        if sorted(archive.files) != sorted([*shapes, "format", "seed"]):
            raise ValueError("Unexpected NPZ members")
        for name, expected in (("format", 1), ("seed", 43)):
            scalar = archive[name]
            if scalar.shape != () or scalar.dtype != np.dtype("<i8") or scalar.item() != expected:
                raise ValueError(f"Invalid NPZ field: {name}")
        params = {}
        for name, shape in shapes.items():
            value = archive[name]
            if value.shape != shape or value.dtype != np.dtype("<f4") or not np.isfinite(value).all():
                raise ValueError(f"Invalid weight tensor: {name}")
            value.setflags(write=False)
            params[name] = value
    return MappingProxyType(params)


def _text(value, field, maximum, *, allow_blank=False):
    if not isinstance(value, str) or len(value) > maximum or (not allow_blank and not value.strip()):
        raise ValueError(f"Invalid {field}: expected {'a' if allow_blank else 'a nonblank'} string up to {maximum} characters")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValueError(f"Invalid Unicode in {field}") from exc
    return value


class Selector:
    """A shareable CPU model. Predictions preserve the supplied passage order."""

    __slots__ = ("_params",)

    @classmethod
    def load(cls):
        """Load and verify the packaged weights without accessing the network."""
        with files(__package__).joinpath("weights.npz").open("rb") as stream:
            params = _load_weights(stream.read(WEIGHTS_BYTES + 1))
        selector = cls.__new__(cls)
        selector._params = params
        return selector

    def __init__(self):
        raise TypeError("Use Selector.load() to initialize the checkpoint")

    def predict(self, question, candidates):
        """Score up to five pre-ranked passages, then select the best eligible address or abstain."""
        _text(question, "question", 8192)
        if not isinstance(candidates, (list, tuple)) or len(candidates) > SLOTS:
            raise ValueError("Expected a list or tuple of up to five ranked candidates")
        identifiers = []
        for candidate in candidates:
            if not isinstance(candidate, dict) or candidate.keys() - {"id", "text", "title"}:
                raise ValueError("Each candidate must be an object with id, text and optional title")
            identifier = _text(candidate.get("id"), "candidate id", 256)
            if identifier in identifiers:
                raise ValueError("Candidate ids must be unique")
            identifiers.append(identifier)
            _text(candidate.get("text"), "candidate text", 131072)
            _text(candidate.get("title", ""), "candidate title", 4096, allow_blank=True)

        x, mask = encode(question, candidates)
        probs = probabilities(self._params, x, mask)
        slot, confidence = best_and_confidence(probs, mask)
        selected = slot >= 0 and confidence >= THRESHOLD
        return {
            "model_id": MODEL_ID,
            "model_name": MODEL_NAME,
            "decision": "selected" if selected else "abstain",
            "selected_id": identifiers[slot] if selected else None,
            "threshold": THRESHOLD,
            "confidence": confidence,
            "null_probability": float(probs[SLOTS]),
            "candidates": [{"id": identifier, "probability": float(probs[i])}
                           for i, identifier in enumerate(identifiers)],
        }
