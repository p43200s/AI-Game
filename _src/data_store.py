import copy
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

from sys_config import SCENARIOS_DIR, SAVES_DIR
from data_templates import (
    get_default_schema_scene,
    get_default_schema_char,
    ensure_default_data,
)
from data_schema import (
    load_scenario_schema_scene,
    load_scenario_schema_char,
    migrate_entity_data,
)
from png_card import read_char_card, write_char_card_png

_SLUG_SANITIZE = re.compile(r"[^a-zA-Z0-9_-]")


def sanitize_id(raw_id: str, fallback: str = "item") -> str:
    cleaned = _SLUG_SANITIZE.sub("_", raw_id.strip()).strip("_")
    return cleaned if cleaned else fallback


def _scenario_path(scenario_id: str) -> Path:
    return SCENARIOS_DIR / sanitize_id(scenario_id, "default_scenario")


# === 劇本 (Scenario) CRUD ===

def list_scenarios() -> list[tuple[str, dict]]:
    """
    掃描 data/scenarios/ 下所有劇本資料夾。
    回傳 [(scenario_id, scene_dict), ...]
    """
    if not SCENARIOS_DIR.exists():
        ensure_default_data()

    results: list[tuple[str, dict]] = []
    for d in sorted(SCENARIOS_DIR.iterdir()):
        if not d.is_dir():
            continue
        scene_file = d / "scene.json"
        if not scene_file.exists():
            continue
        try:
            scene_data = load_scenario_scene(d.name)
            results.append((d.name, scene_data))
        except Exception:
            continue
    return results


def load_scenario_scene(scenario_id: str) -> dict:
    """讀取指定劇本的 scene.json，並依該劇本的 schema_scene.json 執行欄位遷移"""
    s_dir = _scenario_path(scenario_id)
    scene_file = s_dir / "scene.json"
    if not scene_file.exists():
        raise FileNotFoundError(f"找不到劇本場景檔：{scene_file}")

    with open(scene_file, "r", encoding="utf-8-sig") as f:
        raw = json.load(f)

    schema_scene = load_scenario_schema_scene(s_dir.name)
    migrated, changed = migrate_entity_data(raw, schema_scene, entity_type="scene")
    if not migrated.get("id"):
        migrated["id"] = s_dir.name
        changed = True

    if changed:
        with open(scene_file, "w", encoding="utf-8") as f:
            json.dump(migrated, f, ensure_ascii=False, indent=4)

    return migrated


def save_scenario_scene(scenario_id: str, scene_data: dict) -> dict:
    """儲存指定劇本的 scene.json"""
    sid = sanitize_id(scenario_id, "scenario")
    s_dir = SCENARIOS_DIR / sid
    s_dir.mkdir(parents=True, exist_ok=True)

    schema_scene = load_scenario_schema_scene(sid)
    migrated, _ = migrate_entity_data(scene_data, schema_scene, entity_type="scene")
    migrated["id"] = sid

    with open(s_dir / "scene.json", "w", encoding="utf-8") as f:
        json.dump(migrated, f, ensure_ascii=False, indent=4)

    return migrated


def create_scenario(
    scenario_id: str,
    name: str,
    scene_fields: dict | None = None,
    schema_scene: dict | None = None,
    schema_char: dict | None = None,
) -> dict:
    """建立全新隔離劇本資料夾，自動生成 scene.json、schema_scene.json 與 schema_char.json"""
    sid = sanitize_id(scenario_id, "new_scenario")
    s_dir = SCENARIOS_DIR / sid
    if s_dir.exists():
        raise FileExistsError(f"劇本識別碼已存在：{sid}")

    s_dir.mkdir(parents=True, exist_ok=True)

    s_scene = copy.deepcopy(schema_scene) if schema_scene else get_default_schema_scene()
    s_char = copy.deepcopy(schema_char) if schema_char else get_default_schema_char()

    with open(s_dir / "schema_scene.json", "w", encoding="utf-8") as f:
        json.dump(s_scene, f, ensure_ascii=False, indent=4)
    with open(s_dir / "schema_char.json", "w", encoding="utf-8") as f:
        json.dump(s_char, f, ensure_ascii=False, indent=4)

    raw_scene: dict = {
        "id": sid,
        "name": name.strip() or sid,
        "opening_override": "",
    }
    if scene_fields:
        raw_scene.update(scene_fields)

    return save_scenario_scene(sid, raw_scene)


def duplicate_scenario(src_scenario_id: str, new_scenario_id: str, new_name: str | None = None) -> dict:
    """完整複製既有劇本資料夾（含場景、Schema、角色卡 PNG/JSON 與覆寫 Prompt）"""
    src_dir = _scenario_path(src_scenario_id)
    if not src_dir.exists():
        raise FileNotFoundError(f"來源劇本不存在：{src_scenario_id}")

    new_sid = sanitize_id(new_scenario_id, f"{src_scenario_id}_copy")
    dst_dir = SCENARIOS_DIR / new_sid
    if dst_dir.exists():
        raise FileExistsError(f"目標劇本識別碼已存在：{new_sid}")

    shutil.copytree(src_dir, dst_dir)
    scene_data = load_scenario_scene(new_sid)
    scene_data["id"] = new_sid
    if new_name and new_name.strip():
        scene_data["name"] = new_name.strip()
    else:
        scene_data["name"] = f"{scene_data.get('name', new_sid)} (複製)"
    return save_scenario_scene(new_sid, scene_data)


def delete_scenario(scenario_id: str) -> bool:
    """刪除指定劇本資料夾（安全防呆：至少保留一個劇本）"""
    all_scenarios = list_scenarios()
    if len(all_scenarios) <= 1:
        raise RuntimeError("系統至少需保留一個劇本，無法刪除最後一個劇本。")

    s_dir = _scenario_path(scenario_id)
    if not s_dir.exists():
        return False
    shutil.rmtree(s_dir)
    return True


# === 劇本內角色卡 (PNG / JSON) CRUD ===

def _extract_char_id_from_filename(filename: str) -> str:
    stem = Path(filename).stem
    if stem.startswith("char_"):
        return stem[5:]
    return stem


def list_scenario_characters(scenario_id: str) -> list[tuple[str, dict]]:
    """
    列出指定劇本內所有角色卡，回傳 [(char_id, char_dict), ...]。
    優先讀取 char_<id>.png，並同時相容讀取純 char_<id>.json。
    """
    s_dir = _scenario_path(scenario_id)
    if not s_dir.exists():
        return []

    schema_char = load_scenario_schema_char(s_dir.name)
    char_files: dict[str, Path] = {}

    # 先掃描 .json，再以 .png 覆蓋同名優先權
    for p in sorted(s_dir.glob("char_*.json")):
        cid = _extract_char_id_from_filename(p.name)
        char_files[cid] = p
    for p in sorted(s_dir.glob("char_*.png")):
        cid = _extract_char_id_from_filename(p.name)
        char_files[cid] = p

    results: list[tuple[str, dict]] = []
    for cid in sorted(char_files.keys()):
        p = char_files[cid]
        try:
            raw = read_char_card(p)
            migrated, changed = migrate_entity_data(raw, schema_char, entity_type="character")
            if not migrated.get("id"):
                migrated["id"] = cid
                changed = True
            if changed:
                if p.suffix.lower() == ".png":
                    write_char_card_png(p, migrated)
                else:
                    with open(p, "w", encoding="utf-8") as f:
                        json.dump(migrated, f, ensure_ascii=False, indent=4)
            results.append((cid, migrated))
        except Exception:
            continue

    return results


def get_character_card_path(scenario_id: str, char_id: str) -> Path | None:
    """取得指定角色的實際檔案路徑（優先回傳 char_<id>.png，其次 char_<id>.json）"""
    s_dir = _scenario_path(scenario_id)
    cid = sanitize_id(char_id, "char")
    png_path = s_dir / f"char_{cid}.png"
    if png_path.exists():
        return png_path
    json_path = s_dir / f"char_{cid}.json"
    if json_path.exists():
        return json_path
    return None


def load_scenario_character(scenario_id: str, char_id: str) -> dict:
    """讀取指定劇本內的特定角色卡（支援 char_<id>.png 與 char_<id>.json）"""
    s_dir = _scenario_path(scenario_id)
    cid = sanitize_id(char_id, "char")
    target = get_character_card_path(s_dir.name, cid)

    if target is None:
        chars = list_scenario_characters(s_dir.name)
        if not chars:
            raise FileNotFoundError(f"在劇本 {s_dir.name} 中找不到任何角色卡。")
        return chars[0][1]

    raw = read_char_card(target)
    schema_char = load_scenario_schema_char(s_dir.name)
    migrated, _ = migrate_entity_data(raw, schema_char, entity_type="character")
    if not migrated.get("id"):
        migrated["id"] = cid
    return migrated


def save_scenario_character(
    scenario_id: str,
    char_id: str,
    char_data: dict,
    source_png_path: Path | None = None,
    default_hex_color: str = "#2B3A4A",
) -> Path:
    """
    儲存角色卡至 data/scenarios/<scenario_id>/char_<id>.png。
    若原先僅存在純文字 char_<id>.json，寫入 PNG 後自動移除舊 .json 避免雙份衝突。
    """
    s_dir = _scenario_path(scenario_id)
    s_dir.mkdir(parents=True, exist_ok=True)
    cid = sanitize_id(char_id, "char")

    schema_char = load_scenario_schema_char(s_dir.name)
    migrated, _ = migrate_entity_data(char_data, schema_char, entity_type="character")
    migrated["id"] = cid

    dest_png = s_dir / f"char_{cid}.png"
    write_char_card_png(
        dest_png_path=dest_png,
        char_data=migrated,
        source_png_path=source_png_path,
        default_hex_color=default_hex_color,
    )

    legacy_json = s_dir / f"char_{cid}.json"
    if legacy_json.exists():
        legacy_json.unlink(missing_ok=True)

    return dest_png


def delete_scenario_character(scenario_id: str, char_id: str) -> bool:
    """刪除劇本內指定角色卡（同時清理 .png 與 .json）"""
    s_dir = _scenario_path(scenario_id)
    cid = sanitize_id(char_id, "char")
    removed = False
    for ext in (".png", ".json"):
        p = s_dir / f"char_{cid}{ext}"
        if p.exists():
            p.unlink()
            removed = True
    return removed


# === 對話進度存讀檔 CRUD (data/saves/<scenario_id>__<YYYYMMDD_HHMMSS>.json) ===

def save_session(
    scenario_id: str,
    scenario_name: str,
    npc_char: dict,
    player_char_id: str,
    player_name: str,
    scene_state_snapshot: dict,
    summary: str,
    history: list[dict],
) -> str:
    """
    儲存對話進度至 data/saves/<scenario_id>__<YYYYMMDD_HHMMSS>.json。
    回傳實際儲存的檔名。
    """
    SAVES_DIR.mkdir(parents=True, exist_ok=True)
    sid = sanitize_id(scenario_id, "scenario")
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{sid}__{ts}.json"
    save_path = SAVES_DIR / filename

    # 若同一秒內連續存檔，附加序號避免覆蓋
    counter = 1
    while save_path.exists():
        filename = f"{sid}__{ts}_{counter}.json"
        save_path = SAVES_DIR / filename
        counter += 1

    turn_count = sum(1 for m in history if m.get("role") == "user")
    payload = {
        "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "scenario_id": sid,
        "scenario_name": scenario_name,
        "npc_char_id": str(npc_char.get("id", "")),
        "npc_char_name": str(npc_char.get("name", "")),
        "player_char_id": str(player_char_id or ""),
        "player_name": str(player_name or "旅人"),
        "scene_state_snapshot": copy.deepcopy(scene_state_snapshot or {}),
        "summary": str(summary or ""),
        "history": copy.deepcopy(history or []),
        "turn_count": turn_count,
    }

    with open(save_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    return filename


def list_saves(scenario_id: str | None = None) -> list[tuple[str, dict]]:
    """
    列出存檔清單，依時間新到舊排序。
    - scenario_id 為 None：列出所有劇本存檔
    - scenario_id 有指定：僅列出該劇本存檔 (<scenario_id>__*.json)
    回傳 [(filename, save_dict), ...]
    """
    if not SAVES_DIR.exists():
        return []

    if scenario_id:
        sid = sanitize_id(scenario_id, "")
        files = sorted(SAVES_DIR.glob(f"{sid}__*.json"), reverse=True)
    else:
        files = sorted(SAVES_DIR.glob("*.json"), reverse=True)

    results: list[tuple[str, dict]] = []
    for p in files:
        try:
            with open(p, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                continue
            data.setdefault("scenario_id", p.name.split("__")[0] if "__" in p.name else "")
            data.setdefault("scenario_name", "")
            data.setdefault("npc_char_id", data.get("character_id", ""))
            data.setdefault("npc_char_name", data.get("character_name", ""))
            data.setdefault("player_char_id", "")
            data.setdefault("player_name", "旅人")
            data.setdefault("scene_state_snapshot", {})
            data.setdefault("summary", "")
            data.setdefault("history", [])
            data.setdefault("turn_count", sum(1 for m in data["history"] if m.get("role") == "user"))
            results.append((p.name, data))
        except Exception:
            continue

    results.sort(key=lambda item: item[1].get("saved_at", item[0]), reverse=True)
    return results


def load_session(filename: str) -> dict:
    """讀取指定存檔檔名並補齊標準欄位"""
    safe_name = Path(filename).name
    path = SAVES_DIR / safe_name
    if not path.exists():
        raise FileNotFoundError(f"找不到存檔：{path}")

    with open(path, "r", encoding="utf-8-sig") as f:
        data = json.load(f)

    data.setdefault("saved_at", "")
    data.setdefault("scenario_id", safe_name.split("__")[0] if "__" in safe_name else "")
    data.setdefault("scenario_name", "")
    data.setdefault("npc_char_id", data.get("character_id", ""))
    data.setdefault("npc_char_name", data.get("character_name", ""))
    data.setdefault("player_char_id", "")
    data.setdefault("player_name", "旅人")
    data.setdefault("scene_state_snapshot", {})
    data.setdefault("summary", "")
    data.setdefault("history", [])
    data.setdefault("turn_count", sum(1 for m in data["history"] if m.get("role") == "user"))
    return data


def delete_session(filename: str) -> bool:
    """刪除指定存檔檔案"""
    safe_name = Path(filename).name
    path = SAVES_DIR / safe_name
    if path.exists():
        path.unlink()
        return True
    return False