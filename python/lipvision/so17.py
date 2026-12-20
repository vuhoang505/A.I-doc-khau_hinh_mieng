"""Inference-only implementation of the visual ResNet/Conformer used by VietLip SO17.

No imports from a checkpoint, training project, mobile service or cloud SDK.
Parameters are read directly from the verified memory-mapped FP32 state dict.
"""
from __future__ import annotations

from importlib.util import find_spec
import math
from pathlib import Path
from time import perf_counter

import numpy as np

from . import native, short_ctc
from .beam import search
from .recognition import Decoded
from .registry import MODELS, Model, ModelError, SO17_DIGESTS, VI_ID

D, HEADS, K = 768, 12, 64
EOS = 2001


def _sinusoid(torch, times):
    freq = torch.exp(torch.arange(0, D, 2, dtype=torch.float32) * (-math.log(10000) / D))
    phase = times[:, None].float() * freq
    return torch.stack((phase.sin(), phase.cos()), dim=-1).flatten(1)


class Network:
    def __init__(self, params):
        import torch
        self.torch, self.fn, self.p = torch, torch.nn.functional, params

    def linear(self, x, name):
        return self.fn.linear(x, self.p[name + ".weight"], self.p.get(name + ".bias"))

    def norm(self, x, name):
        return self.fn.layer_norm(x, (D,), self.p[name + ".weight"], self.p[name + ".bias"], eps=1e-12)

    def batch(self, x, name):
        p = self.p
        return self.fn.batch_norm(x, p[name + ".running_mean"], p[name + ".running_var"],
                                  p[name + ".weight"], p[name + ".bias"], training=False)

    def features(self, video):
        # Time chunks overlap by the exact two-frame receptive field of the only temporal
        # convolution in the stem. This keeps activation memory independent of segment length.
        f, p = self.fn, self.p
        padded = f.pad(video, (0, 0, 0, 0, 2, 2))
        chunks = []
        for offset in range(0, video.shape[2], 20):
            part = padded[:, :, offset:offset + 24]
            x = f.conv3d(part, p["frontend.frontend3D.0.weight"], stride=(1, 2, 2), padding=(0, 3, 3))
            x = f.silu(self.batch(x, "frontend.frontend3D.1"))
            x = f.max_pool3d(x, (1, 3, 3), (1, 2, 2), (0, 1, 1))
            x = x[0].transpose(0, 1).contiguous(memory_format=self.torch.channels_last)
            for level in range(1, 5):
                for block in range(2):
                    name = f"frontend.trunk.layer{level}.{block}."
                    stride = 2 if level > 1 and block == 0 else 1
                    residual = x
                    if stride == 2:
                        residual = f.conv2d(x, p[name + "downsample.0.weight"], stride=2)
                        residual = self.batch(residual, name + "downsample.1")
                    x = f.conv2d(x, p[name + "conv1.weight"], stride=stride, padding=1)
                    x = f.silu(self.batch(x, name + "bn1"))
                    x = f.conv2d(x, p[name + "conv2.weight"], padding=1)
                    x = f.silu(self.batch(x, name + "bn2") + residual)
            chunks.append(x.mean((2, 3)))
        return self.torch.cat(chunks, dim=0)

    def ffn(self, x, prefix):
        y = self.linear(x, prefix + ".w_1").relu()
        return self.linear(y, prefix + ".w_2")

    def relative_attention(self, x, name, positional, index):
        length = len(x)

        def project(y, part):
            return self.linear(y, name + ".linear_" + part).reshape(-1, HEADS, K).transpose(0, 1)

        q, k, v = (project(x, part) for part in ("q", "k", "v"))
        pos = project(positional, "pos")
        content = (q + self.p[name + ".pos_bias_u"][:, None]) @ k.transpose(-2, -1)
        relative = (q + self.p[name + ".pos_bias_v"][:, None]) @ pos.transpose(-2, -1)
        relative = relative.gather(2, index)
        distribution = ((content + relative) / math.sqrt(K)).softmax(-1)
        joined = (distribution @ v).transpose(0, 1).reshape(length, D)
        return self.linear(joined, name + ".linear_out")

    def temporal_conv(self, x, name):
        def conv(data, layer, groups=1, padding=0):
            key = name + "." + layer
            return self.fn.conv1d(data, self.p[key + ".weight"], self.p[key + ".bias"],
                                  padding=padding, groups=groups)

        z = self.fn.glu(conv(x.T[None], "pointwise_cov1"), dim=1)
        z = conv(z, "depthwise_conv", groups=D, padding=15)
        z = self.fn.silu(self.batch(z, name + ".norm"))
        return conv(z, "pointwise_cov2")[0].T

    def encode(self, video):
        torch = self.torch
        x = self.linear(self.features(video), "proj_encoder") * math.sqrt(D)
        n = len(x)
        positional = _sinusoid(torch, torch.arange(n - 1, -n, -1))
        times = torch.arange(n)
        index = (n - 1 + times[None, :] - times[:, None]).expand(HEADS, -1, -1)
        for layer in range(12):
            base = f"encoder.encoders.{layer}."
            x = x + self.ffn(self.norm(x, base + "norm_ff_macaron"), base + "feed_forward_macaron") * 0.5
            x = x + self.relative_attention(self.norm(x, base + "norm_mha"), base + "self_attn",
                                            positional, index)
            x = x + self.temporal_conv(self.norm(x, base + "norm_conv"), base + "conv_module")
            x = x + self.ffn(self.norm(x, base + "norm_ff"), base + "feed_forward") * 0.5
            x = self.norm(x, base + "norm_final")
        return self.norm(x, "encoder.after_norm")

    def ctc(self, x):
        return self.linear(x, "ctc.ctc_lo").log_softmax(-1)


class Decoder:
    """One-token Transformer updates with cached projections for six decoder layers."""
    def __init__(self, network: Network, encoded):
        self.net = network
        self.positional = _sinusoid(network.torch, network.torch.arange(161))
        self.memory = []
        self.cache = [None] * 6
        for layer in range(6):
            name = f"decoder.decoders.{layer}.src_attn"
            self.memory.append(tuple(self.project(encoded[None], name, part) for part in ("k", "v")))

    def project(self, value, name, part):
        y = self.net.linear(value, name + ".linear_" + part)
        return y.reshape(len(y), -1, HEADS, K).transpose(1, 2)

    def attend(self, value, name, key, memory):
        q = self.project(value, name, "q")
        result = self.net.fn.scaled_dot_product_attention(q, key, memory)
        return self.net.linear(result.transpose(1, 2).reshape(len(q), 1, D), name + ".linear_out")

    def step(self, ids, t):
        net = self.net
        x = net.p["decoder.embed.0.weight"][ids].unsqueeze(1) * math.sqrt(D) + self.positional[t]
        for i in range(6):
            name = f"decoder.decoders.{i}."
            query = net.norm(x, name + "norm1")
            kv = tuple(self.project(query, name + "self_attn", part) for part in ("k", "v"))
            if self.cache[i] is not None:
                kv = tuple(net.torch.cat((past, now), dim=2) for past, now in zip(self.cache[i], kv))
            self.cache[i] = kv
            x = x + self.attend(query, name + "self_attn", *kv)
            query = net.norm(x, name + "norm2")
            x = x + self.attend(query, name + "src_attn", *self.memory[i])
            x = x + net.ffn(net.norm(x, name + "norm3"), name + "feed_forward")
        logits = net.linear(net.norm(x[:, 0], "decoder.after_norm"), "decoder.output_layer")
        return logits.log_softmax(-1).numpy()

    def select(self, indices):
        order = self.net.torch.tensor(indices, dtype=self.net.torch.long)
        self.cache = [tuple(item.index_select(0, order) for item in group) for group in self.cache]

    def score_candidates(self, options: list[short_ctc.Tokens]) -> list[float]:
        """Score every CTC proposal through EOS, sharing the first forward pass."""
        scores = [0.0] * len(options)
        active = list(range(len(options)))
        position = 0
        while active:
            ids = [options[i][position - 1] for i in active] if position else [EOS]
            logp = self.step(ids, position)
            ongoing = []
            for row, i in enumerate(active):
                token = options[i][position] if position < len(options[i]) else EOS
                scores[i] += float(logp[row if position else 0, token])
                if token != EOS:
                    ongoing.append(row)
            if not ongoing:
                break
            self.select(ongoing if position else [0] * len(ongoing))
            active = [active[j] for j in ongoing]
            position += 1
        return scores


class VietLip:
    def __init__(self, model: Model, preference: str = "auto", root: Path = MODELS, *,
                 decoder="ctc", short_phrases=True):
        self.model, self.root, self.preference = model, root, preference
        self.network = self.sp = None
        self.backend = self.notice = ""
        if preference not in {"cpu", "auto", "gpu", "gpu1"}:
            raise ModelError("Backend không hợp lệ.")
        if decoder not in {"ctc", "beam"}:
            raise ModelError("Bộ giải mã SO17 không hợp lệ.")
        self.use_beam = decoder == "beam"
        self.short_phrases = short_phrases

    def available(self) -> tuple[str, ...]:
        if find_spec("torch") and find_spec("sentencepiece"):
            return ("PyTorch CPU",)
        return ()

    def load(self):
        if self.network is not None:
            return
        if (self.model.id != VI_ID or self.model.adapter != "vietlip_so17"
                or tuple(a.sha256 for a in self.model.files) != SO17_DIGESTS):
            raise ModelError("Chỉ hỗ trợ bản VietLip SO17 đã xác minh.")
        file, vocab, units = self.model.check(self.root)
        if not self.available():
            raise ModelError("SO17 cần PyTorch CPU và SentencePiece.")
        import sentencepiece
        import torch
        torch.set_num_threads(min(4, max(1, native.core().lv_threads() // 3)))
        sp = sentencepiece.SentencePieceProcessor(model_proto=vocab.read_bytes())
        rows = [line.rsplit(maxsplit=1) for line in units.read_text("utf-8-sig").splitlines()]
        if (sp.get_piece_size() != 2000 or len(rows) != 2000 or
                any(row != [sp.id_to_piece(i), str(i + 1)] for i, row in enumerate(rows))):
            raise ModelError("Thứ tự vi_units.txt khác bộ từ SentencePiece SO17.")
        if torch.serialization.get_unsafe_globals_in_checkpoint(file):
            raise ModelError("Từ chối checkpoint yêu cầu đối tượng Python bổ sung.")
        saved = torch.load(file, weights_only=True, mmap=True, map_location="cpu")
        identity, params = saved["identity"], saved["model"]
        if (identity.get("arm") != "SO" or identity.get("seed") != 17 or len(params) != 767
                or params["ctc.ctc_lo.weight"].shape != (2002, 768)
                or params["decoder.output_layer.weight"].shape != (2002, 768)
                or any(type(value) is not torch.Tensor or value.device.type != "cpu" for value in params.values())):
            raise ModelError("Cấu trúc checkpoint khác VietLip SO17.")
        self.sp = sp
        self.network = Network(params)
        self.backend = "PyTorch CPU"
        if self.preference.startswith("gpu"):
            self.notice = "SO17 dùng PyTorch CPU. DirectML chỉ áp dụng với mô hình ONNX."

    def preprocess(self, frames):
        return native.normalize(frames)

    def text(self, ids):
        if any(index <= 0 or index >= EOS for index in ids):
            raise ModelError("Token không hợp lệ.")
        return self.sp.decode([int(i) - 1 for i in ids]).strip()

    def decode(self, logits: np.ndarray) -> tuple[str, float | None]:
        if (logits.ndim != 2 or not 1 <= len(logits) <= 500 or logits.shape[1] != EOS + 1
                or not np.isfinite(logits).all()):
            raise ModelError("Đầu ra SO17 không hợp lệ.")
        best = logits.argmax(axis=1)
        mask = (best != 0) & (best != EOS) & np.r_[True, best[1:] != best[:-1]]
        if not mask.any():
            return "", None
        score = float(logits[np.flatnonzero(mask), best[mask]].mean())
        return self.text(best[mask]), score

    def recognize(self, frames: np.ndarray) -> Decoded:
        self.load()
        start = perf_counter()
        torch = self.network.torch
        alternatives = ()
        kind = "ctc_mean_logp_emitted"
        with torch.inference_mode():
            encoded = self.network.encode(torch.from_numpy(self.preprocess(frames)))
            ctc = self.network.ctc(encoded).numpy()
            if self.use_beam:
                kind = "joint_log_score_per_token"
                ids, score = search(ctc, Decoder(self.network, encoded))
                text = self.text(ids) if ids else ""
                if not text:
                    score = None
            elif self.short_phrases and 8 <= len(frames) <= short_ctc.MAX_STEPS:
                kind = "ctc_context_score"
                text, score, alternatives = short_ctc.contextual(
                    ctc, self.text, lambda options: Decoder(self.network, encoded).score_candidates(options))
            else:
                text, score = self.decode(ctc)
        return Decoded(text, score, (perf_counter() - start) * 1000, self.backend, kind, alternatives)

    def release(self):
        self.network = self.sp = None
        self.backend = self.notice = ""
