"""Segment real observations and sample their presentation timeline at 25 Hz."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np

from .tracking import Observation


@dataclass(slots=True)
class Segment:
    start_ms: int
    end_ms: int
    frames: np.ndarray
    acquired_s: float


class Segmenter:
    """No inference on still images, long gaps, multiple faces, or isolated jitter."""

    def __init__(self, *, file_input: bool = False, short_phrases: bool = True):
        self.samples = deque(maxlen=320)
        self.short_phrases = short_phrases
        self.last_motion = None
        self.last_end = 0
        self.skipped = 0
        self.file_input = file_input
        self.duration_ms: int | None = None

    def _limit_reached(self, at: float) -> bool:
        # Prefer continuous context in files. Keep latency lower for the live reader.
        span = at - self.samples[0][0]
        if not self.file_input:
            return span >= 4960
        # Avoid cutting a final short fragment off a complete phrase near EOF.
        near_end = self.duration_ms is not None and 0 < self.duration_ms - at <= 1500
        return span >= 9460 or (span >= 7960 and not near_end)

    def _clear(self):
        self.samples.clear()
        self.last_motion = None

    @staticmethod
    def _steady_edge(items) -> int:
        """Count redundant leading samples with the same lip geometry."""
        anchor = items[0]
        if anchor[5] is None:
            return 0
        last = 0
        for index, item in enumerate(items[1:], start=1):
            if (item[5] is None or abs(item[4] - anchor[4]) > .002
                    or abs(item[5] - anchor[5]) > .003):
                break
            last = index
        return last if abs(items[last][0] - anchor[0]) >= 120 else 0

    @staticmethod
    def _trim_rest(data):
        """Keep a small visual lead-in and tail, removing only steady margins."""
        if len(data) < 8 or data[-1][0] - data[0][0] > 2800 or any(d[4] is None for d in data):
            return data
        left = Segmenter._steady_edge(data)
        right = Segmenter._steady_edge(data[::-1])
        unique = data[left:len(data) - right]
        if len(unique) >= 6 and unique[-1][0] - unique[0][0] >= 280:
            data = unique
        changes = []
        for left, right in zip(data, data[1:]):
            delta = abs(right[4] - left[4])
            width = abs(right[5] - left[5]) if right[5] and left[5] else 0
            if delta >= 0.018 or width >= 0.045:
                changes.append(right[0])
        # Slow closures or narrowing can span many small changes, especially
        # on a high-FPS camera. Do not cut a moving margin as if it were rest.
        def drifting(items):
            first = 0
            for i, current in enumerate(items):
                while current[0] - items[first][0] > 320:
                    first += 1
                for other in items[first:i]:
                    if (abs(current[4] - other[4]) >= .045 or
                            (current[5] and other[5] and abs(current[5] - other[5]) >= .095)):
                        return True
            return False

        if len(changes) < 2:
            return data
        # A steady open mouth can still be a vowel before the first large
        # movement. Only shorten a clearly closed-mouth lead-in.
        lead = [d for d in data if d[0] < changes[0]]
        closed = all(d[4] < 0.10 for d in lead)
        tail = [d for d in data if d[0] >= changes[-1]]
        trim_start = closed and changes[0] - data[0][0] > 240 and not drifting(lead)
        trim_end = data[-1][0] - changes[-1] > 280 and not drifting(tail)
        start = lead[-1][0] if trim_start else data[0][0]
        end = changes[-1] + 120 if trim_end else data[-1][0]
        kept = [d for d in data if start <= d[0] <= end]
        if len(kept) < 6 or kept[-1][0] - kept[0][0] < 280:
            return data
        return kept

    def flush(self) -> Segment | None:
        if not self.samples:
            return None
        data = list(self.samples)
        active = self.last_motion is not None
        self._clear()
        if not active:
            return None
        if self.short_phrases:
            data = self._trim_rest(data)
        times = np.asarray([s[0] for s in data])
        span = times[-1] - times[0]
        minimum_ms, minimum_samples = (280, 6) if self.short_phrases else (440, 8)
        if (span < minimum_ms or len(data) < minimum_samples or sum(s[2] for s in data) < 3
                or len(data) * 1000 / (span + 40) < 9):
            self.skipped += 1
            return None
        # The motion detector looks back over several frames. Its flag can
        # remain high after a manual cut even when the next segment is still.
        ratios = [s[4] for s in data if s[4] is not None]
        if len(ratios) == len(data) and max(ratios) - min(ratios) < 0.018:
            self.skipped += 1
            return None
        grid = np.arange(times[0], times[-1] + 20, 40.0)
        right = np.minimum(np.searchsorted(times, grid), len(times) - 1)
        left = np.maximum(right - 1, 0)
        indices = np.where(np.abs(times[right] - grid) < np.abs(times[left] - grid), right, left)
        crops = np.stack([data[i][1] for i in indices])
        start = max(self.last_end, round(times[0]))
        end = max(start + 1, round(times[-1] + 40))
        if self.duration_ms and max(start, times[-1]) < self.duration_ms < end:
            end = self.duration_ms
        self.last_end = end
        return Segment(start, end, crops, data[-1][3])

    def feed(self, at: float, obs: Observation, acquired_s: float) -> Segment | None:
        ready = None
        if obs.boundary or (self.samples and (at - self.samples[-1][0] > 160 or at <= self.samples[-1][0])):
            ready = self.flush()
        if not obs.usable or obs.crop is None:
            return ready
        if self.samples and at - self.samples[-1][0] < 16:
            return ready
        self.samples.append((at, obs.crop, obs.moving, acquired_s,
                             obs.motion.ratio if obs.motion else None, obs.relative_width))
        if obs.moving:
            self.last_motion = at
        if self.last_motion is None:
            lead = 440 if self.short_phrases else 320
            while self.samples and at - self.samples[0][0] > lead:
                self.samples.popleft()
        elif (at - self.last_motion >= 400 or self._limit_reached(at)
              or len(self.samples) == self.samples.maxlen):
            return self.flush()
        return ready
