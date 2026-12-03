import copy
import json
import re
from sys_config import SCHEMAS_PATH, PROMPTS_PATH
from data_templates import get_default_schemas, get_default_prompts, ensure_default_data

_PLACEHOLDER_PATTERN = re.compile(r"\{([a-zA-Z0-9_]+)\}")


def load_schemas() -> dict:
    """熱重載讀取 data/schemas.json，缺失時自動補齊預設值"""
    if not SCHEMAS_PATH.exists():
        ensure_default_data()
    with open(SCHEMAS_PATH, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    default = get_default_schemas()
    data.setdefault("character", default["character"])
    data.setdefault("scene", default["scene"])
    return data


def save_schemas(schemas: dict) -> None:
    SCHEMAS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(SCHEMAS_PATH, "w", encoding="utf-8") as f:
        json.dump(schemas, f, ensure_ascii=False, indent=4)


def reset_schemas_to_default() -> dict:
    default = get_default_schemas()
    save_schemas(default)
    return default


def load_prompts() -> dict:
    """熱重載讀取 data/prompts.json，缺失時自動補齊預設值"""
    if not PROMPTS_PATH.exists():
        ensure_default_data()
    with open(PROMPTS_PATH, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    default = get_default_prompts()
    for k, v in default.items():
        data.setdefault(k, v)
    return data


def save_prompts(prompts: dict) -> None:
    PROMPTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(PROMPTS_PATH, "w", encoding="utf-8") as f:
        json.dump(prompts, f, ensure_ascii=False, indent=4)


def reset_prompts_to_default() -> dict:
    default = get_default_prompts()
    save_prompts(default)
    return default


def migrate_entity_data(raw_data: dict, entity_type: str = "character", schemas: dict | None = None) -> tuple[dict, bool]:
    """
    依 schemas.json 的 legacy_aliases 自動遷移舊版欄位，並補齊缺失的動態欄位。
    回傳 (遷移後的資料字典, 是否有發生變更)
    """
    if schemas is None:
        schemas = load_schemas()

    section = schemas.get(entity_type, {})
    aliases: dict[str, str] = section.get("legacy_aliases", {})
    fields: list[dict] = section.get("fields", [])
    valid_keys = {f["key"] for f in fields}

    data = copy.deepcopy(raw_data)
    changed = False

    for old_key, new_key in aliases.items():
        if old_key in data:
            old_val = str(data.pop(old_key) or "").strip()
            changed = True
            if old_val:
                cur_val = str(data.get(new_key) or "").strip()
                if not cur_val:
                    data[new_key] = old_val
                elif old_val not in cur_val:
                    # 若目標欄位已有內容（例如 world_setting 併入 background），以換行附加保留資訊
                    data[new_key] = f"{cur_val}\n{old_val}"

    for f_def in fields:
        k = f_def["key"]
        if k not in data:
            data[k] = ""
            changed = True

    # 確保系統保留鍵存在
    data.setdefault("id", "")
    data.setdefault("name", "")
    if entity_type == "character":
        data.setdefault("first_message", "")

    # 清理不再屬於 schema 也不屬於系統鍵的殘留空鍵
    sys_keys = set(section.get("system_keys", []))
    allowed = sys_keys | valid_keys
    for k in list(data.keys()):
        if k not in allowed and not str(data[k]).strip():
            del data[k]
            changed = True

    return data, changed


def build_fields_block(entity_data: dict | None, entity_type: str, schemas: dict) -> str:
    """將實體的非空動態欄位依 schema 定義順序組裝為「- 標籤：內容」區塊"""
    if not entity_data:
        return ""
    fields = schemas.get(entity_type, {}).get("fields", [])
    lines = []
    for f_def in fields:
        key = f_def.get("key", "")
        label = f_def.get("label", key)
        val = str(entity_data.get(key, "") or "").strip()
        if val:
            lines.append(f"- {label}：{val}")
    return "\n".join(lines)


def safe_render_template(template: str, variables: dict[str, str]) -> str:
    """安全替換 {var_name} 佔位符：未定義或缺失變數替換為空字串，絕不拋出 KeyError"""
    def _replacer(match: re.Match) -> str:
        key = match.group(1)
        val = variables.get(key, "")
        return "" if val is None else str(val)

    return _PLACEHOLDER_PATTERN.sub(_replacer, template)


def build_template_variables(
    npc_char: dict | None,
    player_char: dict | None,
    player_name: str,
    scene: dict | None,
    nsfw_mode: bool,
    summary: str,
    schemas: dict,
    prompts: dict
) -> dict[str, str]:
    """建立完整的雙軌模板變數映射表（區塊變數 + 單一欄位變數）"""
    npc_data = npc_char or {}
    player_data = player_char or {}
    scene_data = scene or {}

    npc_name = str(npc_data.get("name", "角色") or "角色")
    resolved_player_name = (
        str(player_name).strip()
        or str(player_data.get("name", "")).strip()
        or "旅人"
    )
    scene_name = str(scene_data.get("name", "未知場景") or "未知場景")

    npc_fields_block = build_fields_block(npc_data, "character", schemas)
    player_fields_block = build_fields_block(player_data, "character", schemas)
    scene_fields_block = build_fields_block(scene_data, "scene", schemas)

    vars_map: dict[str, str] = {
        "npc_name": npc_name,
        "npc_fields_block": npc_fields_block,
        "player_name": resolved_player_name,
        "player_fields_block": player_fields_block,
        "scene_name": scene_name,
        "scene_fields_block": scene_fields_block,
        "summary": str(summary or "").strip(),
    }

    # 註冊單一欄位佔位符：{npc_<key>}、{player_<key>}、{scene_<key>}
    for f_def in schemas.get("character", {}).get("fields", []):
        k = f_def["key"]
        vars_map[f"npc_{k}"] = str(npc_data.get(k, "") or "").strip()
        vars_map[f"player_{k}"] = str(player_data.get(k, "") or "").strip()

    for f_def in schemas.get("scene", {}).get("fields", []):
        k = f_def["key"]
        vars_map[f"scene_{k}"] = str(scene_data.get(k, "") or "").strip()

    # 渲染子段落（player_section、rules_text、nsfw_text、summary_section）
    if player_char and player_fields_block:
        vars_map["player_section"] = safe_render_template(
            prompts.get("player_with_card", ""), vars_map
        ).strip()
    else:
        vars_map["player_section"] = safe_render_template(
            prompts.get("player_without_card", ""), vars_map
        ).strip()

    vars_map["rules_text"] = safe_render_template(
        prompts.get("rules_text", ""), vars_map
    ).strip()

    nsfw_raw = (
        prompts.get("nsfw_enabled_text", "")
        if nsfw_mode
        else prompts.get("nsfw_disabled_text", "")
    )
    vars_map["nsfw_text"] = safe_render_template(nsfw_raw, vars_map).strip()

    if vars_map["summary"]:
        vars_map["summary_section"] = safe_render_template(
            prompts.get("summary_template", ""), vars_map
        )
    else:
        vars_map["summary_section"] = ""

    return vars_map


def get_available_variable_names(schemas: dict | None = None) -> list[str]:
    """取得所有可用變數名稱清單（含大括號），供 Debug 模式與提示詞編輯器顯示"""
    if schemas is None:
        schemas = load_schemas()

    names = [
        "{npc_name}",
        "{npc_fields_block}",
        "{player_name}",
        "{player_fields_block}",
        "{player_section}",
        "{scene_name}",
        "{scene_fields_block}",
        "{rules_text}",
        "{nsfw_text}",
        "{summary}",
        "{summary_section}",
    ]

    for f_def in schemas.get("character", {}).get("fields", []):
        names.append(f"{{npc_{f_def['key']}}}")
    for f_def in schemas.get("character", {}).get("fields", []):
        names.append(f"{{player_{f_def['key']}}}")
    for f_def in schemas.get("scene", {}).get("fields", []):
        names.append(f"{{scene_{f_def['key']}}}")

    return names