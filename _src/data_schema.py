import copy
import json
import re
from pathlib import Path
from sys_config import SCENARIOS_DIR, DEFAULT_PROMPTS_PATH
from data_templates import (
    get_default_schema_scene,
    get_default_schema_char,
    get_default_prompts,
    ensure_default_data,
)

_PLACEHOLDER_PATTERN = re.compile(r"\{([a-zA-Z0-9_]+)\}")


def _scenario_dir(scenario_id: str) -> Path:
    return SCENARIOS_DIR / scenario_id


def _load_json_utf8_sig(path: Path) -> dict:
    with open(path, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"JSON 根節點必須為物件：{path}")
    return data


def _save_json_utf8(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)


# === 劇本專屬 Schema 讀寫 ===

def load_scenario_schema_scene(scenario_id: str) -> dict:
    """讀取指定劇本的 schema_scene.json，缺失時自動補齊極簡預設結構"""
    s_dir = _scenario_dir(scenario_id)
    path = s_dir / "schema_scene.json"
    default = get_default_schema_scene()
    if not path.exists():
        if s_dir.exists():
            _save_json_utf8(path, default)
        return default

    data = _load_json_utf8_sig(path)
    data.setdefault("system_keys", default["system_keys"])
    data.setdefault("fields", default["fields"])
    data.setdefault("legacy_aliases", default["legacy_aliases"])
    return data


def save_scenario_schema_scene(scenario_id: str, schema_scene: dict) -> None:
    _save_json_utf8(_scenario_dir(scenario_id) / "schema_scene.json", schema_scene)


def load_scenario_schema_char(scenario_id: str) -> dict:
    """讀取指定劇本的 schema_char.json，缺失時自動補齊極簡預設結構"""
    s_dir = _scenario_dir(scenario_id)
    path = s_dir / "schema_char.json"
    default = get_default_schema_char()
    if not path.exists():
        if s_dir.exists():
            _save_json_utf8(path, default)
        return default

    data = _load_json_utf8_sig(path)
    data.setdefault("system_keys", default["system_keys"])
    data.setdefault("fields", default["fields"])
    data.setdefault("legacy_aliases", default["legacy_aliases"])
    return data


def save_scenario_schema_char(scenario_id: str, schema_char: dict) -> None:
    _save_json_utf8(_scenario_dir(scenario_id) / "schema_char.json", schema_char)


def load_scenario_schemas(scenario_id: str) -> dict:
    """回傳整合格式 {"character": schema_char, "scene": schema_scene}"""
    return {
        "character": load_scenario_schema_char(scenario_id),
        "scene": load_scenario_schema_scene(scenario_id),
    }


def reset_scenario_schemas_to_default(scenario_id: str) -> dict:
    s_char = get_default_schema_char()
    s_scene = get_default_schema_scene()
    save_scenario_schema_char(scenario_id, s_char)
    save_scenario_schema_scene(scenario_id, s_scene)
    return {"character": s_char, "scene": s_scene}


# === 全局與劇本繼承式 Prompt 讀寫 ===

def load_default_prompts() -> dict:
    """熱重載讀取 data/default_prompts.json，缺失時自動建立"""
    if not DEFAULT_PROMPTS_PATH.exists():
        ensure_default_data()
    data = _load_json_utf8_sig(DEFAULT_PROMPTS_PATH)
    default = get_default_prompts()
    for k, v in default.items():
        data.setdefault(k, v)
    return data


def save_default_prompts(prompts: dict) -> None:
    _save_json_utf8(DEFAULT_PROMPTS_PATH, prompts)


def has_scenario_prompt_override(scenario_id: str) -> bool:
    return (_scenario_dir(scenario_id) / "prompts.json").exists()


def load_effective_prompts(scenario_id: str | None = None) -> dict:
    """
    載入有效 Prompt 模板：
    - 以 data/default_prompts.json 為基底
    - 若指定劇本存在 prompts.json，則以劇本設定覆寫對應鍵值（缺漏鍵自動繼承全局預設）
    """
    effective = load_default_prompts()
    if scenario_id:
        override_path = _scenario_dir(scenario_id) / "prompts.json"
        if override_path.exists():
            override_data = _load_json_utf8_sig(override_path)
            for k, v in override_data.items():
                if v is not None:
                    effective[k] = v
    return effective


def save_scenario_prompts(scenario_id: str, prompts: dict) -> None:
    _save_json_utf8(_scenario_dir(scenario_id) / "prompts.json", prompts)


def clear_scenario_prompts_override(scenario_id: str) -> dict:
    """移除劇本專屬 prompts.json，恢復完全繼承全局 default_prompts.json"""
    override_path = _scenario_dir(scenario_id) / "prompts.json"
    override_path.unlink(missing_ok=True)
    return load_default_prompts()


# === 資料遷移與變數組裝引擎 ===

def migrate_entity_data(
    raw_data: dict,
    schema_section: dict,
    entity_type: str = "character",
) -> tuple[dict, bool]:
    """
    依單一實體的 Schema 定義自動遷移舊版欄位，並補齊缺失的動態欄位。
    回傳 (遷移後的資料字典, 是否有發生變更)
    """
    aliases: dict[str, str] = schema_section.get("legacy_aliases", {})
    fields: list[dict] = schema_section.get("fields", [])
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
                    data[new_key] = f"{cur_val}\n{old_val}"

    for f_def in fields:
        k = f_def["key"]
        if k not in data:
            data[k] = ""
            changed = True

    data.setdefault("id", "")
    data.setdefault("name", "")
    if entity_type == "character":
        data.setdefault("first_message", "")
    elif entity_type == "scene":
        data.setdefault("opening_override", "")

    sys_keys = set(schema_section.get("system_keys", []))
    allowed = sys_keys | valid_keys
    for k in list(data.keys()):
        if k not in allowed and not str(data[k]).strip():
            del data[k]
            changed = True

    return data, changed


def build_fields_block(entity_data: dict | None, schema_section: dict) -> str:
    """將實體的非空動態欄位依 schema 定義順序組裝為「- 標籤：內容」區塊"""
    if not entity_data:
        return ""
    fields = schema_section.get("fields", [])
    lines: list[str] = []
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
    schema_char: dict,
    schema_scene: dict,
    prompts: dict,
) -> dict[str, str]:
    """
    建立完整的雙軌模板變數映射表（區塊變數 + 單一欄位變數）。
    當 nsfw_mode=False 時，nsfw_text 嚴格為空字串 ""，不注入任何分級限制字眼。
    """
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

    npc_fields_block = build_fields_block(npc_data, schema_char)
    player_fields_block = build_fields_block(player_data, schema_char)
    scene_fields_block = build_fields_block(scene_data, schema_scene)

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
    for f_def in schema_char.get("fields", []):
        k = f_def["key"]
        vars_map[f"npc_{k}"] = str(npc_data.get(k, "") or "").strip()
        vars_map[f"player_{k}"] = str(player_data.get(k, "") or "").strip()

    for f_def in schema_scene.get("fields", []):
        k = f_def["key"]
        vars_map[f"scene_{k}"] = str(scene_data.get(k, "") or "").strip()

    # 渲染子段落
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

    # NSFW 關閉時完全不注入分級限制文字
    if nsfw_mode:
        vars_map["nsfw_text"] = safe_render_template(
            prompts.get("nsfw_enabled_text", ""), vars_map
        ).strip()
    else:
        vars_map["nsfw_text"] = ""

    if vars_map["summary"]:
        vars_map["summary_section"] = safe_render_template(
            prompts.get("summary_template", ""), vars_map
        ).strip()
    else:
        vars_map["summary_section"] = ""

    return vars_map


def render_system_prompt(prompts: dict, variables: dict[str, str]) -> str:
    """渲染 system_template 並自動清理多餘連續空行（超過兩個換行壓縮為兩個）"""
    raw = safe_render_template(prompts.get("system_template", ""), variables)
    return re.sub(r"\n{3,}", "\n\n", raw).strip()


def get_available_variable_names(
    schema_char: dict | None = None,
    schema_scene: dict | None = None,
    scenario_id: str = "gray_harbor",
) -> list[str]:
    """取得所有可用變數名稱清單（含大括號），供 Debug 模式與提示詞編輯器顯示"""
    if schema_char is None:
        schema_char = load_scenario_schema_char(scenario_id)
    if schema_scene is None:
        schema_scene = load_scenario_schema_scene(scenario_id)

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

    for f_def in schema_char.get("fields", []):
        names.append(f"{{npc_{f_def['key']}}}")
    for f_def in schema_char.get("fields", []):
        names.append(f"{{player_{f_def['key']}}}")
    for f_def in schema_scene.get("fields", []):
        names.append(f"{{scene_{f_def['key']}}}")

    return names