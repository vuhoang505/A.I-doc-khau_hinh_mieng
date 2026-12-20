"""Temporal face tracking, geometric measurements and a single-subject quality gate."""
from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass, field
from math import atan2, degrees, hypot
from time import perf_counter

import cv2
import numpy as np

from . import native
from .registry import FACE, MODELS

LEFT_EYE = [33, 133, 159, 145]
RIGHT_EYE = [263, 362, 386, 374]
LIP = [61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291,
       375, 321, 405, 314, 17, 84, 181, 91, 146]
INNER = [78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308,
         324, 318, 402, 317, 14, 87, 178, 88, 95]
FEATURES = [*LEFT_EYE, *RIGHT_EYE, 1, 4, 6, 98, 327, 9, 10, 152,
            127, 234, 93, 132, 172, 136, 150, 176, 148, 377, 400, 379, 365, 397, 361, 323, 454, 356]


@dataclass(slots=True)
class Observation:
    faces: int
    quality: str
    usable: bool = False
    moving: bool = False
    boundary: bool = False
    crop: np.ndarray | None = None
    motion: native.Motion | None = None
    yaw: float | None = None
    pitch: float | None = None
    relative_width: float | None = None
    cover: float | None = None
    brightness: float | None = None
    edge: float | None = None
    boxes: list = field(default_factory=list)
    points: list = field(default_factory=list)

    def metadata(self) -> dict:
        data = dict(faces=self.faces, quality=self.quality, usable=self.usable, moving=self.moving,
                    yaw=self.yaw, pitch=self.pitch, relative_width=self.relative_width,
                    cover=self.cover, brightness=self.brightness,
                    edge=self.edge, boxes=self.boxes, points=self.points)
        if self.motion:
            data.update(asdict(self.motion))
        return data


def _pose(matrix) -> tuple[float | None, float | None]:
    if matrix is None:
        return None, None
    m = np.asarray(matrix, dtype=float)
    if m.shape != (4, 4) or not np.isfinite(m).all():
        return None, None
    yaw = degrees(atan2(-m[2, 0], hypot(m[0, 0], m[1, 0])))
    pitch = degrees(atan2(m[2, 1], m[2, 2]))
    return yaw, pitch


def _anchors(p: np.ndarray) -> np.ndarray:
    return np.stack((p[LEFT_EYE].mean(0), p[RIGHT_EYE].mean(0), p[1],
                     p[[61, 291, 13, 14]].mean(0), p[61], p[291], p[13], p[14]))


class Geometry:
    """A causal version of the four-anchor alignment for live and file input."""

    def __init__(self):
        self.motion = native.MotionTracker()
        self.shapes = deque(maxlen=7)
        self.openings = deque(maxlen=16)
        self.last_wide = None
        self.previous = None
        self.at = -1.0

    def reset_activity(self):
        """Start a new speech window without losing the current face alignment."""
        self.openings.clear()

    def reset(self):
        self.shapes.clear()
        self.reset_activity()
        self.last_wide = None
        self.motion.reset()
        self.previous = None
        self.at = -1.0

    def observe(self, frame: native.Frame, faces: list[np.ndarray], matrix=None) -> Observation:
        h, w = frame.rgb.shape[:2]
        boxes = []
        for points in faces:
            if points.shape != (478, 2) or not np.isfinite(points).all():
                self.reset()
                return Observation(0, "Điểm mốc không rõ", boundary=True)
            lo, hi = np.maximum(points.min(0), 0), np.minimum(points.max(0), [w - 1, h - 1])
            boxes.append(np.rint([*lo, *hi]).astype(int).tolist())
        if len(faces) != 1:
            self.reset()
            return Observation(len(faces), "Nhiều khuôn mặt · tạm ngưng" if faces else "Chưa thấy khuôn mặt",
                               boundary=len(faces) > 1, boxes=boxes)

        p, at = faces[0], frame.media_ms
        xy = _anchors(p)
        eyes = float(np.linalg.norm(xy[0] - xy[1]))
        if eyes < 5 or np.linalg.norm(xy[4] - xy[5]) < 2:
            self.reset()
            return Observation(1, "Mặt quá nhỏ", boxes=boxes, boundary=True)
        discontinuity = self.previous is not None and (
            at <= self.at or at - self.at > 200
            or np.linalg.norm(xy[3] - self.previous[3]) > eyes * 0.65
            or not 0.65 <= np.linalg.norm(self.previous[0] - self.previous[1]) / eyes <= 1.55)
        if discontinuity:
            self.reset()
        self.at, self.previous = at, xy
        self.shapes.append(xy[:4])
        # Suppress detector jitter in shape while retaining current translation.
        smoothed = np.mean(self.shapes, axis=0)
        smoothed += xy[:4].mean(0) - smoothed.mean(0)
        try:
            motion = self.motion.measure(xy, at)
            patch, coverage = native.crop(frame.rgb, smoothed)
        except ValueError:
            self.reset()
            return Observation(1, "Không căn chỉnh được môi", boundary=True, boxes=boxes)
        yaw, pitch = _pose(matrix)
        center = patch[24:64, 14:74]
        light = float(center.mean())
        edge = float(cv2.Laplacian(center, cv2.CV_32F).var())
        relative_width = motion.width / eyes
        # Retain brief lip narrowing while the face remains at the same distance.
        narrow = (self.last_wide is not None and at - self.last_wide[0] <= 280
                  and 0.87 <= eyes / self.last_wide[1] <= 1.15)
        problem = ""
        if coverage < 0.84:
            problem = "Vùng môi ra ngoài khung"
        elif motion.width < (15 if narrow else 18):
            problem = "Môi quá nhỏ · hãy tới gần"
        elif light < 24 or light > 241:
            problem = "Thiếu sáng" if light < 24 else "Quá sáng"
        elif abs(yaw or 0) > 45 or abs(pitch or 0) > 45 or abs(motion.roll) > 42:
            problem = "Góc mặt quá lớn"
        elif patch[39:49, 31:57].std() < 3:
            # An occluder's border can give a high whole-patch Laplacian score.
            problem = "Tâm môi bị che hoặc thiếu chi tiết"
        elif edge < 2.0 or center.std() < 5 or motion.ratio > 1.15:
            problem = "Khẩu hình không rõ"
        moving = False
        if not problem:
            if motion.width >= 18:
                self.last_wide = (at, eyes)
            # Match the segmenter's maximum gap between usable observations.
            # Invalid landmarks must not activate speech on the next clear frame.
            if self.openings and at - self.openings[-1][0] > 160:
                self.reset_activity()
            self.openings.append((at, motion.ratio, relative_width))
            while self.openings and at - self.openings[0][0] > 320:
                self.openings.popleft()
            ratios = [r for _, r, _ in self.openings]
            widths = [r for _, _, r in self.openings]
            # Rounded sounds can change lip width more than vertical opening.
            rounded = (len(widths) >= 4 and eyes >= 35 and max(widths) - min(widths) >= 0.095
                       and max(ratios) - min(ratios) >= 0.018)
            moving = len(ratios) >= 3 and (max(ratios) - min(ratios) >= 0.045 or rounded)
        groups = [np.rint(p[group]).astype(int).tolist() for group in (LIP, INNER, FEATURES)]
        return Observation(1, problem or "Đủ điều kiện", usable=not problem,
                           moving=moving, boundary=bool(discontinuity),
                           crop=patch, motion=motion, yaw=yaw, pitch=pitch, relative_width=relative_width, cover=coverage,
                           brightness=light, edge=edge, boxes=boxes, points=groups)


class Tracker:
    def __init__(self, quality: str, adaptive: bool):
        import mediapipe as mp
        self.mp = mp
        vision = mp.tasks.vision
        options = vision.FaceLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_buffer=FACE.check(MODELS).read_bytes()),
            running_mode=vision.RunningMode.VIDEO, num_faces=2,
            min_face_detection_confidence=0.5, min_face_presence_confidence=0.5,
            min_tracking_confidence=0.5, output_facial_transformation_matrixes=True)
        self._options = options
        self.detector = vision.FaceLandmarker.create_from_options(self._options)
        self.geometry = Geometry()
        self.max_edge = {"low": 448, "balanced": 640, "high": 896}[quality]
        self.edge = self.max_edge
        self.adaptive = adaptive
        self._clock = -1
        self._shape = None
        self._times = deque(maxlen=30)

    def reset(self):
        self.geometry.reset()
        if self._clock >= 0:
            # VIDEO mode retains tracking state. Do not carry it across a seek.
            fresh = self.mp.tasks.vision.FaceLandmarker.create_from_options(self._options)
            self.detector.close()
            self.detector = fresh
            self._clock = -1
        self._shape = None
        self._times.clear()

    def process(self, frame: native.Frame) -> Observation:
        start = perf_counter()
        img = frame.rgb
        h, w = img.shape[:2]
        if self._shape is not None and self._shape != (h, w):
            self.reset()
        self._shape = h, w
        factor = self.edge / max(w, h)
        if factor < 1:
            img = cv2.resize(img, (max(2, round(w * factor)), max(2, round(h * factor))),
                             interpolation=cv2.INTER_AREA)
        image = self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=np.ascontiguousarray(img))
        self._clock = max(self._clock + 1, round(frame.media_ms))
        result = self.detector.detect_for_video(image, self._clock)
        faces = [np.asarray([(p.x * w, p.y * h) for p in face]) for face in result.face_landmarks]
        matrix = result.facial_transformation_matrixes
        obs = self.geometry.observe(frame, faces, matrix[0] if matrix else None)
        if self.adaptive:
            self._times.append(perf_counter() - start)
            if len(self._times) == 30:
                mean = sum(self._times) / 30
                if mean > 0.038:
                    self.edge = max(384, self.edge - 128)
                elif mean < 0.023:
                    self.edge = min(self.max_edge, self.edge + 128)
                self._times.clear()
        return obs

    def close(self):
        self.detector.close()
