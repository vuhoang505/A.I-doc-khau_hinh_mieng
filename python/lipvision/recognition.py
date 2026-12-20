"""Local visual-only ONNX inference and model adapter selection."""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from time import perf_counter
from typing import Protocol

import numpy as np

from . import native, short_ctc
from .registry import MODELS, Model, ModelError

CPU = "CPUExecutionProvider"
DML = "DmlExecutionProvider"


@dataclass(frozen=True)
class Decoded:
    text: str
    score: float | None
    latency_ms: float
    backend: str
    score_kind: str = "ctc_mean_logp_emitted"
    alternatives: tuple[str, ...] = ()


class Adapter(Protocol):
    model: Model
    backend: str
    notice: str
    short_phrases: bool

    def available(self) -> tuple[str, ...]: ...
    def load(self) -> None: ...
    def release(self) -> None: ...
    def preprocess(self, frames: np.ndarray) -> np.ndarray: ...
    def decode(self, logits: np.ndarray) -> tuple[str, float | None]: ...
    def recognize(self, frames: np.ndarray) -> Decoded: ...


def providers() -> tuple[str, ...]:
    try:
        import onnxruntime as ort
        return tuple(ort.get_available_providers())
    except (ImportError, OSError):
        return ()


def ctc(log_probs: np.ndarray, tokens: list[str]) -> tuple[str, float | None]:
    if (log_probs.ndim != 2 or not 1 <= len(log_probs) <= 500
            or log_probs.shape[-1] != len(tokens) or not np.isfinite(log_probs).all()):
        raise ModelError("Đầu ra CTC không hợp lệ.")
    ids = log_probs.argmax(axis=-1)
    emit = np.r_[True, ids[1:] != ids[:-1]] & (ids != 0) & (ids != len(tokens) - 1)
    if not emit.any():
        return "", None
    text = "".join(tokens[index] for index in ids[emit]).replace("▁", " ")
    # First frame of each emitted CTC piece. This is a raw score, not confidence.
    score = float(np.mean(log_probs[np.flatnonzero(emit), ids[emit]], dtype=np.float64))
    return " ".join(text.split()), score


class AutoAvsrCTC:
    def __init__(self, model: Model, preference: str = "auto", root: Path = MODELS, *,
                 short_phrases: bool = True):
        if preference not in {"auto", "cpu", "gpu", "gpu1"}:
            raise ModelError("Backend không hợp lệ.")
        self.model = model
        self.preference = preference
        self.short_phrases = short_phrases
        self.root = root
        self.session = None
        self.tokens: list[str] = []
        self.backend = ""
        self.notice = ""
        self._weights: Path | None = None
        self._gpu = False

    def available(self) -> tuple[str, ...]:
        return tuple(p for p in providers() if p in (CPU, DML))

    def _session(self, gpu: bool):
        import onnxruntime as ort
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = max(1, min(4, native.core().lv_threads() // 3))
        opts.inter_op_num_threads = 1
        opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        opts.enable_mem_pattern = False
        opts.enable_cpu_mem_arena = False
        opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        device = 1 if self.preference == "gpu1" else 0
        order = [(DML, {"device_id": device}), CPU] if gpu else [CPU]
        session = ort.InferenceSession(str(self._weights), sess_options=opts, providers=order)
        session.disable_fallback()
        inputs, outputs = session.get_inputs(), session.get_outputs()
        if len(inputs) != 1 or len(outputs) != 1:
            raise ModelError("Cần đúng một tensor ảnh và một đầu ra log_probs.")
        x, y = inputs[0], outputs[0]
        if (x.name != "video" or x.type != "tensor(float)" or len(x.shape) != 5
                or x.shape[:2] != [1, 1] or x.shape[3:] != [88, 88]
                or isinstance(x.shape[2], int) or y.name != "log_probs"
                or y.type != "tensor(float)" or len(y.shape) != 2
                or y.shape[-1] != self.model.tokens):
            raise ModelError("Sai tên, kiểu hoặc kích thước tensor Auto-AVSR.")
        self._gpu = gpu and DML in session.get_providers()
        if gpu and not self._gpu:
            self.notice = "DirectML không khởi tạo được. Đã chuyển sang CPU."
        self.session = session
        self.backend = f"DirectML {device} + CPU" if self._gpu else "CPU"

    def load(self) -> None:
        if self.session is not None:
            return
        self.notice = ""
        self._weights, vocab = self.model.check(self.root)
        try:
            tokens = json.loads(vocab.read_text("utf-8"))
        except (ValueError, RecursionError) as exc:
            raise ModelError("Không đọc được bộ token.") from exc
        if (not isinstance(tokens, list) or len(tokens) != self.model.tokens
                or tokens[0] != "<blank>" or tokens[-1] != "<eos>"
                or not all(isinstance(k, str) and k.isprintable() and 0 < len(k) < 256 for k in tokens)):
            raise ModelError("Bộ token không khớp từ vựng CTC.")
        self.tokens = tokens
        available = self.available()
        if CPU not in available:
            raise ModelError("Thiếu ONNX Runtime có CPUExecutionProvider.")
        # For this dynamic INT8 graph CPU is the validated default even on multi-GPU laptops.
        if self.preference.startswith("gpu"):
            if DML in available:
                try:
                    self._session(True)
                    return
                except ModelError:
                    raise
                except Exception as exc:
                    self.notice = f"DirectML gặp lỗi {type(exc).__name__}. Đã chuyển sang CPU."
            else:
                self.notice = "Không có DirectML. Đã chuyển sang CPU."
        self._session(False)

    def release(self) -> None:
        self.session = None
        self.tokens = []
        self._weights = None
        self._gpu = False
        self.backend = ""

    def preprocess(self, frames: np.ndarray) -> np.ndarray:
        return native.normalize(frames)

    def decode(self, logits: np.ndarray) -> tuple[str, float | None]:
        return ctc(logits, self.tokens)

    def _infer(self, batch: np.ndarray) -> np.ndarray:
        result = self.session.run(["log_probs"], {"video": batch})[0]
        if result.shape != (batch.shape[2], self.model.tokens):
            raise ModelError("Số bước đầu ra không khớp chuỗi ảnh.")
        return result

    def _run(self, batch: np.ndarray) -> tuple[str, float | None]:
        return self.decode(self._infer(batch))

    def text(self, ids):
        return " ".join("".join(self.tokens[index] for index in ids).replace("▁", " ").split())

    def recognize(self, frames: np.ndarray) -> Decoded:
        self.load()
        start = perf_counter()
        batch = self.preprocess(frames)
        short = self.short_phrases and 8 <= len(frames) <= short_ctc.MAX_STEPS

        def read():
            if short:
                return short_ctc.decode(frames, self._infer(batch),
                                        lambda view: self._infer(self.preprocess(view)), self.text)
            text, score = self._run(batch)
            return text, score, ()

        try:
            text, score, alternatives = read()
        except Exception as exc:
            if not self._gpu:
                raise
            self.notice = f"Lỗi suy luận GPU {type(exc).__name__}. Đã chạy lại bằng CPU."
            self.session = None
            self._session(False)
            text, score, alternatives = read()
        return Decoded(text, score, (perf_counter() - start) * 1000, self.backend,
                       "ctc_sequence_logp" if short else "ctc_mean_logp_emitted", alternatives)


ADAPTERS = {"auto_avsr_ctc_v1": AutoAvsrCTC}


def adapter_for(model: Model, preference: str = "auto", root: Path = MODELS, *,
                decoder="ctc", short_phrases=True) -> Adapter:
    if model.adapter == "vietlip_so17":
        from .so17 import VietLip
        return VietLip(model, preference, root, decoder=decoder, short_phrases=short_phrases)
    if model.adapter not in ADAPTERS:
        raise ModelError("Chưa có bộ chuyển đổi cho loại mô hình này.")
    return ADAPTERS[model.adapter](model, preference, root, short_phrases=short_phrases)
