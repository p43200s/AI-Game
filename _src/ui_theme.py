import tkinter.font as tkfont
from typing import Callable
import customtkinter as ctk

from sys_config import load_settings, save_settings

DEFAULT_FONT_FAMILY = "Microsoft JhengHei UI"
DEFAULT_FONT_SIZE = 14
MIN_FONT_SIZE = 10
MAX_FONT_SIZE = 26

_PREFERRED_FONTS = [
    "Microsoft JhengHei UI",
    "Microsoft JhengHei",
    "Noto Sans TC",
    "PingFang TC",
    "Consolas",
    "Segoe UI",
    "Arial",
]

_LISTENERS: list[Callable[[], None]] = []


def get_available_fonts() -> list[str]:
    """取得系統已安裝的常用中英文字型清單"""
    try:
        installed = set(tkfont.families())
    except Exception:
        installed = set()

    result = [f for f in _PREFERRED_FONTS if f in installed]
    if not result:
        result = [DEFAULT_FONT_FAMILY]
    return result


def get_ui_font_config() -> tuple[str, int]:
    """從 settings.json 讀取目前字型家族與基準字級"""
    cfg = load_settings().get("UIConfig", {})
    family = cfg.get("FontFamily", DEFAULT_FONT_FAMILY)
    size = int(cfg.get("FontSize", DEFAULT_FONT_SIZE))
    size = max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, size))
    return family, size


def update_ui_font_config(family: str | None = None, size: int | None = None) -> tuple[str, int]:
    """寫入新的字型設定並廣播通知所有已註冊的 UI 元件"""
    cfg = load_settings()
    ui_cfg = cfg.setdefault("UIConfig", {})

    cur_family, cur_size = get_ui_font_config()
    new_family = family if family else cur_family
    new_size = max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, int(size))) if size is not None else cur_size

    ui_cfg["FontFamily"] = new_family
    ui_cfg["FontSize"] = new_size
    save_settings(cfg)

    for cb in list(_LISTENERS):
        try:
            cb()
        except Exception:
            pass

    return new_family, new_size


def register_font_listener(callback: Callable[[], None]) -> None:
    """註冊字型變更監聽器"""
    if callback not in _LISTENERS:
        _LISTENERS.append(callback)


def unregister_font_listener(callback: Callable[[], None]) -> None:
    """移除字型變更監聽器"""
    if callback in _LISTENERS:
        _LISTENERS.remove(callback)


def make_font(offset: int = 0, bold: bool = False) -> ctk.CTkFont:
    """依目前基準字級加上偏移量產生 CTkFont 物件"""
    family, base_size = get_ui_font_config()
    final_size = max(9, base_size + offset)
    weight = "bold" if bold else "normal"
    return ctk.CTkFont(family=family, size=final_size, weight=weight)