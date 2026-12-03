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

DATA_DIR     = PROJECT_ROOT / "data"
CHARS_DIR    = DATA_DIR / "characters"
SCENES_DIR   = DATA_DIR / "scenes"
SAVES_DIR    = DATA_DIR / "saves"

SCHEMAS_PATH  = DATA_DIR / "schemas.json"
PROMPTS_PATH  = DATA_DIR / "prompts.json"
SETTINGS_PATH = PROJECT_ROOT / "settings.json"
CATALOG_PATH  = PROJECT_ROOT / "models_catalog.json"

for _d in (BIN_DIR, MODELS_DIR, DATA_DIR, CHARS_DIR, SCENES_DIR, SAVES_DIR):
    _d.mkdir(parents=True, exist_ok=True)


def load_settings() -> dict:
    if not SETTINGS_PATH.exists():
        raise FileNotFoundError(f"找不到設定檔：{SETTINGS_PATH}")
    with open(SETTINGS_PATH, "r", encoding="utf-8-sig") as f:
        cfg = json.load(f)

    # 確保新版 GameConfig 欄位存在（向後相容舊設定檔）
    game_cfg = cfg.setdefault("GameConfig", {})
    game_cfg.setdefault("ActiveCharacter", "elena.json")
    game_cfg.setdefault("ActiveScene", "gray_harbor_tavern.json")
    game_cfg.setdefault("ActivePlayerCharacter", "")
    game_cfg.setdefault("PlayerName", "旅人")
    game_cfg.setdefault("NSFWMode", False)
    game_cfg.setdefault("DebugMode", False)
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
    if key in profiles:
        return key, profiles[key]
    first_key = next(iter(profiles))
    return first_key, profiles[first_key]