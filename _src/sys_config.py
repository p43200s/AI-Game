import os
import json
from pathlib import Path

# 啟用 Windows 10/11 原生 ANSI 色彩支援
if os.name == "nt":
    os.system("")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BIN_DIR      = PROJECT_ROOT / "bin"
LLAMA_DIR    = BIN_DIR / "llama"
LLAMA_SERVER = LLAMA_DIR / "llama-server.exe"
MODELS_DIR   = BIN_DIR / "models"

DATA_DIR             = PROJECT_ROOT / "data"
SCENARIOS_DIR        = DATA_DIR / "scenarios"
SAVES_DIR            = DATA_DIR / "saves"
DEFAULT_PROMPTS_PATH = DATA_DIR / "default_prompts.json"

SETTINGS_PATH = PROJECT_ROOT / "settings.json"
CATALOG_PATH  = PROJECT_ROOT / "models_catalog.json"

for _d in (BIN_DIR, MODELS_DIR, DATA_DIR, SCENARIOS_DIR, SAVES_DIR):
    _d.mkdir(parents=True, exist_ok=True)

DEFAULT_HARDWARE_CUSTOM: dict = {
    "ctx_size": 8192,
    "max_history_tokens": 4000,
    "gpu_layers": 99,
    "batch_size": 1024,
    "ubatch_size": 256,
    "flash_attn": True,
    "kv_cache_quant": "q8_0",
}


def load_settings() -> dict:
    """讀取 settings.json，並自動補齊 v0.2.0 新增欄位與向後相容舊設定檔"""
    if not SETTINGS_PATH.exists():
        raise FileNotFoundError(f"找不到設定檔：{SETTINGS_PATH}")
    with open(SETTINGS_PATH, "r", encoding="utf-8-sig") as f:
        cfg = json.load(f)

    # Project 資訊
    proj = cfg.setdefault("Project", {})
    proj.setdefault("Name", "LoreBox")
    proj.setdefault("Version", "0.2.0")

    # HardwareCustom 區塊
    hw_custom = cfg.setdefault("HardwareCustom", {})
    for k, v in DEFAULT_HARDWARE_CUSTOM.items():
        hw_custom.setdefault(k, v)

    # GameConfig 區塊（升級至劇本隔離結構）
    game_cfg = cfg.setdefault("GameConfig", {})
    if "ActiveCharacter" in game_cfg and "ActiveNpcId" not in game_cfg:
        old_char = str(game_cfg.pop("ActiveCharacter") or "")
        game_cfg["ActiveNpcId"] = Path(old_char).stem if old_char else "elena"
    if "ActivePlayerCharacter" in game_cfg and "ActivePlayerId" not in game_cfg:
        old_p = str(game_cfg.pop("ActivePlayerCharacter") or "")
        game_cfg["ActivePlayerId"] = Path(old_p).stem if old_p else ""
    if "ActiveScene" in game_cfg:
        game_cfg.pop("ActiveScene", None)

    game_cfg.setdefault("ActiveScenario", "gray_harbor")
    game_cfg.setdefault("ActiveNpcId", "elena")
    game_cfg.setdefault("ActivePlayerId", "traveler")
    game_cfg.setdefault("PlayerName", "旅人")
    game_cfg.setdefault("NSFWMode", False)
    game_cfg.setdefault("DebugMode", False)
    game_cfg.setdefault("Temperature", 0.85)
    game_cfg.setdefault("TopP", 0.92)
    game_cfg.setdefault("MinP", 0.05)
    game_cfg.setdefault("RepeatPenalty", 1.12)
    game_cfg.setdefault("MaxTokens", 1536)
    game_cfg.setdefault("ShowThinking", False)

    # UIConfig 區塊（拆分為全局字型與對話區字型，相容舊版 FontFamily / FontSize）
    ui_cfg = cfg.setdefault("UIConfig", {})
    legacy_family = ui_cfg.pop("FontFamily", "Microsoft JhengHei UI")
    legacy_size = ui_cfg.pop("FontSize", 14)

    ui_cfg.setdefault("GlobalFontFamily", legacy_family)
    ui_cfg.setdefault("GlobalFontSize", 14)
    ui_cfg.setdefault("ChatFontFamily", legacy_family)
    ui_cfg.setdefault("ChatFontSize", legacy_size if isinstance(legacy_size, int) else 16)

    return cfg


def save_settings(cfg: dict) -> None:
    with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=4)


def load_catalog() -> dict:
    if not CATALOG_PATH.exists():
        raise FileNotFoundError(f"找不到模型目錄：{CATALOG_PATH}")
    with open(CATALOG_PATH, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def get_active_profile(cfg: dict, catalog: dict) -> tuple[str, dict]:
    profiles = catalog.get("HardwareProfiles", {})
    key = cfg.get("ModelConfig", {}).get("HardwareProfile", "light")
    if key == "custom":
        hw = cfg.get("HardwareCustom", DEFAULT_HARDWARE_CUSTOM)
        extra_args = [
            "-b", str(hw.get("batch_size", 1024)),
            "-ub", str(hw.get("ubatch_size", 256)),
        ]
        if hw.get("flash_attn", True):
            extra_args.extend(["-fa", "on"])
        kv_quant = str(hw.get("kv_cache_quant", "") or "").strip()
        if kv_quant and kv_quant != "f16":
            extra_args.extend(["-ctk", kv_quant, "-ctv", kv_quant])
        return "custom", {
            "name": "自訂硬體配置 (Custom)",
            "desc": "使用 settings.json -> HardwareCustom 參數",
            "ctx_size": int(hw.get("ctx_size", 8192)),
            "max_history_tokens": int(hw.get("max_history_tokens", 4000)),
            "gpu_layers": int(hw.get("gpu_layers", 99)),
            "extra_args": extra_args,
        }
    if key in profiles:
        return key, profiles[key]
    first_key = next(iter(profiles))
    return first_key, profiles[first_key]