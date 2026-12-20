"""Bounded visual CTC search. Candidate strings come only from model emissions."""
from __future__ import annotations

from collections.abc import Callable, Sequence
import math
import numpy as np

from .registry import ModelError

MAX_STEPS = 40
LOW = -math.inf
Tokens = tuple[int, ...]


def _logadd(a: float, b: float) -> float:
    if b > a:
        a, b = b, a
    return a if b == LOW else a + math.log1p(math.exp(b - a))


def prefixes(logp: np.ndarray, width: int = 10) -> list[Tokens]:
    """Bounded search. Each prefix has separate blank and non-blank ending paths."""
    if (logp.ndim != 2 or not 1 <= len(logp) <= MAX_STEPS * 2 or logp.shape[1] < 3
            or not 1 <= width <= 32 or not np.isfinite(logp).all()):
        raise ModelError("Điểm CTC cho đoạn ngắn không hợp lệ.")
    active = {(): (0.0, LOW)}
    count = min(width, logp.shape[1] - 2)
    for row in logp:
        # Exclude the VSR model's final EOS symbol from spoken pieces.
        top = np.argpartition(-row[1:-1], count - 1)[:count] + 1
        choices = [(int(i), float(row[i])) for i in top]
        next_step = {}
        for prefix, (blank, token) in active.items():
            full = _logadd(blank, token)
            same = token + float(row[prefix[-1]]) if prefix else LOW
            prior = next_step.get(prefix, (LOW, LOW))
            next_step[prefix] = full + float(row[0]), _logadd(prior[1], same)
            for index, value in choices:
                before = blank if prefix and prefix[-1] == index else full
                if before == LOW:
                    continue
                after = prefix + (index,)
                old = next_step.get(after, (LOW, LOW))
                next_step[after] = old[0], _logadd(old[1], before + value)
        ranked = sorted(next_step.items(), key=lambda pair: _logadd(*pair[1]), reverse=True)
        active = dict(ranked[:width])
    return list(active)


def alignment_scores(logp: np.ndarray, options: Sequence[Tokens]) -> np.ndarray:
    """Exact log-sum of CTC paths per proposed token string, including repeated tokens."""
    if not options:
        return np.empty(0, dtype=np.float64)
    lengths = np.array([len(item) * 2 for item in options])
    states = np.zeros((len(options), 1 + int(lengths.max())), dtype=np.int32)
    for i, option in enumerate(options):
        states[i, 1:len(option)*2:2] = option
    skip = np.zeros_like(states, dtype=bool)
    skip[:, 2:] = (states[:, 2:] != 0) & (states[:, 2:] != states[:, :-2])
    paths = np.full(states.shape, LOW)
    paths[:, 0] = 0.0
    for frame in logp:
        step = paths.copy()
        step[:, 1:] = np.logaddexp(step[:, 1:], paths[:, :-1])
        step[:, 2:] = np.logaddexp(step[:, 2:], np.where(skip[:, 2:], paths[:, :-2], LOW))
        paths = step + frame[states]
    rows = np.arange(len(options))
    return np.logaddexp(paths[rows, lengths], np.where(lengths > 0, paths[rows, lengths - 1], LOW))


def retime(frames: np.ndarray, factor: float) -> np.ndarray:
    """Choose real images at a slightly different cadence for a second opinion."""
    count = max(8, round(len(frames) * factor))
    indices = np.rint(np.linspace(0, len(frames) - 1, count)).astype(np.intp)
    return frames[indices]


def _printable(text: str) -> bool:
    return (text.isprintable() and any(c.isalnum() for c in text)
            and "⁇" not in text and "\ufffd" not in text and "<unk>" not in text.lower())


def rank(views: Sequence[np.ndarray], text_for: Callable[[Tokens], str]) -> list[tuple[str, float]]:
    """Average probabilities over views before comparing different texts. Keep silence as a candidate."""
    if not 1 <= len(views) <= 5:
        raise ModelError("Cần một đến năm chuỗi quan sát.")
    vocab = None
    options = {()}
    for view in views:
        if view.ndim != 2 or (vocab is not None and view.shape[1] != vocab):
            raise ModelError("Các lần giải mã phải dùng cùng bộ từ vựng.")
        vocab = view.shape[1]
        options.update(prefixes(view))
    choices = sorted(options)
    scores = np.stack([alignment_scores(view, choices) for view in views])
    values = np.logaddexp.reduce(scores, axis=0) - math.log(len(views))
    merged = {}
    for option, value in zip(choices, values):
        if not math.isfinite(value):
            continue
        text = text_for(option).strip() if option else ""
        if text and not _printable(text):
            continue
        merged[text] = _logadd(merged.get(text, LOW), float(value))
    return sorted(merged.items(), key=lambda pair: pair[1], reverse=True)


def _select(best: list[tuple[str, float]], gap: float):
    if not best or not best[0][0]:
        return "", None, ()
    text, score = best[0]
    other = tuple(word for word, value in best[1:] if word and value >= score - gap)[:2]
    return text, score, other


def contextual(logp: np.ndarray, text_for: Callable[[Tokens], str],
               score_context: Callable[[list[Tokens]], list[float]]):
    """Combine CTC alignments with teacher-forced decoder scores from the same images."""
    options = prefixes(logp, width=12)
    if () not in options:
        options.append(())
    ctc_scores = alignment_scores(logp, options)
    leader = int(np.argmax(ctc_scores))
    top = ctc_scores[leader]
    # Keep an explicit pause when it is the strongest CTC path. A diffuse
    # lattice (all candidates below .1) can still benefit from context.
    if not options[leader] and top >= math.log(.1):
        return "", None, ()
    # If the visual alignment itself is decisive, only let comparable
    # alignments compete. Otherwise keep the full beam for short utterances.
    if top >= math.log(1 / 3):
        keep = ctc_scores >= top - math.log(2)
        options = [option for option, valid in zip(options, keep) if valid]
        ctc_scores = ctc_scores[keep]
    context = score_context(options)
    if len(context) != len(options) or not np.isfinite(context).all():
        raise ModelError("Điểm ngữ cảnh của đoạn ngắn không hợp lệ.")
    # Include EOS in the length. Use partial length normalization so shorter
    # tokenizations do not always win. Preserve the best path per distinct text.
    scores = {}
    for option, ctc, attention in zip(options, ctc_scores, context):
        text = text_for(option).strip() if option else ""
        if option and not _printable(text):
            continue
        value = (float(ctc) + float(attention)) / (2 * math.sqrt(len(option) + 1))
        if math.isfinite(value):
            scores[text] = max(scores.get(text, LOW), value)
    return _select(sorted(scores.items(), key=lambda x: x[1], reverse=True), 1.25)


def _cadences(length: int) -> tuple[float, ...]:
    # Brief inputs need expansion. For longer ones compare a compressed
    # articulation too, keeping a 640 ms view only when it fits within 2x.
    if length < 16:
        return (16 / length, 1.24, 1.55)
    if length < 20:
        return (.76, 1.24, 1.55)
    return (.60, 16 / length if length <= 26 else .76, 1.24)


def decode(frames: np.ndarray, primary: np.ndarray, predict: Callable[[np.ndarray], np.ndarray],
           text_for: Callable[[Tokens], str]) -> tuple[str, float | None, tuple[str, ...]]:
    if not 8 <= len(frames) <= MAX_STEPS or primary.ndim != 2 or len(primary) != len(frames):
        raise ModelError("Độ dài đoạn ngắn không hợp lệ.")
    best = rank([primary], text_for)
    if best and best[0][1] < math.log(.70):
        views = [primary]
        for factor in _cadences(len(frames)):
            variant = retime(frames, factor)
            if any(len(view) == len(variant) for view in views):
                continue
            scores = predict(variant)
            if scores.shape != (len(variant), primary.shape[1]):
                raise ModelError("Đầu ra không khớp số ảnh đã chọn.")
            views.append(scores)
        best = rank(views, text_for)
    return _select(best, 2.3)
