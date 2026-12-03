import json
from datetime import datetime
from sys_config import CHARS_DIR, SCENES_DIR, SAVES_DIR
from data_schema import load_schemas, migrate_entity_data


def _read_and_migrate_entity(path, entity_type: str, schemas: dict) -> dict:
    with open(path, "r", encoding="utf-8-sig") as f:
        raw = json.load(f)
    migrated, changed = migrate_entity_data(raw, entity_type=entity_type, schemas=schemas)
    if not migrated.get("id"):
        migrated["id"] = path.stem
        changed = True
    if changed:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(migrated, f, ensure_ascii=False, indent=4)
    return migrated


# === 角色卡 I/O ===

def list_characters() -> list[tuple[str, dict]]:
    """回傳所有可用角色卡 [(檔名, 已遷移的角色資料字典), ...]"""
    schemas = load_schemas()
    chars = sorted(CHARS_DIR.glob("*.json"))
    result = []
    for p in chars:
        result.append((p.name, _read_and_migrate_entity(p, "character", schemas)))
    return result


def load_character(char_filename: str) -> dict:
    schemas = load_schemas()
    path = CHARS_DIR / char_filename
    if not path.exists():
        files = sorted(CHARS_DIR.glob("*.json"))
        if not files:
            raise FileNotFoundError(f"在 {CHARS_DIR} 中找不到任何角色卡 JSON 檔。")
        path = files[0]
    return _read_and_migrate_entity(path, "character", schemas)


def save_character(char_filename: str, char_data: dict) -> str:
    """儲存角色卡至 data/characters/，回傳實際儲存檔名"""
    if not char_filename.endswith(".json"):
        char_filename += ".json"
    schemas = load_schemas()
    migrated, _ = migrate_entity_data(char_data, entity_type="character", schemas=schemas)
    if not migrated.get("id"):
        migrated["id"] = char_filename[:-5]
    path = CHARS_DIR / char_filename
    CHARS_DIR.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(migrated, f, ensure_ascii=False, indent=4)
    return path.name


# === 場景卡 I/O ===

def list_scenes() -> list[tuple[str, dict]]:
    """回傳所有可用場景卡 [(檔名, 場景資料字典), ...]"""
    schemas = load_schemas()
    scenes = sorted(SCENES_DIR.glob("*.json"))
    result = []
    for p in scenes:
        result.append((p.name, _read_and_migrate_entity(p, "scene", schemas)))
    return result


def load_scene(scene_filename: str) -> dict | None:
    if not scene_filename:
        return None
    schemas = load_schemas()
    path = SCENES_DIR / scene_filename
    if not path.exists():
        files = sorted(SCENES_DIR.glob("*.json"))
        if not files:
            return None
        path = files[0]
    return _read_and_migrate_entity(path, "scene", schemas)


def save_scene(scene_filename: str, scene_data: dict) -> str:
    """儲存場景卡至 data/scenes/，回傳實際儲存檔名"""
    if not scene_filename.endswith(".json"):
        scene_filename += ".json"
    schemas = load_schemas()
    migrated, _ = migrate_entity_data(scene_data, entity_type="scene", schemas=schemas)
    if not migrated.get("id"):
        migrated["id"] = scene_filename[:-5]
    path = SCENES_DIR / scene_filename
    SCENES_DIR.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(migrated, f, ensure_ascii=False, indent=4)
    return path.name


# === 對話進度存讀檔 ===

def save_session(
    char: dict,
    player_name: str,
    summary: str,
    history: list[dict],
    scene_id: str = "",
    player_char_id: str = ""
) -> str:
    """儲存進度並回傳儲存的檔名（相容舊版欄位並寫入 scene_id 與 player_char_id）"""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    char_id = char.get("id", "char")
    save_path = SAVES_DIR / f"{char_id}_{ts}.json"
    data = {
        "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "character_id": char_id,
        "character_name": char.get("name", ""),
        "scene_id": scene_id,
        "player_char_id": player_char_id,
        "player_name": player_name,
        "summary": summary,
        "history": history
    }
    with open(save_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return save_path.name


def load_latest_session(char_id: str) -> dict | None:
    saves = sorted(SAVES_DIR.glob(f"{char_id}_*.json"), reverse=True)
    if not saves:
        return None
    with open(saves[0], "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    data.setdefault("scene_id", "")
    data.setdefault("player_char_id", "")
    return data