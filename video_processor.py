from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image


@dataclass
class VideoInfo:
    path: str
    frame_count: int
    fps: float
    width: int
    height: int
    duration_sec: float


def format_timestamp(seconds: float) -> str:
    seconds = max(0.0, seconds)
    mins = int(seconds // 60)
    secs = seconds % 60
    return f"{mins:02d}:{secs:04.1f}"


class VideoProcessor:
    """Handles video loading, fast frame extraction, and automatic best-frame scoring."""

    def __init__(self) -> None:
        self._cap: Optional[cv2.VideoCapture] = None
        self.info: Optional[VideoInfo] = None

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        self.info = None

    def open(self, path: str) -> VideoInfo:
        self.close()
        cap = cv2.VideoCapture(path)
        if not cap.isOpened():
            raise RuntimeError(f"Không thể mở file video: {path}")

        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = float(cap.get(cv2.CAP_PROP_FPS)) or 30.0
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        if frame_count <= 0:
            # Fallback: try reading at least 1 frame
            ok, frame = cap.read()
            if not ok or frame is None:
                cap.release()
                raise RuntimeError("Video không có khung hình hợp lệ.")
            frame_count = 1
            height, width = frame.shape[:2]
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)

        duration = frame_count / fps if fps > 0 else 0.0
        self._cap = cap
        self.info = VideoInfo(
            path=path,
            frame_count=frame_count,
            fps=fps,
            width=width,
            height=height,
            duration_sec=duration,
        )
        return self.info

    def get_frame(self, frame_idx: int) -> Optional[Image.Image]:
        if self._cap is None or self.info is None:
            return None
        idx = max(0, min(frame_idx, self.info.frame_count - 1))
        self._cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = self._cap.read()
        if not ok or frame is None:
            return None
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        return Image.fromarray(rgb)

    @staticmethod
    def _score_frame(bgr: np.ndarray) -> float:
        """Scores a video frame for thumbnail quality (sharpness, exposure, contrast, color)."""
        # Downscale for fast consistent scoring
        h, w = bgr.shape[:2]
        scale = 320.0 / max(h, w, 1)
        if scale < 1.0:
            small = cv2.resize(bgr, (max(1, int(w * scale)), max(1, int(h * scale))))
        else:
            small = bgr

        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        # 1. Sharpness via Laplacian variance (normalized)
        lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        sharpness = min(lap_var / 500.0, 2.0)

        # 2. Brightness balance (prefer mid-tones ~115-150, penalize very dark or blown-out frames)
        mean_bright = float(gray.mean())
        if mean_bright < 20 or mean_bright > 240:
            return 0.01  # Likely black/white transition frame
        brightness_score = 1.0 - abs(mean_bright - 130.0) / 130.0

        # 3. Contrast (std dev of luminance)
        contrast = min(float(gray.std()) / 65.0, 1.5)

        # 4. Saturation / colorfulness
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        sat_score = min(float(hsv[:, :, 1].mean()) / 120.0, 1.3)

        return (sharpness * 0.45) + (brightness_score * 0.25) + (contrast * 0.20) + (sat_score * 0.10)

    def find_best_frames(
        self,
        num_samples: int = 28,
        top_k: int = 5,
    ) -> List[Tuple[int, float, Image.Image]]:
        """Samples frames across the video and returns the top_k best-scoring candidates."""
        if self._cap is None or self.info is None:
            return []

        total = self.info.frame_count
        if total <= 1:
            img = self.get_frame(0)
            return [(0, 1.0, img)] if img is not None else []

        # Skip very beginning/end 4% to avoid fade-in / fade-out black frames
        start = int(total * 0.04) if total > 30 else 0
        end = int(total * 0.96) if total > 30 else total - 1
        end = max(start, end)

        sample_count = min(num_samples, max(1, end - start + 1))
        indices = np.linspace(start, end, sample_count, dtype=int)
        seen = set()
        scored: List[Tuple[int, float, Image.Image]] = []

        for idx in indices:
            idx_int = int(idx)
            if idx_int in seen:
                continue
            seen.add(idx_int)
            self._cap.set(cv2.CAP_PROP_POS_FRAMES, idx_int)
            ok, frame = self._cap.read()
            if not ok or frame is None:
                continue
            score = self._score_frame(frame)
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            scored.append((idx_int, score, Image.fromarray(rgb)))

        scored.sort(key=lambda item: item[1], reverse=True)

        # Pick top_k frames that are reasonably spaced apart in time
        min_gap = max(1, total // (top_k * 3))
        picked: List[Tuple[int, float, Image.Image]] = []
        for item in scored:
            if all(abs(item[0] - p[0]) >= min_gap for p in picked):
                picked.append(item)
            if len(picked) >= top_k:
                break

        # If spacing was too strict, fill remaining slots from top scored
        if len(picked) < top_k:
            picked_ids = {p[0] for p in picked}
            for item in scored:
                if item[0] not in picked_ids:
                    picked.append(item)
                    picked_ids.add(item[0])
                if len(picked) >= top_k:
                    break

        return picked

