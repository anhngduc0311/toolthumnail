from __future__ import annotations

from typing import Dict, List, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from fonts import FontManager
from models import ASPECT_RATIOS, TextLayer, ThumbnailConfig


def hex_to_rgba(hex_color: str, alpha: int = 255) -> Tuple[int, int, int, int]:
    h = hex_color.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return (255, 255, 255, max(0, min(255, alpha)))
    try:
        r = int(h[0:2], 16)
        g = int(h[2:4], 16)
        b = int(h[4:6], 16)
        return (r, g, b, max(0, min(255, alpha)))
    except ValueError:
        return (255, 255, 255, max(0, min(255, alpha)))


class ThumbnailRenderer:
    """Composites video frame enhancements and styled multi-layer text into a thumbnail."""

    def __init__(self, font_manager: FontManager) -> None:
        self.font_manager = font_manager
        self._vignette_cache: Dict[Tuple[int, int, int], Image.Image] = {}
        self._gradient_cache: Dict[Tuple[int, int, int], Image.Image] = {}

    def _fit_base_image(
        self,
        source: Image.Image,
        config: ThumbnailConfig,
    ) -> Image.Image:
        target_size = ASPECT_RATIOS.get(config.aspect_ratio)
        if target_size is None:
            return source.convert("RGB")

        tw, th = target_size
        sw, sh = source.size
        if sw == 0 or sh == 0:
            return Image.new("RGB", (tw, th), (24, 24, 28))

        if config.crop_mode == "Nền mờ (Blur Fit)":
            # Background: fill + heavy blur + slight darken
            bg_scale = max(tw / sw, th / sh)
            bw, bh = int(round(sw * bg_scale)), int(round(sh * bg_scale))
            bg = source.resize((bw, bh), Image.Resampling.LANCZOS)
            left = (bw - tw) // 2
            top = (bh - th) // 2
            bg = bg.crop((left, top, left + tw, top + th))
            bg = bg.filter(ImageFilter.GaussianBlur(radius=24))
            bg = ImageEnhance.Brightness(bg).enhance(0.6)

            # Foreground: contain inside target
            fg_scale = min(tw / sw, th / sh)
            fw, fh = int(round(sw * fg_scale)), int(round(sh * fg_scale))
            fg = source.resize((fw, fh), Image.Resampling.LANCZOS)
            bg.paste(fg, ((tw - fw) // 2, (th - fh) // 2))
            return bg.convert("RGB")

        # Default: Fill (center crop)
        scale = max(tw / sw, th / sh)
        nw, nh = int(round(sw * scale)), int(round(sh * scale))
        resized = source.resize((nw, nh), Image.Resampling.LANCZOS)
        left = (nw - tw) // 2
        top = (nh - th) // 2
        return resized.crop((left, top, left + tw, top + th)).convert("RGB")

    def _apply_enhancements(self, img: Image.Image, config: ThumbnailConfig) -> Image.Image:
        if abs(config.brightness - 1.0) > 0.01:
            img = ImageEnhance.Brightness(img).enhance(config.brightness)
        if abs(config.contrast - 1.0) > 0.01:
            img = ImageEnhance.Contrast(img).enhance(config.contrast)
        if abs(config.saturation - 1.0) > 0.01:
            img = ImageEnhance.Color(img).enhance(config.saturation)

        rgba = img.convert("RGBA")
        w, h = rgba.size

        if config.vignette > 0.01:
            v_key = (w, h, int(round(config.vignette * 100)))
            overlay = self._vignette_cache.get(v_key)
            if overlay is None:
                yy, xx = np.ogrid[:h, :w]
                cx, cy = w / 2.0, h / 2.0
                dist = np.sqrt(((xx - cx) / max(cx, 1.0)) ** 2 + ((yy - cy) / max(cy, 1.0)) ** 2)
                # Smooth vignette starting around 0.45 radius
                mask = np.clip((dist - 0.45) / 0.95, 0.0, 1.0) ** 1.8
                alpha = (mask * (config.vignette * 210.0)).astype(np.uint8)
                arr = np.zeros((h, w, 4), dtype=np.uint8)
                arr[:, :, 3] = alpha
                overlay = Image.fromarray(arr, mode="RGBA")
                if len(self._vignette_cache) > 8:
                    self._vignette_cache.clear()
                self._vignette_cache[v_key] = overlay
            rgba = Image.alpha_composite(rgba, overlay)

        if config.bottom_gradient > 0.01:
            g_key = (w, h, int(round(config.bottom_gradient * 100)))
            grad = self._gradient_cache.get(g_key)
            if grad is None:
                # Dark gradient covering bottom 55% of the thumbnail
                y = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
                ramp = np.clip((y - 0.42) / 0.58, 0.0, 1.0) ** 1.4
                alpha_col = (ramp * (config.bottom_gradient * 230.0)).astype(np.uint8)
                arr = np.zeros((h, w, 4), dtype=np.uint8)
                arr[:, :, 3] = np.broadcast_to(alpha_col, (h, w))
                grad = Image.fromarray(arr, mode="RGBA")
                if len(self._gradient_cache) > 8:
                    self._gradient_cache.clear()
                self._gradient_cache[g_key] = grad
            rgba = Image.alpha_composite(rgba, grad)

        return rgba

    def _render_text_layer(
        self,
        layer: TextLayer,
        canvas_w: int,
        canvas_h: int,
    ) -> Tuple[Image.Image, Tuple[int, int, int, int]] | None:
        raw_text = layer.text or ""
        if not raw_text.strip():
            return None

        text = raw_text.upper() if layer.uppercase else raw_text
        font = self.font_manager.get_font(
            layer.font_name,
            layer.font_size,
            bold=layer.bold,
            italic=layer.italic,
        )

        # Measure multi-line text using dummy draw
        dummy = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
        d_draw = ImageDraw.Draw(dummy)
        stroke_w = max(0, int(layer.stroke_width))
        bbox = d_draw.multiline_textbbox(
            (0, 0),
            text,
            font=font,
            spacing=layer.line_spacing,
            align=layer.align,
            stroke_width=stroke_w,
        )
        text_w = max(1, bbox[2] - bbox[0])
        text_h = max(1, bbox[3] - bbox[1])

        pad_x = max(0, int(layer.bg_padding_x)) if layer.bg_enabled else 0
        pad_y = max(0, int(layer.bg_padding_y)) if layer.bg_enabled else 0

        blur_margin = (int(layer.shadow_blur) * 3) if layer.shadow_enabled else 0
        shadow_extra_x = abs(int(layer.shadow_offset_x)) if layer.shadow_enabled else 0
        shadow_extra_y = abs(int(layer.shadow_offset_y)) if layer.shadow_enabled else 0

        margin = max(12, blur_margin + max(shadow_extra_x, shadow_extra_y) + stroke_w + 8)
        box_w = text_w + pad_x * 2
        box_h = text_h + pad_y * 2
        patch_w = box_w + margin * 2
        patch_h = box_h + margin * 2

        patch = Image.new("RGBA", (patch_w, patch_h), (0, 0, 0, 0))

        # Coordinates of the background box inside patch
        box_x0 = margin
        box_y0 = margin
        box_x1 = margin + box_w
        box_y1 = margin + box_h

        # Coordinates to draw text so its visual top-left aligns with (box_x0 + pad_x, box_y0 + pad_y)
        text_x = box_x0 + pad_x - bbox[0]
        text_y = box_y0 + pad_y - bbox[1]

        # 1. Background box (if enabled)
        if layer.bg_enabled:
            bg_layer = Image.new("RGBA", (patch_w, patch_h), (0, 0, 0, 0))
            bg_draw = ImageDraw.Draw(bg_layer)
            bg_rgba = hex_to_rgba(layer.bg_color, layer.bg_opacity)
            radius = max(0, min(int(layer.bg_radius), min(box_w, box_h) // 2))
            bg_draw.rounded_rectangle(
                [box_x0, box_y0, box_x1, box_y1],
                radius=radius,
                fill=bg_rgba,
            )
            patch = Image.alpha_composite(patch, bg_layer)

        # 2. Drop shadow (if enabled)
        if layer.shadow_enabled and layer.shadow_opacity > 0:
            sh_layer = Image.new("RGBA", (patch_w, patch_h), (0, 0, 0, 0))
            sh_draw = ImageDraw.Draw(sh_layer)
            sh_rgba = hex_to_rgba(layer.shadow_color, layer.shadow_opacity)
            sh_draw.multiline_text(
                (text_x + layer.shadow_offset_x, text_y + layer.shadow_offset_y),
                text,
                font=font,
                fill=sh_rgba,
                spacing=layer.line_spacing,
                align=layer.align,
                stroke_width=stroke_w,
                stroke_fill=sh_rgba,
            )
            if layer.shadow_blur > 0:
                sh_layer = sh_layer.filter(ImageFilter.GaussianBlur(radius=layer.shadow_blur))
            patch = Image.alpha_composite(patch, sh_layer)

        # 3. Main text + stroke
        fg_layer = Image.new("RGBA", (patch_w, patch_h), (0, 0, 0, 0))
        fg_draw = ImageDraw.Draw(fg_layer)
        fill_rgba = hex_to_rgba(layer.color, 255)
        stroke_rgba = hex_to_rgba(layer.stroke_color, 255)
        fg_draw.multiline_text(
            (text_x, text_y),
            text,
            font=font,
            fill=fill_rgba,
            spacing=layer.line_spacing,
            align=layer.align,
            stroke_width=stroke_w,
            stroke_fill=stroke_rgba if stroke_w > 0 else None,
        )
        patch = Image.alpha_composite(patch, fg_layer)

        # 4. Optional rotation
        if abs(layer.rotation) > 0.1:
            patch = patch.rotate(
                -layer.rotation,
                resample=Image.Resampling.BICUBIC,
                expand=True,
            )

        # Center of layer on full canvas
        cx = int(round(layer.x * canvas_w))
        cy = int(round(layer.y * canvas_h))
        paste_x = cx - patch.width // 2
        paste_y = cy - patch.height // 2

        # Tight bounding box of non-transparent content for crisp selection box
        content_bbox = patch.getbbox()
        if content_bbox is None:
            return None
        abs_bbox = (
            paste_x + content_bbox[0],
            paste_y + content_bbox[1],
            paste_x + content_bbox[2],
            paste_y + content_bbox[3],
        )
        return (patch, (paste_x, paste_y, abs_bbox[0], abs_bbox[1], abs_bbox[2], abs_bbox[3]))

    def render(
        self,
        source: Image.Image | None,
        config: ThumbnailConfig,
        layers: List[TextLayer],
    ) -> Tuple[Image.Image, Dict[str, Tuple[int, int, int, int]]]:
        """Renders thumbnail and returns (RGB Image, dict of layer_id -> (x0, y0, x1, y1))."""
        if source is None:
            target = ASPECT_RATIOS.get(config.aspect_ratio) or (1280, 720)
            base = self._create_placeholder(target[0], target[1])
        else:
            base = self._fit_base_image(source, config)

        canvas = self._apply_enhancements(base, config)
        cw, ch = canvas.size
        bboxes: Dict[str, Tuple[int, int, int, int]] = {}

        for layer in layers:
            if not layer.visible:
                continue
            rendered = self._render_text_layer(layer, cw, ch)
            if rendered is None:
                continue
            patch, coords = rendered
            paste_x, paste_y, x0, y0, x1, y1 = coords
            # Alpha-composite patch at (paste_x, paste_y) safely even if partially off-canvas
            layer_canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
            layer_canvas.paste(patch, (paste_x, paste_y), patch)
            canvas = Image.alpha_composite(canvas, layer_canvas)
            bboxes[layer.id] = (x0, y0, x1, y1)

        return canvas.convert("RGB"), bboxes

    @staticmethod
    def _create_placeholder(w: int, h: int) -> Image.Image:
        # Pleasant dark gradient placeholder before a video is loaded
        y = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
        x = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
        r = np.clip(22 + 38 * x + 15 * y, 0, 255).astype(np.uint8)
        g = np.clip(26 + 24 * (1 - x) + 22 * y, 0, 255).astype(np.uint8)
        b = np.clip(44 + 55 * (1 - y) + 20 * x, 0, 255).astype(np.uint8)
        arr = np.stack(
            [
                np.broadcast_to(r, (h, w)),
                np.broadcast_to(g, (h, w)),
                np.broadcast_to(b, (h, w)),
            ],
            axis=-1,
        )
        return Image.fromarray(arr, mode="RGB")

