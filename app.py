from __future__ import annotations

import json
import threading
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox
from typing import Dict, List, Optional, Tuple

import customtkinter as ctk
from PIL import Image, ImageTk

from fonts import FontManager
from models import (
    ASPECT_RATIOS,
    CROP_MODES,
    TEXT_STYLE_PRESETS,
    TextLayer,
    ThumbnailConfig,
    create_default_layers,
)
from renderer import ThumbnailRenderer
from video_processor import VideoProcessor, format_timestamp


class ThumbnailApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("Video Thumbnail Studio - Python")
        self.geometry("1400x860")
        self.minsize(1120, 700)

        # Core engines
        self.font_manager = FontManager()
        self.renderer = ThumbnailRenderer(self.font_manager)
        self.video = VideoProcessor()

        # App state
        self.source_frame: Optional[Image.Image] = None
        self.current_frame_idx: int = 0
        self.config_data = ThumbnailConfig()
        self.layers: List[TextLayer] = create_default_layers()
        self.selected_layer_id: Optional[str] = self.layers[1].id if len(self.layers) > 1 else self.layers[0].id
        self.layer_bboxes: Dict[str, Tuple[int, int, int, int]] = {}

        # Canvas display state
        self._rendered_image: Optional[Image.Image] = None
        self._tk_preview: Optional[ImageTk.PhotoImage] = None
        self._canvas_scale: float = 1.0
        self._canvas_offset_x: int = 0
        self._canvas_offset_y: int = 0

        # Drag state
        self._dragging_layer_id: Optional[str] = None
        self._drag_start_img_xy: Tuple[float, float] = (0.0, 0.0)
        self._drag_orig_layer_xy: Tuple[float, float] = (0.5, 0.5)

        # UI guard flags
        self._syncing_ui: bool = False
        self._render_pending: bool = False
        self._candidate_photos: List[ctk.CTkImage] = []

        self._build_ui()
        self._bind_shortcuts()
        self._refresh_layer_list()
        self._sync_controls_from_selected_layer()
        self._schedule_render()

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ------------------------------------------------------------------ #
    # UI Construction
    # ------------------------------------------------------------------ #
    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=0)
        self.grid_rowconfigure(1, weight=1)

        # Top Toolbar
        toolbar = ctk.CTkFrame(self, height=52, corner_radius=0)
        toolbar.grid(row=0, column=0, columnspan=2, sticky="ew")
        toolbar.grid_propagate(False)

        ctk.CTkButton(
            toolbar, text="📂 Mở Video", width=115, command=self._open_video
        ).pack(side="left", padx=(12, 6), pady=10)

        ctk.CTkButton(
            toolbar, text="🖼️ Mở Ảnh", width=100, fg_color="#3B4252", hover_color="#4C566A", command=self._open_image
        ).pack(side="left", padx=4, pady=10)

        self.btn_auto_frame = ctk.CTkButton(
            toolbar,
            text="✨ Tự chọn Frame đẹp",
            width=165,
            fg_color="#7C3AED",
            hover_color="#6D28D9",
            command=self._auto_pick_best_frames,
        )
        self.btn_auto_frame.pack(side="left", padx=6, pady=10)

        ctk.CTkButton(
            toolbar, text="💾 Lưu Preset", width=105, fg_color="#3B4252", hover_color="#4C566A", command=self._save_preset
        ).pack(side="left", padx=(16, 4), pady=10)

        ctk.CTkButton(
            toolbar, text="📥 Tải Preset", width=105, fg_color="#3B4252", hover_color="#4C566A", command=self._load_preset
        ).pack(side="left", padx=4, pady=10)

        self.status_label = ctk.CTkLabel(
            toolbar, text="Mở video hoặc ảnh để bắt đầu — kéo thả chữ trực tiếp trên khung xem trước", text_color="#9CA3AF"
        )
        self.status_label.pack(side="left", padx=16)

        ctk.CTkButton(
            toolbar,
            text="🚀 Xuất Thumbnail",
            width=150,
            fg_color="#16A34A",
            hover_color="#15803D",
            font=ctk.CTkFont(weight="bold"),
            command=self._export_thumbnail,
        ).pack(side="right", padx=12, pady=10)

        # Left Main Area (Canvas + Timeline + Best Frames)
        left_frame = ctk.CTkFrame(self, fg_color="transparent")
        left_frame.grid(row=1, column=0, sticky="nsew", padx=(10, 5), pady=10)
        left_frame.grid_rowconfigure(0, weight=1)
        left_frame.grid_columnconfigure(0, weight=1)

        # Preview Canvas Container
        canvas_container = ctk.CTkFrame(left_frame, fg_color="#111318", corner_radius=10)
        canvas_container.grid(row=0, column=0, sticky="nsew")
        canvas_container.grid_rowconfigure(0, weight=1)
        canvas_container.grid_columnconfigure(0, weight=1)

        self.canvas = tk.Canvas(
            canvas_container,
            bg="#111318",
            highlightthickness=0,
            cursor="hand2",
        )
        self.canvas.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
        self.canvas.bind("<Configure>", lambda _e: self._redraw_canvas())
        self.canvas.bind("<ButtonPress-1>", self._on_canvas_mouse_down)
        self.canvas.bind("<B1-Motion>", self._on_canvas_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_canvas_mouse_up)

        # Video Timeline Panel
        timeline_frame = ctk.CTkFrame(left_frame, corner_radius=10)
        timeline_frame.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        timeline_frame.grid_columnconfigure(1, weight=1)

        nav_row = ctk.CTkFrame(timeline_frame, fg_color="transparent")
        nav_row.grid(row=0, column=0, columnspan=3, sticky="ew", padx=10, pady=(8, 4))

        for lbl, delta in [("-5s", -5.0), ("-1s", -1.0), ("-1f", "prev"), ("+1f", "next"), ("+1s", 1.0), ("+5s", 5.0)]:
            ctk.CTkButton(
                nav_row,
                text=lbl,
                width=46,
                height=26,
                fg_color="#2B303B",
                hover_color="#3F4756",
                command=lambda d=delta: self._step_frame(d),
            ).pack(side="left", padx=2)

        self.lbl_time = ctk.CTkLabel(nav_row, text="Chưa tải video", text_color="#D1D5DB")
        self.lbl_time.pack(side="right", padx=6)

        self.frame_slider = ctk.CTkSlider(
            timeline_frame,
            from_=0,
            to=100,
            command=self._on_frame_slider_change,
        )
        self.frame_slider.set(0)
        self.frame_slider.configure(state="disabled")
        self.frame_slider.grid(row=1, column=0, columnspan=3, sticky="ew", padx=12, pady=(2, 10))

        # Best Frames Strip (hidden/empty until auto-pick is used)
        self.candidates_frame = ctk.CTkFrame(left_frame, corner_radius=10)
        self.candidates_frame.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        self.candidates_frame.grid_remove()

        # Right Sidebar (Tabbed Inspector)
        right_panel = ctk.CTkFrame(self, width=410, corner_radius=10)
        right_panel.grid(row=1, column=1, sticky="nsew", padx=(5, 10), pady=10)
        right_panel.grid_propagate(False)
        right_panel.grid_rowconfigure(0, weight=1)
        right_panel.grid_columnconfigure(0, weight=1)

        self.tabs = ctk.CTkTabview(right_panel)
        self.tabs.grid(row=0, column=0, sticky="nsew", padx=8, pady=6)
        self.tab_text = self.tabs.add("✏️ Chỉnh Text")
        self.tab_image = self.tabs.add("🖼️ Khung & Ảnh")

        self._build_text_tab()
        self._build_image_tab()

    def _build_text_tab(self) -> None:
        scroll = ctk.CTkScrollableFrame(self.tab_text, fg_color="transparent")
        scroll.pack(fill="both", expand=True)

        # --- Layer Management Section ---
        sec_layers = self._section_header(scroll, "Danh sách lớp Text")
        btn_row = ctk.CTkFrame(sec_layers, fg_color="transparent")
        btn_row.pack(fill="x", pady=(4, 6))

        ctk.CTkButton(btn_row, text="+ Thêm Text", width=92, height=28, command=self._add_layer).pack(side="left", padx=2)
        ctk.CTkButton(btn_row, text="Nhân bản", width=76, height=28, fg_color="#3B4252", command=self._duplicate_layer).pack(side="left", padx=2)
        ctk.CTkButton(btn_row, text="▲", width=30, height=28, fg_color="#3B4252", command=lambda: self._move_layer(-1)).pack(side="left", padx=2)
        ctk.CTkButton(btn_row, text="▼", width=30, height=28, fg_color="#3B4252", command=lambda: self._move_layer(1)).pack(side="left", padx=2)
        ctk.CTkButton(btn_row, text="Xóa", width=52, height=28, fg_color="#B91C1C", hover_color="#991B1B", command=self._delete_layer).pack(side="right", padx=2)

        self.layer_list_frame = ctk.CTkFrame(sec_layers, fg_color="#1A1D24", corner_radius=8)
        self.layer_list_frame.pack(fill="x", pady=(0, 6))

        # --- Style Presets ---
        sec_presets = self._section_header(scroll, "Kiểu chữ nhanh (Presets)")
        preset_grid = ctk.CTkFrame(sec_presets, fg_color="transparent")
        preset_grid.pack(fill="x", pady=(2, 4))
        for i, preset_name in enumerate(TEXT_STYLE_PRESETS.keys()):
            btn = ctk.CTkButton(
                preset_grid,
                text=preset_name,
                height=26,
                fg_color="#2B303B",
                hover_color="#3F4756",
                command=lambda p=preset_name: self._apply_text_preset(p),
            )
            btn.grid(row=i // 2, column=i % 2, sticky="ew", padx=3, pady=3)
        preset_grid.grid_columnconfigure(0, weight=1)
        preset_grid.grid_columnconfigure(1, weight=1)

        # --- Content Section ---
        sec_content = self._section_header(scroll, "Nội dung chữ")
        self.txt_content = ctk.CTkTextbox(sec_content, height=74, wrap="word")
        self.txt_content.pack(fill="x", pady=(2, 6))
        self.txt_content.bind("<KeyRelease>", self._on_text_content_change)

        align_pos_row = ctk.CTkFrame(sec_content, fg_color="transparent")
        align_pos_row.pack(fill="x", pady=(0, 4))
        ctk.CTkButton(align_pos_row, text="Căn giữa ngang", height=26, fg_color="#2B303B", command=self._center_layer_x).pack(side="left", expand=True, fill="x", padx=(0, 3))
        ctk.CTkButton(align_pos_row, text="Căn giữa dọc", height=26, fg_color="#2B303B", command=self._center_layer_y).pack(side="left", expand=True, fill="x", padx=(3, 0))

        # --- Typography Section ---
        sec_typo = self._section_header(scroll, "Font & Định dạng")

        font_row = ctk.CTkFrame(sec_typo, fg_color="transparent")
        font_row.pack(fill="x", pady=3)
        ctk.CTkLabel(font_row, text="Font:", width=56, anchor="w").pack(side="left")
        self.opt_font = ctk.CTkOptionMenu(
            font_row,
            values=self.font_manager.list_families(),
            command=lambda val: self._update_layer("font_name", val),
        )
        self.opt_font.pack(side="left", fill="x", expand=True)

        self.sld_size, self.lbl_size = self._add_slider(
            sec_typo, "Cỡ chữ", 16, 220, lambda v: self._update_layer("font_size", int(round(v)))
        )

        style_flags = ctk.CTkFrame(sec_typo, fg_color="transparent")
        style_flags.pack(fill="x", pady=4)
        self.var_bold = tk.BooleanVar(value=True)
        self.var_italic = tk.BooleanVar(value=False)
        self.var_upper = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(style_flags, text="Đậm (B)", variable=self.var_bold, width=80, command=lambda: self._update_layer("bold", self.var_bold.get())).pack(side="left", padx=(0, 8))
        ctk.CTkCheckBox(style_flags, text="Nghiêng", variable=self.var_italic, width=80, command=lambda: self._update_layer("italic", self.var_italic.get())).pack(side="left", padx=(0, 8))
        ctk.CTkCheckBox(style_flags, text="IN HOA", variable=self.var_upper, width=80, command=lambda: self._update_layer("uppercase", self.var_upper.get())).pack(side="left")

        align_row = ctk.CTkFrame(sec_typo, fg_color="transparent")
        align_row.pack(fill="x", pady=4)
        ctk.CTkLabel(align_row, text="Căn lề:", width=56, anchor="w").pack(side="left")
        self.seg_align = ctk.CTkSegmentedButton(
            align_row,
            values=["left", "center", "right"],
            command=lambda v: self._update_layer("align", v),
        )
        self.seg_align.pack(side="left", fill="x", expand=True)

        self.btn_text_color = self._add_color_row(sec_typo, "Màu chữ", lambda c: self._update_layer("color", c))

        self.sld_rotation, self.lbl_rotation = self._add_slider(
            sec_typo, "Xoay (°)", -35, 35, lambda v: self._update_layer("rotation", round(v, 1))
        )
        self.sld_spacing, self.lbl_spacing = self._add_slider(
            sec_typo, "Giãn dòng", -10, 60, lambda v: self._update_layer("line_spacing", int(round(v)))
        )

        # --- Stroke Section ---
        sec_stroke = self._section_header(scroll, "Viền chữ (Stroke)")
        self.sld_stroke, self.lbl_stroke = self._add_slider(
            sec_stroke, "Độ dày viền", 0, 24, lambda v: self._update_layer("stroke_width", int(round(v)))
        )
        self.btn_stroke_color = self._add_color_row(sec_stroke, "Màu viền", lambda c: self._update_layer("stroke_color", c))

        # --- Shadow Section ---
        sec_shadow = self._section_header(scroll, "Đổ bóng (Shadow)")
        self.var_shadow = tk.BooleanVar(value=True)
        ctk.CTkSwitch(
            sec_shadow, text="Bật đổ bóng", variable=self.var_shadow, command=lambda: self._update_layer("shadow_enabled", self.var_shadow.get())
        ).pack(anchor="w", pady=(2, 4))
        self.btn_shadow_color = self._add_color_row(sec_shadow, "Màu bóng", lambda c: self._update_layer("shadow_color", c))
        self.sld_sh_x, self.lbl_sh_x = self._add_slider(sec_shadow, "Lệch ngang", -30, 30, lambda v: self._update_layer("shadow_offset_x", int(round(v))))
        self.sld_sh_y, self.lbl_sh_y = self._add_slider(sec_shadow, "Lệch dọc", -30, 30, lambda v: self._update_layer("shadow_offset_y", int(round(v))))
        self.sld_sh_blur, self.lbl_sh_blur = self._add_slider(sec_shadow, "Độ mờ bóng", 0, 25, lambda v: self._update_layer("shadow_blur", int(round(v))))
        self.sld_sh_opacity, self.lbl_sh_opacity = self._add_slider(sec_shadow, "Độ đậm", 0, 255, lambda v: self._update_layer("shadow_opacity", int(round(v))))

        # --- Background Box Section ---
        sec_bg = self._section_header(scroll, "Khung nền chữ (Box / Badge)")
        self.var_bg = tk.BooleanVar(value=False)
        ctk.CTkSwitch(
            sec_bg, text="Bật khung nền", variable=self.var_bg, command=lambda: self._update_layer("bg_enabled", self.var_bg.get())
        ).pack(anchor="w", pady=(2, 4))
        self.btn_bg_color = self._add_color_row(sec_bg, "Màu nền", lambda c: self._update_layer("bg_color", c))
        self.sld_bg_opacity, self.lbl_bg_opacity = self._add_slider(sec_bg, "Độ đục nền", 0, 255, lambda v: self._update_layer("bg_opacity", int(round(v))))
        self.sld_bg_padx, self.lbl_bg_padx = self._add_slider(sec_bg, "Đệm ngang", 0, 80, lambda v: self._update_layer("bg_padding_x", int(round(v))))
        self.sld_bg_pady, self.lbl_bg_pady = self._add_slider(sec_bg, "Đệm dọc", 0, 60, lambda v: self._update_layer("bg_padding_y", int(round(v))))
        self.sld_bg_radius, self.lbl_bg_radius = self._add_slider(sec_bg, "Bo góc", 0, 60, lambda v: self._update_layer("bg_radius", int(round(v))))

    def _build_image_tab(self) -> None:
        scroll = ctk.CTkScrollableFrame(self.tab_image, fg_color="transparent")
        scroll.pack(fill="both", expand=True)

        sec_ratio = self._section_header(scroll, "Kích thước & Tỷ lệ đầu ra")
        ctk.CTkLabel(sec_ratio, text="Tỷ lệ khung hình:", anchor="w").pack(fill="x", pady=(2, 2))
        self.opt_ratio = ctk.CTkOptionMenu(
            sec_ratio,
            values=list(ASPECT_RATIOS.keys()),
            command=lambda v: self._update_config("aspect_ratio", v),
        )
        self.opt_ratio.set(self.config_data.aspect_ratio)
        self.opt_ratio.pack(fill="x", pady=(0, 8))

        ctk.CTkLabel(sec_ratio, text="Chế độ ghép khung:", anchor="w").pack(fill="x", pady=(2, 2))
        self.opt_crop = ctk.CTkOptionMenu(
            sec_ratio,
            values=CROP_MODES,
            command=lambda v: self._update_config("crop_mode", v),
        )
        self.opt_crop.set(self.config_data.crop_mode)
        self.opt_crop.pack(fill="x", pady=(0, 6))

        sec_color = self._section_header(scroll, "Chỉnh màu & Hiệu ứng nền")
        self.sld_bright, self.lbl_bright = self._add_slider(sec_color, "Độ sáng", 0.5, 1.6, lambda v: self._update_config("brightness", round(v, 2)), fmt="{:.2f}")
        self.sld_contrast, self.lbl_contrast = self._add_slider(sec_color, "Tương phản", 0.5, 1.8, lambda v: self._update_config("contrast", round(v, 2)), fmt="{:.2f}")
        self.sld_sat, self.lbl_sat = self._add_slider(sec_color, "Độ bão hòa", 0.0, 2.0, lambda v: self._update_config("saturation", round(v, 2)), fmt="{:.2f}")
        self.sld_vignette, self.lbl_vignette = self._add_slider(sec_color, "Tối viền (Vignette)", 0.0, 1.0, lambda v: self._update_config("vignette", round(v, 2)), fmt="{:.2f}")
        self.sld_grad, self.lbl_grad = self._add_slider(sec_color, "Phủ tối đáy ảnh", 0.0, 1.0, lambda v: self._update_config("bottom_gradient", round(v, 2)), fmt="{:.2f}")

        ctk.CTkButton(
            sec_color,
            text="↺ Đặt lại chỉnh ảnh",
            fg_color="#3B4252",
            hover_color="#4C566A",
            command=self._reset_image_adjustments,
        ).pack(fill="x", pady=(10, 4))

        self._sync_image_controls()

    # ------------------------------------------------------------------ #
    # UI Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _section_header(parent, title: str) -> ctk.CTkFrame:
        frame = ctk.CTkFrame(parent, fg_color="#20242D", corner_radius=8)
        frame.pack(fill="x", pady=5)
        inner = ctk.CTkFrame(frame, fg_color="transparent")
        inner.pack(fill="x", padx=10, pady=8)
        ctk.CTkLabel(inner, text=title, font=ctk.CTkFont(size=13, weight="bold"), anchor="w").pack(fill="x", pady=(0, 4))
        return inner

    def _add_slider(self, parent, label: str, lo: float, hi: float, on_change, fmt: str = "{:.0f}"):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=2)
        lbl_name = ctk.CTkLabel(row, text=label, width=105, anchor="w")
        lbl_name.pack(side="left")
        lbl_val = ctk.CTkLabel(row, text="0", width=44, anchor="e", text_color="#93C5FD")
        lbl_val.pack(side="right")

        def _cb(val: float) -> None:
            lbl_val.configure(text=fmt.format(val))
            if not self._syncing_ui:
                on_change(val)

        sld = ctk.CTkSlider(row, from_=lo, to=hi, command=_cb)
        sld.pack(side="left", fill="x", expand=True, padx=6)
        return sld, lbl_val

    def _add_color_row(self, parent, label: str, on_pick):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=3)
        ctk.CTkLabel(row, text=label, width=105, anchor="w").pack(side="left")
        btn = ctk.CTkButton(row, text="#FFFFFF", height=26, fg_color="#FFFFFF", text_color="#000000")

        def _pick() -> None:
            current = btn.cget("text")
            res = colorchooser.askcolor(color=current if current.startswith("#") else "#FFFFFF", title=f"Chọn {label}")
            if res and res[1]:
                hex_c = res[1].upper()
                self._style_color_button(btn, hex_c)
                on_pick(hex_c)

        btn.configure(command=_pick)
        btn.pack(side="left", fill="x", expand=True, padx=(6, 0))
        return btn

    @staticmethod
    def _style_color_button(btn: ctk.CTkButton, hex_color: str) -> None:
        h = hex_color.lstrip("#")
        text_col = "#000000"
        if len(h) == 6:
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            luminance = 0.299 * r + 0.587 * g + 0.114 * b
            text_col = "#000000" if luminance > 140 else "#FFFFFF"
        btn.configure(text=hex_color.upper(), fg_color=hex_color, hover_color=hex_color, text_color=text_col)

    # ------------------------------------------------------------------ #
    # Shortcuts & Closing
    # ------------------------------------------------------------------ #
    def _bind_shortcuts(self) -> None:
        self.bind("<Control-o>", lambda _e: self._open_video())
        self.bind("<Control-s>", lambda _e: self._export_thumbnail())
        self.bind("<Up>", lambda e: self._nudge_selected(e, 0.0, -0.01))
        self.bind("<Down>", lambda e: self._nudge_selected(e, 0.0, 0.01))
        self.bind("<Left>", lambda e: self._nudge_selected(e, -0.01, 0.0))
        self.bind("<Right>", lambda e: self._nudge_selected(e, 0.01, 0.0))

    def _nudge_selected(self, event, dx: float, dy: float) -> None:
        # Don't hijack arrow keys while typing inside Textbox
        if isinstance(event.widget, (tk.Text, tk.Entry)):
            return
        layer = self._get_selected_layer()
        if not layer:
            return
        layer.x = max(0.0, min(1.0, layer.x + dx))
        layer.y = max(0.0, min(1.0, layer.y + dy))
        self._schedule_render()

    def _on_close(self) -> None:
        self.video.close()
        self.destroy()

    # ------------------------------------------------------------------ #
    # Video & Image Loading / Navigation
    # ------------------------------------------------------------------ #
    def _open_video(self) -> None:
        path = filedialog.askopenfilename(
            title="Chọn file video",
            filetypes=[
                ("Video files", "*.mp4 *.mov *.mkv *.avi *.webm *.m4v *.wmv"),
                ("All files", "*.*"),
            ],
        )
        if not path:
            return
        try:
            info = self.video.open(path)
        except Exception as exc:
            messagebox.showerror("Lỗi mở video", str(exc))
            return

        self.current_frame_idx = min(int(info.frame_count * 0.1), max(0, info.frame_count - 1))
        self.frame_slider.configure(state="normal", from_=0, to=max(1, info.frame_count - 1))
        self.frame_slider.set(self.current_frame_idx)
        self.candidates_frame.grid_remove()

        self._load_frame(self.current_frame_idx)
        self.status_label.configure(
            text=f"Đã mở: {Path(path).name} ({info.width}x{info.height}, {info.fps:.1f} fps)"
        )

    def _open_image(self) -> None:
        path = filedialog.askopenfilename(
            title="Chọn ảnh nền",
            filetypes=[("Image files", "*.png *.jpg *.jpeg *.webp *.bmp"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            img = Image.open(path).convert("RGB")
        except Exception as exc:
            messagebox.showerror("Lỗi mở ảnh", str(exc))
            return

        self.video.close()
        self.source_frame = img
        self.frame_slider.configure(state="disabled")
        self.lbl_time.configure(text=f"Ảnh tĩnh ({img.width}x{img.height})")
        self.candidates_frame.grid_remove()
        self.status_label.configure(text=f"Đã mở ảnh: {Path(path).name}")
        self._schedule_render()

    def _load_frame(self, idx: int) -> None:
        if self.video.info is None:
            return
        frame = self.video.get_frame(idx)
        if frame is None:
            return
        self.current_frame_idx = idx
        self.source_frame = frame
        cur_sec = idx / self.video.info.fps if self.video.info.fps > 0 else 0.0
        self.lbl_time.configure(
            text=f"{format_timestamp(cur_sec)} / {format_timestamp(self.video.info.duration_sec)}  |  Frame {idx}/{self.video.info.frame_count - 1}"
        )
        self._schedule_render()

    def _on_frame_slider_change(self, val: float) -> None:
        if self.video.info is None:
            return
        idx = int(round(val))
        if idx != self.current_frame_idx:
            self._load_frame(idx)

    def _step_frame(self, delta) -> None:
        if self.video.info is None:
            return
        if delta == "prev":
            new_idx = self.current_frame_idx - 1
        elif delta == "next":
            new_idx = self.current_frame_idx + 1
        else:
            new_idx = self.current_frame_idx + int(round(float(delta) * self.video.info.fps))
        new_idx = max(0, min(self.video.info.frame_count - 1, new_idx))
        self.frame_slider.set(new_idx)
        self._load_frame(new_idx)

    def _auto_pick_best_frames(self) -> None:
        if self.video.info is None:
            messagebox.showinfo("Thông báo", "Vui lòng mở một file video trước khi tự động chọn frame đẹp.")
            return

        self.btn_auto_frame.configure(state="disabled", text="⏳ Đang phân tích...")
        self.status_label.configure(text="Đang phân tích độ nét, ánh sáng và màu sắc các khung hình...")

        def _worker() -> None:
            try:
                candidates = self.video.find_best_frames(num_samples=28, top_k=5)
            except Exception as exc:
                self.after(0, lambda: self._on_auto_pick_error(str(exc)))
                return
            self.after(0, lambda: self._on_auto_pick_done(candidates))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_auto_pick_error(self, err: str) -> None:
        self.btn_auto_frame.configure(state="normal", text="✨ Tự chọn Frame đẹp")
        messagebox.showerror("Lỗi phân tích video", err)

    def _on_auto_pick_done(self, candidates: List[Tuple[int, float, Image.Image]]) -> None:
        self.btn_auto_frame.configure(state="normal", text="✨ Tự chọn Frame đẹp")
        if not candidates:
            self.status_label.configure(text="Không tìm thấy khung hình phù hợp.")
            return

        # Select the #1 best frame immediately
        best_idx, _, _ = candidates[0]
        self.frame_slider.set(best_idx)
        self._load_frame(best_idx)
        self.status_label.configure(text=f"Đã chọn Frame #{best_idx} đẹp nhất! Click các ảnh bên dưới để đổi nhanh.")

        # Populate candidate strip
        for child in self.candidates_frame.winfo_children():
            child.destroy()
        self._candidate_photos.clear()

        header = ctk.CTkLabel(
            self.candidates_frame, text="Top 5 khung hình đề xuất (click để chọn):", font=ctk.CTkFont(size=12, weight="bold")
        )
        header.pack(anchor="w", padx=10, pady=(6, 2))

        strip = ctk.CTkFrame(self.candidates_frame, fg_color="transparent")
        strip.pack(fill="x", padx=8, pady=(0, 8))

        fps = self.video.info.fps if self.video.info else 30.0
        for rank, (f_idx, score, pil_img) in enumerate(candidates, start=1):
            thumb = pil_img.copy()
            thumb.thumbnail((130, 74), Image.Resampling.LANCZOS)
            ctk_img = ctk.CTkImage(light_image=thumb, dark_image=thumb, size=thumb.size)
            self._candidate_photos.append(ctk_img)

            ts = format_timestamp(f_idx / fps if fps > 0 else 0.0)
            btn = ctk.CTkButton(
                strip,
                image=ctk_img,
                text=f"#{rank} • {ts}",
                compound="top",
                width=140,
                height=96,
                fg_color="#232732",
                hover_color="#3B82F6",
                command=lambda idx=f_idx: self._select_candidate(idx),
            )
            btn.pack(side="left", padx=4)

        self.candidates_frame.grid()

    def _select_candidate(self, frame_idx: int) -> None:
        self.frame_slider.set(frame_idx)
        self._load_frame(frame_idx)

    # ------------------------------------------------------------------ #
    # Layer Management
    # ------------------------------------------------------------------ #
    def _get_selected_layer(self) -> Optional[TextLayer]:
        for layer in self.layers:
            if layer.id == self.selected_layer_id:
                return layer
        return None

    def _refresh_layer_list(self) -> None:
        for child in self.layer_list_frame.winfo_children():
            child.destroy()

        for layer in self.layers:
            is_sel = layer.id == self.selected_layer_id
            row = ctk.CTkFrame(
                self.layer_list_frame,
                fg_color="#2563EB" if is_sel else "transparent",
                corner_radius=6,
            )
            row.pack(fill="x", padx=4, pady=2)

            vis_var = tk.BooleanVar(value=layer.visible)
            chk = ctk.CTkCheckBox(
                row,
                text="",
                variable=vis_var,
                width=22,
                checkbox_width=18,
                checkbox_height=18,
                command=lambda l=layer, v=vis_var: self._toggle_layer_visible(l, v.get()),
            )
            chk.pack(side="left", padx=(6, 2), pady=4)

            preview_txt = (layer.text.replace("\n", " ")[:24] + "…") if len(layer.text) > 24 else layer.text.replace("\n", " ")
            label_text = f"{layer.name}: {preview_txt}"
            btn = ctk.CTkButton(
                row,
                text=label_text,
                anchor="w",
                height=28,
                fg_color="transparent",
                hover_color="#1D4ED8" if is_sel else "#2B303B",
                command=lambda lid=layer.id: self._select_layer(lid),
            )
            btn.pack(side="left", fill="x", expand=True, padx=(0, 4), pady=2)

    def _select_layer(self, layer_id: str) -> None:
        self.selected_layer_id = layer_id
        self._refresh_layer_list()
        self._sync_controls_from_selected_layer()
        self._redraw_canvas()

    def _toggle_layer_visible(self, layer: TextLayer, visible: bool) -> None:
        layer.visible = visible
        self._schedule_render()

    def _add_layer(self) -> None:
        new_layer = TextLayer(
            name=f"Text {len(self.layers) + 1}",
            text="NỘI DUNG MỚI",
            x=0.5,
            y=0.5,
            font_size=64,
            color="#FFFFFF",
            stroke_width=5,
            stroke_color="#000000",
        )
        self.layers.append(new_layer)
        self.selected_layer_id = new_layer.id
        self._refresh_layer_list()
        self._sync_controls_from_selected_layer()
        self._schedule_render()

    def _duplicate_layer(self) -> None:
        src = self._get_selected_layer()
        if not src:
            return
        data = src.to_dict()
        data.pop("id", None)
        data["name"] = f"{src.name} (copy)"
        data["x"] = min(0.95, src.x + 0.03)
        data["y"] = min(0.95, src.y + 0.05)
        dup = TextLayer.from_dict(data)
        self.layers.append(dup)
        self.selected_layer_id = dup.id
        self._refresh_layer_list()
        self._sync_controls_from_selected_layer()
        self._schedule_render()

    def _delete_layer(self) -> None:
        if len(self.layers) <= 1:
            messagebox.showinfo("Thông báo", "Cần giữ lại ít nhất 1 lớp Text (bạn có thể tắt dấu tick để ẩn).")
            return
        idx = next((i for i, l in enumerate(self.layers) if l.id == self.selected_layer_id), None)
        if idx is None:
            return
        self.layers.pop(idx)
        self.selected_layer_id = self.layers[max(0, idx - 1)].id
        self._refresh_layer_list()
        self._sync_controls_from_selected_layer()
        self._schedule_render()

    def _move_layer(self, direction: int) -> None:
        idx = next((i for i, l in enumerate(self.layers) if l.id == self.selected_layer_id), None)
        if idx is None:
            return
        new_idx = idx + direction
        if 0 <= new_idx < len(self.layers):
            self.layers[idx], self.layers[new_idx] = self.layers[new_idx], self.layers[idx]
            self._refresh_layer_list()
            self._schedule_render()

    def _apply_text_preset(self, preset_name: str) -> None:
        layer = self._get_selected_layer()
        if not layer:
            return
        preset = TEXT_STYLE_PRESETS.get(preset_name, {})
        for k, v in preset.items():
            if hasattr(layer, k):
                setattr(layer, k, v)
        self._sync_controls_from_selected_layer()
        self._schedule_render()

    def _center_layer_x(self) -> None:
        layer = self._get_selected_layer()
        if layer:
            layer.x = 0.5
            self._schedule_render()

    def _center_layer_y(self) -> None:
        layer = self._get_selected_layer()
        if layer:
            layer.y = 0.5
            self._schedule_render()

    # ------------------------------------------------------------------ #
    # Property Sync & Updates
    # ------------------------------------------------------------------ #
    def _sync_controls_from_selected_layer(self) -> None:
        layer = self._get_selected_layer()
        if not layer:
            return
        self._syncing_ui = True
        try:
            self.txt_content.delete("1.0", "end")
            self.txt_content.insert("1.0", layer.text)

            families = self.font_manager.list_families()
            self.opt_font.set(layer.font_name if layer.font_name in families else families[0])

            self.sld_size.set(layer.font_size)
            self.lbl_size.configure(text=str(layer.font_size))

            self.var_bold.set(layer.bold)
            self.var_italic.set(layer.italic)
            self.var_upper.set(layer.uppercase)
            self.seg_align.set(layer.align)

            self._style_color_button(self.btn_text_color, layer.color)

            self.sld_rotation.set(layer.rotation)
            self.lbl_rotation.configure(text=f"{layer.rotation:.0f}")

            self.sld_spacing.set(layer.line_spacing)
            self.lbl_spacing.configure(text=str(layer.line_spacing))

            self.sld_stroke.set(layer.stroke_width)
            self.lbl_stroke.configure(text=str(layer.stroke_width))
            self._style_color_button(self.btn_stroke_color, layer.stroke_color)

            self.var_shadow.set(layer.shadow_enabled)
            self._style_color_button(self.btn_shadow_color, layer.shadow_color)
            self.sld_sh_x.set(layer.shadow_offset_x)
            self.lbl_sh_x.configure(text=str(layer.shadow_offset_x))
            self.sld_sh_y.set(layer.shadow_offset_y)
            self.lbl_sh_y.configure(text=str(layer.shadow_offset_y))
            self.sld_sh_blur.set(layer.shadow_blur)
            self.lbl_sh_blur.configure(text=str(layer.shadow_blur))
            self.sld_sh_opacity.set(layer.shadow_opacity)
            self.lbl_sh_opacity.configure(text=str(layer.shadow_opacity))

            self.var_bg.set(layer.bg_enabled)
            self._style_color_button(self.btn_bg_color, layer.bg_color)
            self.sld_bg_opacity.set(layer.bg_opacity)
            self.lbl_bg_opacity.configure(text=str(layer.bg_opacity))
            self.sld_bg_padx.set(layer.bg_padding_x)
            self.lbl_bg_padx.configure(text=str(layer.bg_padding_x))
            self.sld_bg_pady.set(layer.bg_padding_y)
            self.lbl_bg_pady.configure(text=str(layer.bg_padding_y))
            self.sld_bg_radius.set(layer.bg_radius)
            self.lbl_bg_radius.configure(text=str(layer.bg_radius))
        finally:
            self._syncing_ui = False

    def _sync_image_controls(self) -> None:
        self._syncing_ui = True
        try:
            self.opt_ratio.set(self.config_data.aspect_ratio)
            self.opt_crop.set(self.config_data.crop_mode)
            self.sld_bright.set(self.config_data.brightness)
            self.lbl_bright.configure(text=f"{self.config_data.brightness:.2f}")
            self.sld_contrast.set(self.config_data.contrast)
            self.lbl_contrast.configure(text=f"{self.config_data.contrast:.2f}")
            self.sld_sat.set(self.config_data.saturation)
            self.lbl_sat.configure(text=f"{self.config_data.saturation:.2f}")
            self.sld_vignette.set(self.config_data.vignette)
            self.lbl_vignette.configure(text=f"{self.config_data.vignette:.2f}")
            self.sld_grad.set(self.config_data.bottom_gradient)
            self.lbl_grad.configure(text=f"{self.config_data.bottom_gradient:.2f}")
        finally:
            self._syncing_ui = False

    def _on_text_content_change(self, _event=None) -> None:
        if self._syncing_ui:
            return
        layer = self._get_selected_layer()
        if not layer:
            return
        layer.text = self.txt_content.get("1.0", "end-1c")
        self._refresh_layer_list()
        self._schedule_render()

    def _update_layer(self, field_name: str, value) -> None:
        layer = self._get_selected_layer()
        if not layer:
            return
        setattr(layer, field_name, value)
        self._schedule_render()

    def _update_config(self, field_name: str, value) -> None:
        setattr(self.config_data, field_name, value)
        self._schedule_render()

    def _reset_image_adjustments(self) -> None:
        self.config_data.brightness = 1.0
        self.config_data.contrast = 1.0
        self.config_data.saturation = 1.0
        self.config_data.vignette = 0.0
        self.config_data.bottom_gradient = 0.0
        self._sync_image_controls()
        self._schedule_render()

    # ------------------------------------------------------------------ #
    # Rendering & Interactive Canvas Drag-and-Drop
    # ------------------------------------------------------------------ #
    def _schedule_render(self) -> None:
        if not self._render_pending:
            self._render_pending = True
            self.after(12, self._perform_render)

    def _perform_render(self) -> None:
        self._render_pending = False
        self._rendered_image, self.layer_bboxes = self.renderer.render(
            self.source_frame, self.config_data, self.layers
        )
        self._redraw_canvas()

    def _redraw_canvas(self) -> None:
        if self._rendered_image is None:
            return
        cw = self.canvas.winfo_width()
        ch = self.canvas.winfo_height()
        if cw < 20 or ch < 20:
            return

        img_w, img_h = self._rendered_image.size
        scale = min((cw - 16) / img_w, (ch - 16) / img_h)
        disp_w = max(1, int(round(img_w * scale)))
        disp_h = max(1, int(round(img_h * scale)))

        self._canvas_scale = scale
        self._canvas_offset_x = (cw - disp_w) // 2
        self._canvas_offset_y = (ch - disp_h) // 2

        preview = self._rendered_image.resize((disp_w, disp_h), Image.Resampling.BILINEAR)
        self._tk_preview = ImageTk.PhotoImage(preview)

        self.canvas.delete("all")
        self.canvas.create_image(
            self._canvas_offset_x,
            self._canvas_offset_y,
            anchor="nw",
            image=self._tk_preview,
        )

        # Draw selection bounding box around active text layer
        if self.selected_layer_id and self.selected_layer_id in self.layer_bboxes:
            x0, y0, x1, y1 = self.layer_bboxes[self.selected_layer_id]
            sx0 = self._canvas_offset_x + x0 * scale
            sy0 = self._canvas_offset_y + y0 * scale
            sx1 = self._canvas_offset_x + x1 * scale
            sy1 = self._canvas_offset_y + y1 * scale
            self.canvas.create_rectangle(
                sx0 - 4,
                sy0 - 4,
                sx1 + 4,
                sy1 + 4,
                outline="#38BDF8",
                width=2,
                dash=(6, 4),
            )
            # Corner handles
            for hx, hy in [(sx0 - 4, sy0 - 4), (sx1 + 4, sy0 - 4), (sx0 - 4, sy1 + 4), (sx1 + 4, sy1 + 4)]:
                self.canvas.create_oval(hx - 4, hy - 4, hx + 4, hy + 4, fill="#38BDF8", outline="#0F172A")

    def _canvas_to_image_coords(self, cx: int, cy: int) -> Tuple[float, float]:
        scale = max(self._canvas_scale, 1e-6)
        ix = (cx - self._canvas_offset_x) / scale
        iy = (cy - self._canvas_offset_y) / scale
        return ix, iy

    def _on_canvas_mouse_down(self, event) -> None:
        if self._rendered_image is None:
            return
        ix, iy = self._canvas_to_image_coords(event.x, event.y)

        # Hit-test topmost visible layer first
        hit_layer: Optional[TextLayer] = None
        for layer in reversed(self.layers):
            if not layer.visible or layer.id not in self.layer_bboxes:
                continue
            x0, y0, x1, y1 = self.layer_bboxes[layer.id]
            if (x0 - 12) <= ix <= (x1 + 12) and (y0 - 12) <= iy <= (y1 + 12):
                hit_layer = layer
                break

        if hit_layer is not None:
            if hit_layer.id != self.selected_layer_id:
                self._select_layer(hit_layer.id)
            self._dragging_layer_id = hit_layer.id
            self._drag_start_img_xy = (ix, iy)
            self._drag_orig_layer_xy = (hit_layer.x, hit_layer.y)
            self.canvas.configure(cursor="fleur")
        else:
            self._dragging_layer_id = None

    def _on_canvas_mouse_drag(self, event) -> None:
        if not self._dragging_layer_id or self._rendered_image is None:
            return
        layer = self._get_selected_layer()
        if not layer or layer.id != self._dragging_layer_id:
            return

        ix, iy = self._canvas_to_image_coords(event.x, event.y)
        img_w, img_h = self._rendered_image.size
        dx_norm = (ix - self._drag_start_img_xy[0]) / max(img_w, 1)
        dy_norm = (iy - self._drag_start_img_xy[1]) / max(img_h, 1)

        layer.x = max(0.0, min(1.0, self._drag_orig_layer_xy[0] + dx_norm))
        layer.y = max(0.0, min(1.0, self._drag_orig_layer_xy[1] + dy_norm))
        self._schedule_render()

    def _on_canvas_mouse_up(self, _event) -> None:
        self._dragging_layer_id = None
        self.canvas.configure(cursor="hand2")

    # ------------------------------------------------------------------ #
    # Preset Save/Load & Thumbnail Export
    # ------------------------------------------------------------------ #
    def _save_preset(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Lưu Preset Thumbnail",
            defaultextension=".json",
            filetypes=[("JSON Preset", "*.json")],
        )
        if not path:
            return
        payload = {
            "config": self.config_data.to_dict(),
            "layers": [l.to_dict() for l in self.layers],
        }
        try:
            Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            self.status_label.configure(text=f"Đã lưu preset: {Path(path).name}")
        except Exception as exc:
            messagebox.showerror("Lỗi lưu preset", str(exc))

    def _load_preset(self) -> None:
        path = filedialog.askopenfilename(
            title="Tải Preset Thumbnail",
            filetypes=[("JSON Preset", "*.json")],
        )
        if not path:
            return
        try:
            payload = json.loads(Path(path).read_text(encoding="utf-8"))
            if "config" in payload:
                self.config_data = ThumbnailConfig.from_dict(payload["config"])
            if "layers" in payload and payload["layers"]:
                self.layers = [TextLayer.from_dict(item) for item in payload["layers"]]
                self.selected_layer_id = self.layers[0].id
        except Exception as exc:
            messagebox.showerror("Lỗi tải preset", str(exc))
            return

        self._sync_image_controls()
        self._refresh_layer_list()
        self._sync_controls_from_selected_layer()
        self._schedule_render()
        self.status_label.configure(text=f"Đã tải preset: {Path(path).name}")

    def _export_thumbnail(self) -> None:
        final_img, _ = self.renderer.render(self.source_frame, self.config_data, self.layers)
        default_name = "thumbnail.png"
        if self.video.info is not None:
            default_name = f"{Path(self.video.info.path).stem}_thumb.png"

        path = filedialog.asksaveasfilename(
            title="Xuất ảnh Thumbnail",
            initialfile=default_name,
            defaultextension=".png",
            filetypes=[
                ("PNG Image (Chất lượng cao)", "*.png"),
                ("JPEG Image (Nhẹ, YouTube)", "*.jpg *.jpeg"),
                ("WebP Image", "*.webp"),
            ],
        )
        if not path:
            return
        try:
            ext = Path(path).suffix.lower()
            if ext in {".jpg", ".jpeg"}:
                final_img.convert("RGB").save(path, format="JPEG", quality=95, subsampling=0)
            elif ext == ".webp":
                final_img.convert("RGB").save(path, format="WEBP", quality=95)
            else:
                final_img.save(path, format="PNG")
            self.status_label.configure(text=f"Đã xuất thumbnail: {path} ({final_img.width}x{final_img.height})")
            messagebox.showinfo("Thành công", f"Đã lưu ảnh thumbnail tại:\n{path}\nKích thước: {final_img.width}x{final_img.height}")
        except Exception as exc:
            messagebox.showerror("Lỗi xuất ảnh", str(exc))

