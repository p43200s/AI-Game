import tkinter.font as tkfont
from typing import Callable
import customtkinter as ctk

from sys_config import load_settings, save_settings

DEFAULT_GLOBAL_FONT_FAMILY = "Microsoft JhengHei UI"
DEFAULT_GLOBAL_FONT_SIZE = 14
DEFAULT_CHAT_FONT_FAMILY = "Microsoft JhengHei UI"
DEFAULT_CHAT_FONT_SIZE = 16

MIN_FONT_SIZE = 10
MAX_FONT_SIZE = 28

_PREFERRED_FONTS = [
    "Microsoft JhengHei UI",
    "Microsoft JhengHei",
    "Noto Sans TC",
    "PingFang TC",
    "DFKai-SB",
    "MingLiU",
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
        result = [DEFAULT_GLOBAL_FONT_FAMILY]
    return result


def get_ui_font_config(target: str = "global") -> tuple[str, int]:
    """
    從 settings.json 的 UIConfig 讀取指定軌道字型家族與基準字級。
    target:
      - "global" : 讀取 GlobalFontFamily / GlobalFontSize
      - "chat"   : 讀取 ChatFontFamily / ChatFontSize
    """
    ui_cfg = load_settings().get("UIConfig", {})
    if target == "chat":
        family = str(ui_cfg.get("ChatFontFamily", DEFAULT_CHAT_FONT_FAMILY) or DEFAULT_CHAT_FONT_FAMILY)
        raw_size = ui_cfg.get("ChatFontSize", DEFAULT_CHAT_FONT_SIZE)
    else:
        family = str(ui_cfg.get("GlobalFontFamily", DEFAULT_GLOBAL_FONT_FAMILY) or DEFAULT_GLOBAL_FONT_FAMILY)
        raw_size = ui_cfg.get("GlobalFontSize", DEFAULT_GLOBAL_FONT_SIZE)

    try:
        size = int(raw_size)
    except (TypeError, ValueError):
        size = DEFAULT_CHAT_FONT_SIZE if target == "chat" else DEFAULT_GLOBAL_FONT_SIZE

    size = max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, size))
    return family, size


def update_ui_font_config(
    target: str = "global",
    family: str | None = None,
    size: int | None = None,
) -> tuple[str, int]:
    """寫入指定軌道的字型設定至 settings.json 並廣播通知所有已註冊的 UI 元件"""
    cfg = load_settings()
    ui_cfg = cfg.setdefault("UIConfig", {})

    cur_family, cur_size = get_ui_font_config(target=target)
    new_family = family.strip() if (family and family.strip()) else cur_family
    new_size = max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, int(size))) if size is not None else cur_size

    if target == "chat":
        ui_cfg["ChatFontFamily"] = new_family
        ui_cfg["ChatFontSize"] = new_size
    else:
        ui_cfg["GlobalFontFamily"] = new_family
        ui_cfg["GlobalFontSize"] = new_size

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


def make_font(offset: int = 0, bold: bool = False, target: str = "global") -> ctk.CTkFont:
    """依指定軌道的基準字級加上偏移量產生 CTkFont 物件（預設 target='global' 向後相容）"""
    family, base_size = get_ui_font_config(target=target)
    final_size = max(9, base_size + offset)
    weight = "bold" if bold else "normal"
    return ctk.CTkFont(family=family, size=final_size, weight=weight)