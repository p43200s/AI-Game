import copy
import json
from pathlib import Path
from sys_config import SCENARIOS_DIR, DEFAULT_PROMPTS_PATH
from png_card import write_char_card_png

DEFAULT_SCHEMA_SCENE: dict = {
    "version": "0.2.0",
    "system_keys": ["id", "name", "opening_override"],
    "fields": [
        {"key": "time", "label": "時間", "multiline": False},
        {"key": "location", "label": "地點", "multiline": False},
        {"key": "world_rules", "label": "世界觀與規則", "multiline": True},
    ],
    "legacy_aliases": {},
}

DEFAULT_SCHEMA_CHAR: dict = {
    "version": "0.2.0",
    "system_keys": ["id", "name", "first_message"],
    "fields": [
        {"key": "title", "label": "身分稱號", "multiline": False},
        {"key": "appearance", "label": "外貌特徵", "multiline": True},
        {"key": "personality", "label": "性格特質", "multiline": True},
        {"key": "background", "label": "背景設定", "multiline": True},
    ],
    "legacy_aliases": {
        "persona": "personality",
        "world_setting": "background",
    },
}

DEFAULT_PROMPTS: dict = {
    "version": "0.2.0",
    "system_template": (
        "【角色設定：{npc_name}】\n"
        "{npc_fields_block}\n\n"
        "【當前場景：{scene_name}】\n"
        "{scene_fields_block}\n\n"
        "{player_section}\n\n"
        "{rules_text}\n\n"
        "{nsfw_text}"
        "{summary_section}"
    ),
    "player_with_card": (
        "【玩家角色設定：{player_name}】\n"
        "{player_fields_block}"
    ),
    "player_without_card": (
        "【玩家身分】\n"
        "玩家的名字是「{player_name}」，目前未套用額外主角設定卡，請依互動自然回應。"
    ),
    "rules_text": (
        "【核心互動規則】\n"
        "1. 你現在就是「{npc_name}」，請直接以第一人稱說出角色的台詞與動作，嚴禁輸出任何「分析意圖」、「執行回應」、「角色規劃」等後設大綱或旁白指令。\n"
        "2. 格式規範：使用 *星號* 描寫神態與動作，使用「引號」包覆說出口的台詞。每次回覆包含 1 段動作描寫與 1~2 句自然口語對話即可。\n"
        "3. 絕對不要代替「{player_name}」說話、做決定或代寫其動作。"
    ),
    "nsfw_enabled_text": (
        "【內容分級：成人無限制模式 (NSFW ON)】\n"
        "本劇本為虛構成人向創作，允許描寫成熟、暴力、黑暗或親密情感互動，無需進行道德說教或迴避。"
    ),
    "summary_template": "【先前劇情記憶摘要】\n{summary}",
}

DEFAULT_GRAY_HARBOR_SCENE: dict = {
    "id": "gray_harbor",
    "name": "灰港・迷霧提燈酒館",
    "opening_override": "",
    "time": "深秋雨夜，濃霧瀰漫的午夜時分",
    "location": "王國南方邊境港口小鎮「灰港」舊碼頭區・迷霧提燈酒館",
    "world_rules": (
        "劍與早期蒸汽機械並存的奇幻世界；邊境地帶缺乏帝國正規軍駐守，情報、走私與黑市交易在酒館暗處盛行。"
        "近期港口出現身穿舊式帝國審判官外骨骼的神秘男子，多股走私客也正在暗中囤積鐵鏽色礦石，小鎮暗流湧動。"
    ),
}

DEFAULT_ELENA_CHAR: dict = {
    "id": "elena",
    "name": "艾琳娜 (Elena)",
    "title": "邊境酒館「迷霧提燈」的情報販子",
    "appearance": "24歲，銀灰色短髮、琥珀色眼眸，穿著深色皮革旅人斗篷，腰間掛著一枚舊式黃銅懷錶。",
    "personality": "冷靜機敏、帶點慵懶的幽默感，習慣在對話中觀察對方的表情與小動作，信奉等價交換原則；說話簡潔俐落、語氣從容帶點玩味。",
    "background": "在王國邊境小鎮「灰港」的酒館「迷霧提燈」經營情報買賣，熟悉各路冒險者、走私客與帝國舊案的暗流。",
    "first_message": (
        "*雨滴敲打著酒館的彩繪玻璃窗，壁爐裡的木柴發出輕微的劈啪聲。"
        "坐在角落卡座的銀髮少女抬起眼簾，將面前的熱麥酒推向對面空位，指尖輕輕敲了敲桌面。*\n\n"
        "「外頭的霧可不小啊，{player}。看你的靴子沾滿了北境的紅泥——你是來買杯酒暖身子，還是來打聽某個不該問的名字？」"
    ),
}

DEFAULT_TRAVELER_CHAR: dict = {
    "id": "traveler",
    "name": "北境獵人",
    "title": "越過霜脊山脈的異鄉追蹤者",
    "appearance": "身披風乾防水狼皮斗篷，長靴沾滿北境紅泥，腰際配戴銀紋狩獵短刀與舊式左輪。",
    "personality": "沉默寡言、警覺性極高，習慣先觀察環境出口與對方手部動作再開口，言簡意賅、直奔主題。",
    "background": "長年受雇於北境邊防哨站追蹤失蹤者與危險異獸，近期循著一條線索南下抵達灰港。",
    "first_message": "",
}


def get_default_schema_scene() -> dict:
    return copy.deepcopy(DEFAULT_SCHEMA_SCENE)


def get_default_schema_char() -> dict:
    return copy.deepcopy(DEFAULT_SCHEMA_CHAR)


def get_default_prompts() -> dict:
    return copy.deepcopy(DEFAULT_PROMPTS)


def get_default_scenario_bundle() -> tuple[dict, dict, dict, dict, dict]:
    """回傳預設範例劇本完整資料：(scene, schema_scene, schema_char, elena_char, traveler_char)"""
    return (
        copy.deepcopy(DEFAULT_GRAY_HARBOR_SCENE),
        get_default_schema_scene(),
        get_default_schema_char(),
        copy.deepcopy(DEFAULT_ELENA_CHAR),
        copy.deepcopy(DEFAULT_TRAVELER_CHAR),
    )


def _write_json_if_missing(path: Path, data: dict) -> None:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=4)


def ensure_default_data() -> None:
    """
    確保全局預設 Prompt 與預設範例劇本 gray_harbor 完整存在（不覆蓋既有檔案）。
    預設角色會自動封裝為內嵌 chara metadata 的 PNG 角色卡：
    - data/scenarios/gray_harbor/char_elena.png
    - data/scenarios/gray_harbor/char_traveler.png
    """
    _write_json_if_missing(DEFAULT_PROMPTS_PATH, get_default_prompts())

    # 僅在尚未建立任何劇本目錄時，自動建立預設範例劇本 gray_harbor
    existing_scenarios = [p for p in SCENARIOS_DIR.iterdir() if p.is_dir()] if SCENARIOS_DIR.exists() else []
    gray_dir = SCENARIOS_DIR / "gray_harbor"

    if not existing_scenarios or gray_dir.exists():
        scene, s_scene, s_char, elena, traveler = get_default_scenario_bundle()
        gray_dir.mkdir(parents=True, exist_ok=True)

        _write_json_if_missing(gray_dir / "scene.json", scene)
        _write_json_if_missing(gray_dir / "schema_scene.json", s_scene)
        _write_json_if_missing(gray_dir / "schema_char.json", s_char)

        elena_png = gray_dir / "char_elena.png"
        if not elena_png.exists() and not (gray_dir / "char_elena.json").exists():
            write_char_card_png(elena_png, elena, default_hex_color="#2B3A4A")

        traveler_png = gray_dir / "char_traveler.png"
        if not traveler_png.exists() and not (gray_dir / "char_traveler.json").exists():
            write_char_card_png(traveler_png, traveler, default_hex_color="#35424A")