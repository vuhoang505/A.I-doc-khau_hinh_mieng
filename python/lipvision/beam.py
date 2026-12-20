"""Small hybrid CTC / autoregressive beam for Vietnamese visual speech."""
from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np

from .registry import ModelError


@dataclass(slots=True)
class Hypothesis:
    pieces: tuple[int, ...]
    decoder: float
    score: float
    # Log probability after each frame of *exactly* this transcript, ending
    # in a nonblank (column 0) or a blank (column 1).
    state: np.ndarray


def empty_state(logp: np.ndarray) -> np.ndarray:
    state = np.full((len(logp), 2), -np.inf, np.float64)
    state[:, 1] = np.cumsum(logp[:, 0], dtype=np.float64)
    return state


def extensions(logp: np.ndarray, parent: Hypothesis, ids: np.ndarray):
    """Score all next symbols by the disjoint first times each prefix becomes complete."""
    count = len(ids)
    states = np.full((count, len(logp), 2), -np.inf, dtype=np.float64)
    emissions = logp[:, ids].astype(np.float64)
    total = np.logaddexp(parent.state[:, 0], parent.state[:, 1])
    incoming = np.empty_like(emissions)
    incoming[0] = -np.inf if parent.pieces else 0.0
    incoming[1:] = total[:-1, None]
    if parent.pieces:
        # Appending a repeated CTC token requires an intervening blank.
        repeat = ids == parent.pieces[-1]
        incoming[1:, repeat] = parent.state[:-1, 1, None]
    starts = incoming + emissions
    scores = np.logaddexp.reduce(starts, axis=0)
    states[:, 0, 0] = starts[0]
    for t in range(1, len(logp)):
        previous, current = states[:, t - 1], states[:, t]
        current[:, 0] = np.logaddexp(starts[t], previous[:, 0] + emissions[t])
        current[:, 1] = np.logaddexp(previous[:, 0], previous[:, 1]) + logp[t, 0]
    return scores, states


def search(logp, decoder, width: int = 3, ctc_weight: float = 0.1) -> tuple[tuple[int, ...], float]:
    """Autoregressive proposals are re-ranked with full-sequence CTC prefix probabilities."""
    if logp.ndim != 2 or len(logp) == 0 or not np.isfinite(logp).all():
        raise ModelError("Điểm chuỗi không hợp lệ.")
    eos = logp.shape[1] - 1
    active = [Hypothesis((), 0.0, 0.0, empty_state(logp))]
    completed: tuple[tuple[int, ...], float] = ((), -math.inf)
    for step in range(min(160, len(logp)) + 1):
        last_tokens = [item.pieces[-1] if item.pieces else eos for item in active]
        next_scores = decoder.step(last_tokens, step)
        if not np.isfinite(next_scores).all():
            raise ModelError("Điểm bộ giải mã không hữu hạn.")
        options = []
        for i, parent in enumerate(active):
            probs = next_scores[i]
            end_ctc = np.logaddexp(*parent.state[-1])
            final = (1 - ctc_weight) * (parent.decoder + float(probs[eos])) + ctc_weight * end_ctc
            if final > completed[1]:
                completed = parent.pieces, float(final)
            if step == min(160, len(logp)):
                continue
            ids = np.argsort(-probs[1:eos], kind="stable")[:max(4, width * 2)] + 1
            prefix, states = extensions(logp, parent, ids)
            for j, token in enumerate(ids):
                generated = parent.decoder + float(probs[token])
                score = (1 - ctc_weight) * generated + ctc_weight * prefix[j]
                if score > completed[1] and math.isfinite(score):
                    options.append((i, Hypothesis(parent.pieces + (int(token),), generated,
                                                   float(score), states[j])))
        if not options:
            break
        best = sorted(options, key=lambda pair: pair[1].score, reverse=True)[:width]
        decoder.select([index for index, _ in best])
        active = [hyp for _, hyp in best]
    if not math.isfinite(completed[1]):
        raise ModelError("Không tìm được chuỗi token có điểm hữu hạn.")
    return completed[0], completed[1] / (len(completed[0]) + 1)
