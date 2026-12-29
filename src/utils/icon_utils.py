"""Icon utility module for generating high-DPI, pixel-perfect CTkImage icons.

Provides in-memory rendered icons with supersampling and exact vertical/horizontal
centering, eliminating font-fallback baseline misalignment on Windows.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFont

from constants import (
    APP_ICON_ASSETS_DIRNAME,
    APP_ICON_FILENAME,
    COLOR_ICON_DARK_DEFAULT,
    COLOR_ICON_LIGHT_DEFAULT,
    COLOR_ICON_WHITE,
    ICON_KEY_BELL,
    ICON_KEY_COPY,
    ICON_KEY_FULLSCREEN,
    ICON_KEY_HELP,
    ICON_KEY_ON_CALL,
    ICON_KEY_QUIT,
    ICON_KEY_SETTINGS,
    ICON_KEY_THEME,
    ICON_KEY_CHECKOUT,
    ICON_KEY_DOCK,
    ICON_KEY_UNDOCK,
    ICON_KEY_USER,
    ICON_KEY_WINDOWED,
    ICON_SIZE_HEADER,
    ICON_SUPERSAMPLE_CANVAS_SIZE,
)

_PIL_ICON_CACHE: dict[tuple[str, tuple[int, int], str, str], tuple[Any, Any]] = {}
_APP_ICON_PIL_CACHE: dict[tuple[int, int], Any] = {}

WINDIR = os.environ.get("WINDIR", "C:\\Windows")
MDL2_PATH = os.path.join(WINDIR, "Fonts", "segmdl2.ttf")

MDL2_GLYPHS: dict[str, str] = {
    ICON_KEY_USER: "\uE77B",  # Contact / User silhouette
    ICON_KEY_BELL: "\uEA8F",  # ActionCenter / Notification bell
    ICON_KEY_HELP: "\uE897",  # Help question mark
    ICON_KEY_THEME: "\uE771",  # Brightness / Contrast / Theme
    ICON_KEY_QUIT: "\uE711",  # ChromeClose / Cancel X
    ICON_KEY_COPY: "\uE8C8",  # Copy clipboard / two pages
    ICON_KEY_FULLSCREEN: "\uE740",  # FullScreen
    ICON_KEY_WINDOWED: "\uE1D9",  # BackToWindow
    ICON_KEY_ON_CALL: "\uE717",  # Phone / Call
    ICON_KEY_CHECKOUT: "\uE823",  # Clock / Departure / Stop watch
    ICON_KEY_UNDOCK: "\uE8A7",  # Open in new window / Pop-out
    ICON_KEY_DOCK: "\uE7C5",  # Pin / Dock back
    ICON_KEY_SETTINGS: "\uE713",  # Settings gear
}


def _draw_user_procedural(draw: Any, s: int, color: str) -> None:
    # Head
    draw.ellipse([s * 0.35, s * 0.14, s * 0.65, s * 0.44], fill=color)
    # Shoulders
    draw.chord([s * 0.18, s * 0.52, s * 0.82, s * 1.05], start=180, end=0, fill=color)


def _draw_bell_procedural(draw: Any, s: int, color: str) -> None:
    w = max(2, int(s * 0.08))
    # Top ring
    draw.ellipse([s * 0.44, s * 0.10, s * 0.56, s * 0.20], outline=color, width=w)
    # Bell body
    points = [
        (s * 0.50, s * 0.18),
        (s * 0.32, s * 0.38),
        (s * 0.26, s * 0.64),
        (s * 0.20, s * 0.72),
        (s * 0.80, s * 0.72),
        (s * 0.74, s * 0.64),
        (s * 0.68, s * 0.38),
    ]
    draw.polygon(points, fill=color)
    # Clapper
    draw.ellipse([s * 0.42, s * 0.74, s * 0.58, s * 0.86], fill=color)


def _draw_help_procedural(draw: Any, s: int, color: str) -> None:
    w = max(2, int(s * 0.09))
    box = [s * 0.12, s * 0.12, s * 0.88, s * 0.88]
    draw.ellipse(box, outline=color, width=w)
    # Question mark hook
    hook_box = [s * 0.35, s * 0.24, s * 0.65, s * 0.48]
    draw.arc(hook_box, start=180, end=0, fill=color, width=w)
    draw.line(
        [(s * 0.65, s * 0.36), (s * 0.50, s * 0.46), (s * 0.50, s * 0.56)],
        fill=color,
        width=w,
    )
    # Dot
    dot_r = s * 0.045
    draw.ellipse(
        [s * 0.5 - dot_r, s * 0.69 - dot_r, s * 0.5 + dot_r, s * 0.69 + dot_r],
        fill=color,
    )


def _draw_theme_procedural(draw: Any, s: int, color: str) -> None:
    w = max(2, int(s * 0.08))
    box = [s * 0.15, s * 0.15, s * 0.85, s * 0.85]
    draw.ellipse(box, outline=color, width=w)
    draw.pieslice(box, start=-90, end=90, fill=color)


def _draw_quit_procedural(draw: Any, s: int, color: str) -> None:
    w = max(2, int(s * 0.13))
    pad = s * 0.22
    draw.line([(pad, pad), (s - pad, s - pad)], fill=color, width=w)
    draw.line([(pad, s - pad), (s - pad, pad)], fill=color, width=w)


def _draw_copy_procedural(draw: Any, s: int, color: str) -> None:
    w = max(2, int(s * 0.08))
    # Back page
    draw.rectangle([s * 0.32, s * 0.14, s * 0.82, s * 0.68], outline=color, width=w)
    # Front page
    draw.rectangle(
        [s * 0.18, s * 0.32, s * 0.68, s * 0.86],
        fill=(0, 0, 0, 0),
        outline=color,
        width=w,
    )


def _draw_fullscreen_procedural(draw: Any, s: int, color: str) -> None:
    w = max(2, int(s * 0.08))
    pad = int(s * 0.18)
    corner = int(s * 0.22)
    # Top-left corner
    draw.line([(pad, pad), (pad + corner, pad)], fill=color, width=w)
    draw.line([(pad, pad), (pad, pad + corner)], fill=color, width=w)
    # Top-right corner
    draw.line([(s - pad, pad), (s - pad - corner, pad)], fill=color, width=w)
    draw.line([(s - pad, pad), (s - pad, pad + corner)], fill=color, width=w)
    # Bottom-left corner
    draw.line([(pad, s - pad), (pad + corner, s - pad)], fill=color, width=w)
    draw.line([(pad, s - pad), (pad, pad - corner + (s - 2 * pad))], fill=color, width=w)
    # Bottom-right corner
    draw.line([(s - pad, s - pad), (s - pad - corner, s - pad)], fill=color, width=w)
    draw.line([(s - pad, s - pad), (s - pad, s - pad - corner)], fill=color, width=w)


def _draw_windowed_procedural(draw: Any, s: int, color: str) -> None:
    w = max(2, int(s * 0.08))
    # Back window
    draw.rectangle([s * 0.32, s * 0.16, s * 0.82, s * 0.66], outline=color, width=w)
    # Front window
    draw.rectangle([s * 0.18, s * 0.32, s * 0.68, s * 0.82], fill=(0, 0, 0, 0), outline=color, width=w)


def _draw_on_call_procedural(draw: Any, s: int, color: str) -> None:
    w = max(2, int(s * 0.08))
    draw.line([s * 0.35, s * 0.35, s * 0.65, s * 0.65], fill=color, width=w * 2)
    draw.ellipse([s * 0.22, s * 0.22, s * 0.44, s * 0.44], fill=color)
    draw.ellipse([s * 0.56, s * 0.56, s * 0.78, s * 0.78], fill=color)




def _draw_checkout_procedural(draw: Any, s: int, color: str) -> None:
    w = max(2, int(s * 0.08))
    box = [s * 0.15, s * 0.15, s * 0.85, s * 0.85]
    draw.ellipse(box, outline=color, width=w)
    # Clock hands (center to 12 and center to 3)
    center = s * 0.5
    draw.line([(center, center), (center, s * 0.28)], fill=color, width=w)
    draw.line([(center, center), (s * 0.70, center)], fill=color, width=w)


def _draw_undock_procedural(draw: Any, s: int, color: str) -> None:
    w = max(2, int(s * 0.08))
    # Box
    draw.rectangle([s * 0.18, s * 0.32, s * 0.68, s * 0.82], outline=color, width=w)
    # Arrow top-right
    draw.line([(s * 0.50, s * 0.18), (s * 0.82, s * 0.18)], fill=color, width=w)
    draw.line([(s * 0.82, s * 0.18), (s * 0.82, s * 0.50)], fill=color, width=w)
    draw.line([(s * 0.44, s * 0.56), (s * 0.82, s * 0.18)], fill=color, width=w)


def _draw_dock_procedural(draw: Any, s: int, color: str) -> None:
    w = max(2, int(s * 0.08))
    # Box
    draw.rectangle([s * 0.25, s * 0.25, s * 0.82, s * 0.82], outline=color, width=w)
    # Arrow into box
    draw.line([(s * 0.18, s * 0.18), (s * 0.48, s * 0.48)], fill=color, width=w)
    draw.line([(s * 0.28, s * 0.48), (s * 0.48, s * 0.48)], fill=color, width=w)
    draw.line([(s * 0.48, s * 0.28), (s * 0.48, s * 0.48)], fill=color, width=w)

def _draw_settings_procedural(draw: Any, s: int, color: str) -> None:
    import math
    w = max(2, int(s * 0.08))
    c = s * 0.5
    # Eight short teeth around a ring
    for i in range(8):
        a = i * math.pi / 4
        draw.line(
            [(c + math.cos(a) * s * 0.26, c + math.sin(a) * s * 0.26), (c + math.cos(a) * s * 0.40, c + math.sin(a) * s * 0.40)],
            fill=color,
            width=w + 2,
        )
    draw.ellipse([s * 0.24, s * 0.24, s * 0.76, s * 0.76], outline=color, width=w)
    draw.ellipse([s * 0.40, s * 0.40, s * 0.60, s * 0.60], outline=color, width=w)


_PROCEDURAL_DRAWERS: dict[
    str, Callable[[Any, int, str], None]
] = {
    ICON_KEY_USER: _draw_user_procedural,
    ICON_KEY_BELL: _draw_bell_procedural,
    ICON_KEY_HELP: _draw_help_procedural,
    ICON_KEY_THEME: _draw_theme_procedural,
    ICON_KEY_QUIT: _draw_quit_procedural,
    ICON_KEY_COPY: _draw_copy_procedural,
    ICON_KEY_FULLSCREEN: _draw_fullscreen_procedural,
    ICON_KEY_WINDOWED: _draw_windowed_procedural,
    ICON_KEY_ON_CALL: _draw_on_call_procedural,
    ICON_KEY_CHECKOUT: _draw_checkout_procedural,
    ICON_KEY_UNDOCK: _draw_undock_procedural,
    ICON_KEY_DOCK: _draw_dock_procedural,
    ICON_KEY_SETTINGS: _draw_settings_procedural,
}


def _render_supersampled_image(name: str, color: str, canvas_size: int) -> Any:
    """Renders a single high-resolution supersampled image for the given icon and color."""
    img = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Prefer Segoe MDL2 Assets on Windows if present and key is mapped
    glyph = MDL2_GLYPHS.get(name)
    rendered_with_font = False
    if glyph and os.path.exists(MDL2_PATH):
        try:
            font_size = int(canvas_size * 0.72)
            font = ImageFont.truetype(MDL2_PATH, font_size)
            bbox = draw.textbbox((0, 0), glyph, font=font)
            gw = bbox[2] - bbox[0]
            gh = bbox[3] - bbox[1]
            x = (canvas_size - gw) // 2 - bbox[0]
            y = (canvas_size - gh) // 2 - bbox[1]
            draw.text((x, y), glyph, font=font, fill=color)
            rendered_with_font = True
        except Exception:
            rendered_with_font = False

    if not rendered_with_font:
        drawer = _PROCEDURAL_DRAWERS.get(name)
        if drawer is not None:
            drawer(draw, canvas_size, color)

    return img


class RobustCTkImage(ctk.CTkImage):
    """Subclass of CTkImage that binds PhotoImages to the caller widget's Tk root.

    CustomTkinter's default CTkImage calls `ImageTk.PhotoImage(...)` without a `master`
    argument, defaulting to `tkinter._default_root`. In test suites or multi-window
    environments where multiple `ctk.CTk` instances exist, this can cause
    `_tkinter.TclError: image 'pyimageX' does not exist`. `RobustCTkImage` resolves the
    calling widget to supply the proper `master` to each `PhotoImage`.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._robust_photo_cache: dict[tuple[tuple[int, int], Any, str], Any] = {}

    def _resolve_master(self) -> Any:
        import sys

        for i in range(1, 5):
            try:
                frame = sys._getframe(i)
                w = frame.f_locals.get("self")
                if hasattr(w, "winfo_toplevel"):
                    return w
            except Exception:
                pass
        return None

    def _get_scaled_light_photo_image(self, scaled_size: tuple[int, int]) -> Any:
        from PIL import ImageTk

        master = self._resolve_master()
        master_key = getattr(master, "_w", None)
        key = (scaled_size, master_key, "light")
        if key in self._robust_photo_cache:
            return self._robust_photo_cache[key]

        img = self._light_image.resize(scaled_size) if self._light_image else None
        photo = ImageTk.PhotoImage(img, master=master) if img else None
        self._robust_photo_cache[key] = photo
        return photo

    def _get_scaled_dark_photo_image(self, scaled_size: tuple[int, int]) -> Any:
        from PIL import ImageTk

        master = self._resolve_master()
        master_key = getattr(master, "_w", None)
        key = (scaled_size, master_key, "dark")
        if key in self._robust_photo_cache:
            return self._robust_photo_cache[key]

        img = self._dark_image.resize(scaled_size) if self._dark_image else None
        photo = ImageTk.PhotoImage(img, master=master) if img else None
        self._robust_photo_cache[key] = photo
        return photo


def get_icon(
    name: str,
    size: tuple[int, int] = ICON_SIZE_HEADER,
    light_color: str | None = None,
    dark_color: str | None = None,
) -> ctk.CTkImage:
    """Returns a cached CTkImage for the specified icon key and size.

    Parameters
    ----------
    name : str
        Icon identifier (e.g. ICON_KEY_USER, ICON_KEY_BELL, ICON_KEY_HELP,
        ICON_KEY_THEME, ICON_KEY_QUIT, ICON_KEY_COPY).
    size : tuple[int, int]
        Destination dimensions (w, h) in pixels.
    light_color : str, optional
        Color override for light theme.
    dark_color : str, optional
        Color override for dark theme.

    Returns
    -------
    ctk.CTkImage
        CustomTkinter image ready to be bound to a widget's `image` parameter.
    """
    if name == ICON_KEY_QUIT:
        eff_light = light_color or COLOR_ICON_WHITE
        eff_dark = dark_color or COLOR_ICON_WHITE
    else:
        eff_light = light_color or COLOR_ICON_LIGHT_DEFAULT
        eff_dark = dark_color or COLOR_ICON_DARK_DEFAULT

    cache_key = (name, size, eff_light, eff_dark)
    cached_images = _PIL_ICON_CACHE.get(cache_key)
    if cached_images is not None:
        img_light, img_dark = cached_images
    else:
        img_light_hi = _render_supersampled_image(
            name, eff_light, ICON_SUPERSAMPLE_CANVAS_SIZE
        )
        img_dark_hi = _render_supersampled_image(
            name, eff_dark, ICON_SUPERSAMPLE_CANVAS_SIZE
        )

        img_light = img_light_hi.resize(size, Image.Resampling.LANCZOS)
        img_dark = img_dark_hi.resize(size, Image.Resampling.LANCZOS)
        _PIL_ICON_CACHE[cache_key] = (img_light, img_dark)

    return RobustCTkImage(
        light_image=img_light, dark_image=img_dark, size=size
    )


def get_app_icon_path() -> Path | None:
    """Returns the resolved path to the bundled HissTory app icon (.ico), or None."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundled = Path(getattr(sys, "_MEIPASS", "")) / APP_ICON_ASSETS_DIRNAME / APP_ICON_FILENAME
        if bundled.is_file():
            return bundled
    repo_icon = Path(__file__).resolve().parent.parent.parent / APP_ICON_ASSETS_DIRNAME / APP_ICON_FILENAME
    if repo_icon.is_file():
        return repo_icon
    return None


def load_app_icon_pil(size: tuple[int, int] | None = None) -> Any:
    """Loads the HissTory app icon as an RGBA PIL image, optionally resized."""
    icon_path = get_app_icon_path()
    if icon_path is None:
        return None
    try:
        raw_img: Any = Image.open(icon_path)
        try:
            rgba = raw_img.convert("RGBA")
        finally:
            raw_img.close()
        if size is not None and rgba.size != size:
            rgba = rgba.resize(size, Image.Resampling.LANCZOS)
        return rgba
    except Exception:
        return None


def get_app_icon_ctk(size: tuple[int, int]) -> ctk.CTkImage | None:
    """Returns a cached RobustCTkImage for the HissTory app icon at *size*."""
    cached = _APP_ICON_PIL_CACHE.get(size)
    if cached is None:
        cached = load_app_icon_pil(size)
        if cached is None:
            return None
        _APP_ICON_PIL_CACHE[size] = cached
    return RobustCTkImage(light_image=cached, dark_image=cached, size=size)


def clear_icon_cache() -> None:
    """Clears the icon cache."""
    _PIL_ICON_CACHE.clear()
    _APP_ICON_PIL_CACHE.clear()
