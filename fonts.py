from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Dict, List, Tuple

from PIL import ImageFont

# Well-known Windows fonts with reliable Vietnamese diacritics support
PREFERRED_FONTS = [
    "Arial",
    "Segoe UI",
    "Tahoma",
    "Verdana",
    "Calibri",
    "Cambria",
    "Times New Roman",
    "Trebuchet MS",
    "Georgia",
    "Impact",
    "Bahnschrift",
    "Consolas",
]

# Explicit filename hints for standard Windows fonts (regular, bold, italic, bold_italic)
WINDOWS_FONT_MAP: Dict[str, Dict[str, str]] = {
    "Arial": {
        "regular": "arial.ttf",
        "bold": "arialbd.ttf",
        "italic": "ariali.ttf",
        "bold_italic": "arialbi.ttf",
    },
    "Arial Black": {
        "regular": "ariblk.ttf",
        "bold": "ariblk.ttf",
        "italic": "ariblk.ttf",
        "bold_italic": "ariblk.ttf",
    },
    "Segoe UI": {
        "regular": "segoeui.ttf",
        "bold": "segoeuib.ttf",
        "italic": "segoeuii.ttf",
        "bold_italic": "segoeuiz.ttf",
    },
    "Tahoma": {
        "regular": "tahoma.ttf",
        "bold": "tahomabd.ttf",
        "italic": "tahoma.ttf",
        "bold_italic": "tahomabd.ttf",
    },
    "Verdana": {
        "regular": "verdana.ttf",
        "bold": "verdanab.ttf",
        "italic": "verdanai.ttf",
        "bold_italic": "verdanaz.ttf",
    },
    "Calibri": {
        "regular": "calibri.ttf",
        "bold": "calibrib.ttf",
        "italic": "calibrii.ttf",
        "bold_italic": "calibriz.ttf",
    },
    "Times New Roman": {
        "regular": "times.ttf",
        "bold": "timesbd.ttf",
        "italic": "timesi.ttf",
        "bold_italic": "timesbi.ttf",
    },
    "Trebuchet MS": {
        "regular": "trebuc.ttf",
        "bold": "trebucbd.ttf",
        "italic": "trebucit.ttf",
        "bold_italic": "trebucbi.ttf",
    },
    "Georgia": {
        "regular": "georgia.ttf",
        "bold": "georgiab.ttf",
        "italic": "georgiai.ttf",
        "bold_italic": "georgiaz.ttf",
    },
    "Impact": {
        "regular": "impact.ttf",
        "bold": "impact.ttf",
        "italic": "impact.ttf",
        "bold_italic": "impact.ttf",
    },
    "Bahnschrift": {
        "regular": "bahnschrift.ttf",
        "bold": "bahnschrift.ttf",
        "italic": "bahnschrift.ttf",
        "bold_italic": "bahnschrift.ttf",
    },
    "Consolas": {
        "regular": "consola.ttf",
        "bold": "consolab.ttf",
        "italic": "consolai.ttf",
        "bold_italic": "consolaz.ttf",
    },
}


class FontManager:
    """Discovers system and local fonts and caches loaded FreeTypeFont instances."""

    def __init__(self, custom_fonts_dir: str | Path | None = None) -> None:
        self._families: Dict[str, Dict[str, Path]] = {}
        self._cache: Dict[Tuple[str, int, bool, bool], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}
        self._scan_fonts(custom_fonts_dir)

    def _scan_fonts(self, custom_fonts_dir: str | Path | None) -> None:
        win_fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"

        # 1. Register known Windows fonts first
        if win_fonts.exists():
            for family, styles in WINDOWS_FONT_MAP.items():
                found: Dict[str, Path] = {}
                for style, fname in styles.items():
                    fpath = win_fonts / fname
                    if fpath.exists():
                        found[style] = fpath
                if found:
                    self._families[family] = found

        # 2. Scan optional local fonts folder (e.g., d:\Project\toolthumnail\fonts)
        dirs_to_scan: List[Path] = []
        if custom_fonts_dir is not None:
            dirs_to_scan.append(Path(custom_fonts_dir))
        else:
            if getattr(sys, "frozen", False):
                base_dir = Path(sys.executable).resolve().parent
            else:
                base_dir = Path(__file__).resolve().parent
            dirs_to_scan.append(base_dir / "fonts")

        user_fonts = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts"
        if user_fonts.exists():
            dirs_to_scan.append(user_fonts)

        for folder in dirs_to_scan:
            if not folder.exists():
                continue
            for file in sorted(folder.iterdir()):
                if file.suffix.lower() not in {".ttf", ".otf"}:
                    continue
                stem = file.stem
                lower = stem.lower()
                # Infer family & style from filename
                style = "regular"
                clean = stem
                for suffix, st in [
                    ("-bolditalic", "bold_italic"),
                    ("_bolditalic", "bold_italic"),
                    ("bolditalic", "bold_italic"),
                    ("-bold", "bold"),
                    ("_bold", "bold"),
                    (" bold", "bold"),
                    ("-italic", "italic"),
                    ("_italic", "italic"),
                    (" italic", "italic"),
                    ("-regular", "regular"),
                    ("_regular", "regular"),
                    (" regular", "regular"),
                ]:
                    if lower.endswith(suffix):
                        style = st
                        clean = stem[: -len(suffix)].strip(" -_")
                        break
                family_name = clean.replace("_", " ").strip() or stem
                self._families.setdefault(family_name, {})[style] = file

    def list_families(self) -> List[str]:
        preferred = [f for f in PREFERRED_FONTS if f in self._families]
        others = sorted(f for f in self._families if f not in preferred)
        return preferred + others if (preferred or others) else ["Default"]

    def get_font(
        self,
        family: str,
        size: int,
        bold: bool = False,
        italic: bool = False,
    ) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
        size = max(8, int(size))
        key = (family, size, bold, italic)
        if key in self._cache:
            return self._cache[key]

        styles = self._families.get(family)
        if not styles:
            # Fallback to Arial or first available font
            for fallback in ("Arial", "Segoe UI", "Tahoma"):
                if fallback in self._families:
                    styles = self._families[fallback]
                    break
            if not styles and self._families:
                styles = next(iter(self._families.values()))

        font_obj: ImageFont.FreeTypeFont | ImageFont.ImageFont
        if styles:
            if bold and italic:
                order = ("bold_italic", "bold", "italic", "regular")
            elif bold:
                order = ("bold", "regular", "bold_italic", "italic")
            elif italic:
                order = ("italic", "regular", "bold_italic", "bold")
            else:
                order = ("regular", "bold", "italic", "bold_italic")

            path = None
            for st in order:
                if st in styles:
                    path = styles[st]
                    break
            if path is not None:
                try:
                    font_obj = ImageFont.truetype(str(path), size=size)
                    self._cache[key] = font_obj
                    return font_obj
                except Exception:
                    pass

        font_obj = ImageFont.load_default()
        self._cache[key] = font_obj
        return font_obj

