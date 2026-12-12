from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Tuple

ASPECT_RATIOS: Dict[str, Tuple[int, int] | None] = {
    "16:9 YouTube (1280x720)": (1280, 720),
    "16:9 Full HD (1920x1080)": (1920, 1080),
    "9:16 Shorts/TikTok (1080x1920)": (1080, 1920),
    "1:1 Vuông (1080x1080)": (1080, 1080),
    "Gốc (Original)": None,
}

CROP_MODES: List[str] = [
    "Cắt vừa khung (Fill)",
    "Nền mờ (Blur Fit)",
]


@dataclass
class TextLayer:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    name: str = "Lớp Text"
    text: str = "TIÊU ĐỀ NỔI BẬT"
    # Normalized coordinates (0.0 to 1.0) relative to output canvas size
    x: float = 0.5
    y: float = 0.78
    align: str = "center"  # "left", "center", "right"
    font_name: str = "Arial"
    font_size: int = 84
    bold: bool = True
    italic: bool = False
    uppercase: bool = False
    color: str = "#FFE600"
    stroke_width: int = 6
    stroke_color: str = "#000000"
    shadow_enabled: bool = True
    shadow_offset_x: int = 6
    shadow_offset_y: int = 6
    shadow_blur: int = 8
    shadow_color: str = "#000000"
    shadow_opacity: int = 190
    bg_enabled: bool = False
    bg_color: str = "#E61919"
    bg_opacity: int = 230
    bg_padding_x: int = 24
    bg_padding_y: int = 12
    bg_radius: int = 16
    rotation: float = 0.0
    line_spacing: int = 10
    visible: bool = True

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "TextLayer":
        valid_keys = cls.__dataclass_fields__.keys()
        filtered = {k: v for k, v in data.items() if k in valid_keys}
        return cls(**filtered)


@dataclass
class ThumbnailConfig:
    aspect_ratio: str = "16:9 YouTube (1280x720)"
    crop_mode: str = "Cắt vừa khung (Fill)"
    brightness: float = 1.0
    contrast: float = 1.08
    saturation: float = 1.12
    vignette: float = 0.25
    bottom_gradient: float = 0.35

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "ThumbnailConfig":
        valid_keys = cls.__dataclass_fields__.keys()
        filtered = {k: v for k, v in data.items() if k in valid_keys}
        return cls(**filtered)


# Style presets that can be applied to the currently selected TextLayer
TEXT_STYLE_PRESETS: Dict[str, dict] = {
    "YouTube Vàng": {
        "color": "#FFE600",
        "bold": True,
        "uppercase": True,
        "stroke_width": 7,
        "stroke_color": "#000000",
        "shadow_enabled": True,
        "shadow_offset_x": 6,
        "shadow_offset_y": 6,
        "shadow_blur": 8,
        "shadow_opacity": 200,
        "bg_enabled": False,
    },
    "Badge Đỏ": {
        "color": "#FFFFFF",
        "bold": True,
        "uppercase": True,
        "stroke_width": 0,
        "shadow_enabled": True,
        "shadow_offset_x": 3,
        "shadow_offset_y": 4,
        "shadow_blur": 6,
        "shadow_opacity": 160,
        "bg_enabled": True,
        "bg_color": "#E50914",
        "bg_opacity": 245,
        "bg_padding_x": 22,
        "bg_padding_y": 10,
        "bg_radius": 14,
    },
    "Phụ Đề Nền Tối": {
        "color": "#FFFFFF",
        "bold": False,
        "uppercase": False,
        "stroke_width": 0,
        "shadow_enabled": False,
        "bg_enabled": True,
        "bg_color": "#000000",
        "bg_opacity": 185,
        "bg_padding_x": 24,
        "bg_padding_y": 12,
        "bg_radius": 12,
    },
    "Trắng Sạch": {
        "color": "#FFFFFF",
        "bold": True,
        "uppercase": False,
        "stroke_width": 5,
        "stroke_color": "#111111",
        "shadow_enabled": True,
        "shadow_offset_x": 4,
        "shadow_offset_y": 5,
        "shadow_blur": 10,
        "shadow_opacity": 180,
        "bg_enabled": False,
    },
}


def create_default_layers() -> List[TextLayer]:
    return [
        TextLayer(
            name="Badge / Nhãn",
            text="MỚI NHẤT",
            x=0.18,
            y=0.14,
            font_name="Arial",
            font_size=36,
            bold=True,
            uppercase=True,
            color="#FFFFFF",
            stroke_width=0,
            shadow_enabled=True,
            shadow_offset_x=3,
            shadow_offset_y=4,
            shadow_blur=6,
            shadow_opacity=150,
            bg_enabled=True,
            bg_color="#E50914",
            bg_opacity=240,
            bg_padding_x=20,
            bg_padding_y=10,
            bg_radius=12,
        ),
        TextLayer(
            name="Tiêu đề chính",
            text="TIÊU ĐỀ VIDEO CỰC CUỐN",
            x=0.5,
            y=0.73,
            font_name="Arial",
            font_size=82,
            bold=True,
            uppercase=True,
            color="#FFE600",
            stroke_width=7,
            stroke_color="#000000",
            shadow_enabled=True,
            shadow_offset_x=6,
            shadow_offset_y=6,
            shadow_blur=8,
            shadow_opacity=200,
            bg_enabled=False,
        ),
        TextLayer(
            name="Phụ đề",
            text="Hướng dẫn chi tiết từ A đến Z",
            x=0.5,
            y=0.88,
            font_name="Arial",
            font_size=40,
            bold=True,
            uppercase=False,
            color="#FFFFFF",
            stroke_width=2,
            stroke_color="#000000",
            shadow_enabled=False,
            bg_enabled=True,
            bg_color="#000000",
            bg_opacity=180,
            bg_padding_x=24,
            bg_padding_y=10,
            bg_radius=12,
        ),
    ]

