import json
from datetime import datetime
from sys_config import CHARS_DIR, SAVES_DIR


def list_characters() -> list[tuple[str, dict]]:
    """回傳所有可用角色卡 [(檔名, 角色資料字典), ...]"""
    chars = sorted(CHARS_DIR.glob("*.json"))
    result = []
    for p in chars:
        with open(p, "r", encoding="utf-8-sig") as f:
            result.append((p.name, json.load(f)))
    return result


def load_character(char_filename: str) -> dict:
    path = CHARS_DIR / char_filename
    if not path.exists():
        files = sorted(CHARS_DIR.glob("*.json"))
        if not files:
            raise FileNotFoundError(f"在 {CHARS_DIR} 中找不到任何角色卡 JSON 檔。")
        path = files[0]
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def save_session(char: dict, player_name: str, summary: str, history: list[dict]) -> str:
    """儲存進度並回傳儲存的檔名"""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    save_path = SAVES_DIR / f"{char.get('id', 'char')}_{ts}.json"
    data = {
        "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "character_id": char.get("id", "char"),
        "character_name": char.get("name", ""),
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
    with open(saves[0], "r", encoding="utf-8") as f:
        return json.load(f)