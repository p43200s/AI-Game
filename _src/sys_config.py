import os
import json
from pathlib import Path

# 啟用 Windows 10/11 原生 ANSI 色彩支援
if os.name == "nt":
    os.system("")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BIN_DIR      = PROJECT_ROOT / "_bin"
LLAMA_DIR    = BIN_DIR / "llama"
LLAMA_SERVER = LLAMA_DIR / "llama-server.exe"
CONFIG_DIR   = PROJECT_ROOT / "_config"
MODELS_DIR   = PROJECT_ROOT / "_models"
DATA_DIR     = PROJECT_ROOT / "_data"
CHARS_DIR    = DATA_DIR / "characters"
SAVES_DIR    = DATA_DIR / "saves"

SETTINGS_PATH = CONFIG_DIR / "settings.json"
CATALOG_PATH  = CONFIG_DIR / "models_catalog.json"

for _d in (BIN_DIR, MODELS_DIR, CHARS_DIR, SAVES_DIR):
    _d.mkdir(parents=True, exist_ok=True)


def load_settings() -> dict:
    if not SETTINGS_PATH.exists():
        raise FileNotFoundError(f"找不到設定檔：{SETTINGS_PATH}")
    with open(SETTINGS_PATH, "r", encoding="utf-8-sig") as f:
        return json.load(f)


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