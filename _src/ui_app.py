import copy
import threading
from tkinter import messagebox, simpledialog
import customtkinter as ctk

from sys_config import load_settings, save_settings, load_catalog, get_active_profile
from eng_server import is_server_running, ensure_llama_server_ready, stop_llama_server
from llm_client import estimate_tokens, build_prompt_messages, stream_chat_completion
from data_schema import (
    load_scenario_schema_scene,
    load_scenario_schema_char,
)
from data_store import (
    list_scenarios,
    load_scenario_scene,
    list_scenario_characters,
    load_scenario_character,
    get_character_card_path,
    save_session,
)
from ui_theme import register_font_listener, unregister_font_listener
from ui_app_sidebar import AppSidebar
from ui_app_chat import AppChatArea
from ui_app_rightbar import AppRightbar, NO_PLAYER_CARD_LABEL
from ui_app_bottombar import AppBottombar
from ui_sys_dialog import SystemManagerDialog
from ui_dialogs_main import (
    ScenarioSelectorDialog,
    SaveManagerDialog,
    CharacterDetailDialog,
    AppearanceDialog,
)
from ui_workshop_menu import WorkshopMenuDialog


class AIGameApp(ctk.CTk):
    """主視窗總控（v0.2.0 四欄式工作區）：協調左欄、中欄、右欄、下欄與非同步推論生命週期"""

    def __init__(self) -> None:
        super().__init__()

        cfg = load_settings()
        proj = cfg.get("Project", {})
        game_cfg = cfg.get("GameConfig", {})

        self.title(f"{proj.get('Name', 'LoreBox')} v{proj.get('Version', '0.2.0')}")
        self.geometry("1280x800")
        self.minsize(1080, 680)

        # 劇本與角色狀態
        self.active_scenario_id: str = str(game_cfg.get("ActiveScenario", "gray_harbor") or "gray_harbor")
        self.char_list: list[tuple[str, dict]] = []
        self.current_scene: dict | None = None
        self.current_schema_scene: dict | None = None
        self.current_schema_char: dict | None = None

        self.selected_npc_id: str = str(game_cfg.get("ActiveNpcId", "") or "")
        self.selected_player_id: str = str(game_cfg.get("ActivePlayerId", "") or "")

        # 實際開局鎖定後的角色實體
        self.current_char: dict | None = None
        self.current_player_char: dict | None = None
        self.session_active: bool = False

        self.custom_player_name: str = str(game_cfg.get("PlayerName", "旅人") or "旅人")
        self.player_name: str = self.custom_player_name
        self.nsfw_mode: bool = bool(game_cfg.get("NSFWMode", False))
        self.debug_mode: bool = bool(game_cfg.get("DebugMode", False))

        self.summary: str = ""
        self.history: list[dict] = []

        # 非同步推論與定時器狀態
        self.is_busy: bool = False
        self.stop_event = threading.Event()
        self._thinking_active: bool = False
        self._status_poll_job: str | None = None

        self._build_layout()
        register_font_listener(self._on_font_updated)

        self._load_scenario_context(self.active_scenario_id, reset_session=False)
        self._update_mode_hints()
        self._start_status_poller()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_layout(self) -> None:
        # 四欄網格配置：Row 0 為左/中/右三欄，Row 1 為橫跨底部的下欄
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_columnconfigure(2, weight=0)
        self.grid_rowconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=0)

        # 1. 左欄（劇本狀況、開始/存讀檔、NSFW/Debug、三大獨立入口）
        self.sidebar = AppSidebar(
            master=self,
            nsfw_mode=self.nsfw_mode,
            debug_mode=self.debug_mode,
            on_change_scenario=self.on_change_scenario,
            on_start=self.on_start_session,
            on_save=self.on_save_session,
            on_load_dialog=self.on_load_dialog,
            on_toggle_nsfw=self.on_toggle_nsfw,
            on_toggle_debug=self.on_toggle_debug,
            on_open_appearance=self.on_open_appearance,
            on_open_workshop=self.on_open_workshop,
            on_open_env_settings=self.on_open_env_settings,
        )
        self.sidebar.grid(row=0, column=0, sticky="nsew", padx=(8, 4), pady=(8, 4))

        # 2. 中欄（純淨故事發展區、重骰/撤回、對話輸入列）
        self.chat_area = AppChatArea(
            master=self,
            on_send=self.on_send_message,
            on_stop=self.on_stop_generation,
            on_retry=self.on_retry_last,
            on_undo=self.on_undo_turn,
        )
        self.chat_area.grid(row=0, column=1, sticky="nsew", padx=4, pady=(8, 4))

        # 3. 右欄（玩家角色、NPC 角色、開局鎖定、詳情按鈕、未來擴充預留區）
        self.rightbar = AppRightbar(
            master=self,
            on_player_changed=self._on_player_dropdown_changed,
            on_npc_changed=self._on_npc_dropdown_changed,
            on_rename_player=self.on_rename_player,
            on_view_character=self.on_view_character,
        )
        self.rightbar.grid(row=0, column=2, sticky="nsew", padx=(4, 8), pady=(8, 4))

        # 4. 下欄（橫跨底部：推論引擎與模型狀態 + 啟動/關閉引擎按鈕）
        self.bottombar = AppBottombar(
            master=self,
            on_engine_state_changed=self._on_bottombar_engine_changed,
        )
        self.bottombar.grid(row=1, column=0, columnspan=3, sticky="ew", padx=8, pady=(0, 8))

    # === 字型與狀態列同步 ===

    def _on_font_updated(self) -> None:
        if not self.winfo_exists():
            return
        self.sidebar.apply_fonts()
        self.chat_area.apply_fonts()
        self.rightbar.apply_fonts()
        self.bottombar.apply_fonts()

    def _start_status_poller(self) -> None:
        """每 3 秒定時刷新下欄引擎與模型狀態"""
        def _tick() -> None:
            if not self.winfo_exists():
                return
            self.bottombar.refresh_status()
            self._status_poll_job = self.after(3000, _tick)

        self._status_poll_job = self.after(3000, _tick)

    def _on_bottombar_engine_changed(self, ok: bool, msg: str) -> None:
        if not ok and msg:
            self.chat_area.append_text(f"[系統] {msg}\n\n")

    def _update_mode_hints(self) -> None:
        hints = []
        if self.nsfw_mode:
            hints.append("NSFW ON")
        if self.debug_mode:
            hints.append("DEBUG 預覽模式")
        self.chat_area.set_mode_hint("  |  ".join(hints))

    # === 劇本隔離載入與右欄角色同步 ===

    def _load_scenario_context(self, scenario_id: str, reset_session: bool = True) -> None:
        scenarios = list_scenarios()
        if not scenarios:
            self.current_scene = None
            self.current_schema_scene = None
            self.current_schema_char = None
            self.char_list = []
            self.sidebar.update_scenario_status(None, None)
            self.rightbar.set_npc_options(["無可用角色卡"], "無可用角色卡", enabled=False)
            self.rightbar.update_npc_display(None, None)
            return

        valid_ids = {sid for sid, _ in scenarios}
        if scenario_id not in valid_ids:
            scenario_id = scenarios[0][0]

        self.active_scenario_id = scenario_id
        self.current_scene = load_scenario_scene(scenario_id)
        self.current_schema_scene = load_scenario_schema_scene(scenario_id)
        self.current_schema_char = load_scenario_schema_char(scenario_id)
        self.char_list = list_scenario_characters(scenario_id)

        # 更新左欄劇本狀況卡片
        self.sidebar.update_scenario_status(self.current_scene, self.current_schema_scene)

        # 更新右欄角色選單
        if self.char_list:
            char_labels = [f"{c.get('name', cid)} ({cid})" for cid, c in self.char_list]

            # 解析預設選中的 NPC
            npc_idx = next(
                (i for i, (cid, _) in enumerate(self.char_list) if cid == self.selected_npc_id),
                0,
            )
            self.selected_npc_id = self.char_list[npc_idx][0]
            self.rightbar.set_npc_options(char_labels, char_labels[npc_idx], enabled=True)

            # 解析預設選中的玩家角色卡
            player_labels = [NO_PLAYER_CARD_LABEL] + char_labels
            p_selected_label = NO_PLAYER_CARD_LABEL
            matched_p_id = ""
            for idx, (cid, _) in enumerate(self.char_list):
                if cid == self.selected_player_id:
                    p_selected_label = char_labels[idx]
                    matched_p_id = cid
                    break
            self.selected_player_id = matched_p_id
            self.rightbar.set_player_options(player_labels, p_selected_label)
        else:
            self.selected_npc_id = ""
            self.selected_player_id = ""
            self.rightbar.set_npc_options(["此劇本尚無角色卡"], "此劇本尚無角色卡", enabled=False)
            self.rightbar.set_player_options([NO_PLAYER_CARD_LABEL], NO_PLAYER_CARD_LABEL)

        if reset_session:
            self.session_active = False
            self.current_char = None
            self.current_player_char = None
            self.summary = ""
            self.history = []
            self.rightbar.set_session_locked(False)
            self.chat_area.clear_text()
            self.chat_area.set_input_placeholder("請先在左欄點擊「開始劇本」或「讀取進度」...")

        self._sync_rightbar_character_cards(persist_settings=True)
        self._refresh_action_states()

    def _sync_rightbar_character_cards(self, persist_settings: bool = False) -> None:
        """依據目前選中的玩家角色與 NPC 更新右欄頭像與名稱顯示"""
        # 1. 玩家角色
        if self.selected_player_id and any(cid == self.selected_player_id for cid, _ in self.char_list):
            p_data = load_scenario_character(self.active_scenario_id, self.selected_player_id)
            p_png = get_character_card_path(self.active_scenario_id, self.selected_player_id)
            self.player_name = str(p_data.get("name", "")).strip() or self.custom_player_name
            if self.session_active:
                self.current_player_char = p_data
            self.rightbar.update_player_display(self.player_name, p_data, p_png)
        else:
            self.selected_player_id = ""
            self.player_name = self.custom_player_name
            if self.session_active:
                self.current_player_char = None
            self.rightbar.update_player_display(self.player_name, None, None)

        # 2. NPC 角色
        if self.selected_npc_id and any(cid == self.selected_npc_id for cid, _ in self.char_list):
            n_data = load_scenario_character(self.active_scenario_id, self.selected_npc_id)
            n_png = get_character_card_path(self.active_scenario_id, self.selected_npc_id)
            if self.session_active:
                self.current_char = n_data
            self.rightbar.update_npc_display(n_data, n_png)
        else:
            self.rightbar.update_npc_display(None, None)

        if persist_settings:
            cfg = load_settings()
            cfg["GameConfig"]["ActiveScenario"] = self.active_scenario_id
            cfg["GameConfig"]["ActiveNpcId"] = self.selected_npc_id
            cfg["GameConfig"]["ActivePlayerId"] = self.selected_player_id
            save_settings(cfg)

    def _on_player_dropdown_changed(self, selected_label: str) -> None:
        if self.session_active or self.is_busy:
            return
        if not selected_label or selected_label == NO_PLAYER_CARD_LABEL:
            self.selected_player_id = ""
        else:
            self.selected_player_id = next(
                (cid for cid, c in self.char_list if f"{c.get('name', cid)} ({cid})" == selected_label),
                "",
            )
        self._sync_rightbar_character_cards(persist_settings=True)

    def _on_npc_dropdown_changed(self, selected_label: str) -> None:
        if self.session_active or self.is_busy:
            return
        self.selected_npc_id = next(
            (cid for cid, c in self.char_list if f"{c.get('name', cid)} ({cid})" == selected_label),
            self.selected_npc_id,
        )
        self._sync_rightbar_character_cards(persist_settings=True)

    def _can_retry(self) -> bool:
        return bool(self.history and self.history[-1].get("role") == "assistant" and len(self.history) >= 2)

    def _can_undo(self) -> bool:
        # 嚴格保護開局第一句開場白（index 0）不被撤回：至少需有 開場白 + 1輪(user+assistant) = 3 則訊息
        return bool(len(self.history) >= 3 and self.history[-1].get("role") == "assistant")

    def _refresh_action_states(self) -> None:
        has_chars = bool(self.char_list)
        self.sidebar.set_busy_state(self.is_busy, self.session_active, has_chars)
        self.chat_area.set_busy_state(
            busy=self.is_busy,
            has_active_session=self.session_active,
            can_retry=self._can_retry(),
            can_undo=self._can_undo(),
        )
        self.rightbar.set_busy_state(self.is_busy)

    def _set_busy_state(self, busy: bool) -> None:
        self.is_busy = busy
        self._refresh_action_states()

    # === 模式開關（含關閉 Debug 自動啟動引擎關鍵行為） ===

    def on_toggle_nsfw(self, enabled: bool) -> None:
        self.nsfw_mode = enabled
        cfg = load_settings()
        cfg["GameConfig"]["NSFWMode"] = enabled
        save_settings(cfg)
        self._update_mode_hints()
        state_str = "開啟 (NSFW ON)" if enabled else "關閉 (無分級限制注入)"
        self.chat_area.append_text(f"[系統] NSFW 模式已切換為：{state_str}\n\n")

    def on_toggle_debug(self, enabled: bool) -> None:
        was_debug = self.debug_mode
        self.debug_mode = enabled
        cfg = load_settings()
        cfg["GameConfig"]["DebugMode"] = enabled
        save_settings(cfg)
        self._update_mode_hints()

        if enabled:
            self.chat_area.append_text(
                "[系統] Debug 模式已開啟（跳過推論引擎，直接預覽完整組裝 Prompt 與 Token 統計）\n\n"
            )
            return

        self.chat_area.append_text("[系統] Debug 模式已關閉（切換為正常 LLM 推論模式）\n\n")
        # 關鍵行為：當玩家手動將 Debug 模式從 ON 切換為 OFF 時，若推論引擎未運行，自動在背景啟動
        if was_debug and not is_server_running():
            self.chat_area.append_text("[系統] 偵測到推論引擎尚未運行，正在背景自動啟動...\n\n")
            self.bottombar.start_engine_async(reason_prefix="[退出 Debug 自動熱機] ")

    # === 劇本開始、存檔、讀檔還原、重骰與撤回 ===

    def on_start_session(self) -> None:
        if self.is_busy or not self.char_list:
            return

        if not self.selected_npc_id:
            self.selected_npc_id = self.char_list[0][0]

        self._sync_rightbar_character_cards(persist_settings=True)

        # Debug 模式：跳過推論引擎啟動，直接開局並鎖定角色選單
        if self.debug_mode:
            self._initialize_new_session(skip_server=True)
            self._render_debug_inspector(stage_label="開始劇本初始化")
            return

        self._set_busy_state(True)
        self.chat_area.clear_text()
        self.chat_area.append_text("[系統] 正在檢查並啟動推論引擎，請稍候...\n")

        def worker() -> None:
            ok, msg = ensure_llama_server_ready(
                on_status=lambda s: self.after(0, lambda m=s: self.bottombar.set_transient_message(m))
            )
            self.after(0, lambda: self._on_engine_ready_for_start(ok, msg))

        threading.Thread(target=worker, daemon=True).start()

    def _on_engine_ready_for_start(self, ok: bool, msg: str) -> None:
        self.bottombar.refresh_status()
        if not ok:
            self.chat_area.append_text(f"[錯誤] {msg}\n")
            self._set_busy_state(False)
            messagebox.showwarning("引擎未就緒", msg, parent=self)
            return

        self._initialize_new_session(skip_server=False)

    def _initialize_new_session(self, skip_server: bool) -> None:
        npc_char = load_scenario_character(self.active_scenario_id, self.selected_npc_id)
        player_char = (
            load_scenario_character(self.active_scenario_id, self.selected_player_id)
            if self.selected_player_id
            else None
        )
        scene_data = load_scenario_scene(self.active_scenario_id)

        self.current_scene = scene_data
        self.current_char = npc_char
        self.current_player_char = player_char
        self.session_active = True
        self.summary = ""
        self.history = []

        # 鎖定右欄玩家與 NPC 下拉選單，確保整局人設一致
        self.rightbar.set_session_locked(True)

        npc_name = str(npc_char.get("name", "AI"))
        scene_name = str(scene_data.get("name", "未知劇本"))

        self.chat_area.clear_text()
        self.chat_area.append_text(f"=== 劇本：{scene_name}  |  互動角色：{npc_name}  |  玩家：{self.player_name} ===\n")
        if scene_data.get("location"):
            self.chat_area.append_text(f"地點：{scene_data.get('location')}\n")
        self.chat_area.append_text("=" * 68 + "\n\n")

        port = load_settings()["LlamaCpp"].get("Port", 8080)
        opening = self._resolve_opening_text(npc_char, scene_data, self.player_name)
        tok = int(len(opening) * 1.5) if skip_server else estimate_tokens(port, opening)
        self.history.append({
            "role": "assistant",
            "content": opening,
            "tokens": tok,
        })
        self.chat_area.append_text(f"{npc_name}：{opening}\n\n")

        self.chat_area.set_input_placeholder(f"以「{self.player_name}」的身分輸入對話或動作...")
        self._set_busy_state(False)
        self.chat_area.focus_input()

    def _on_scenario_chosen(self, scenario_id: str) -> None:
        """劇本選擇器確認回呼：切換劇本、重載角色選單並解除角色鎖定以便開新局"""
        if self.is_busy:
            return
        self.selected_npc_id = ""
        self.selected_player_id = ""
        self._load_scenario_context(scenario_id, reset_session=True)
        scene_name = str(self.current_scene.get("name", scenario_id)) if self.current_scene else scenario_id
        self.chat_area.append_text(f"[系統] 已切換至劇本「{scene_name}」，請確認右欄角色後點擊「開始劇本」。\n\n")

    def restore_saved_session_data(self, save_data: dict) -> None:
        """存檔管理視窗確認回呼：依據完整存檔字典切換劇本、還原場景快照與角色並鎖定下拉選單"""
        if self.is_busy or not isinstance(save_data, dict):
            return

        sid = str(save_data.get("scenario_id", self.active_scenario_id) or self.active_scenario_id)
        available_ids = {s_id for s_id, _ in list_scenarios()}
        if sid not in available_ids:
            messagebox.showerror(
                "無法載入存檔",
                f"找不到該存檔所屬的劇本資料夾「{sid}」，可能已被刪除或移動。",
                parent=self,
            )
            return

        npc_id = str(save_data.get("npc_char_id", "") or "")
        player_id = str(save_data.get("player_char_id", "") or "")
        saved_player_name = str(
            save_data.get("player_name", self.custom_player_name) or self.custom_player_name
        ).strip()

        self.selected_npc_id = npc_id
        self.selected_player_id = player_id
        if not player_id and saved_player_name:
            self.custom_player_name = saved_player_name

        # 載入目標劇本上下文並刷新右欄選單
        self._load_scenario_context(sid, reset_session=False)

        if not self.char_list:
            messagebox.showerror(
                "無法載入存檔",
                f"劇本「{sid}」內沒有任何可用角色卡。",
                parent=self,
            )
            return

        # 還原存檔當下的場景狀態快照
        snapshot = save_data.get("scene_state_snapshot")
        if isinstance(snapshot, dict) and snapshot:
            self.current_scene = copy.deepcopy(snapshot)
            self.sidebar.update_scenario_status(self.current_scene, self.current_schema_scene)

        # 還原並鎖定開局角色實體
        self.current_char = load_scenario_character(self.active_scenario_id, self.selected_npc_id)
        if self.selected_player_id and any(cid == self.selected_player_id for cid, _ in self.char_list):
            self.current_player_char = load_scenario_character(self.active_scenario_id, self.selected_player_id)
            self.player_name = str(self.current_player_char.get("name", "")).strip() or saved_player_name
        else:
            self.selected_player_id = ""
            self.current_player_char = None
            self.player_name = saved_player_name or self.custom_player_name

        self.summary = str(save_data.get("summary", "") or "")
        self.history = copy.deepcopy(save_data.get("history", []))
        self.session_active = True

        # 同步右欄顯示與 settings.json，並鎖定下拉選單
        self._sync_rightbar_character_cards(persist_settings=True)
        self.rightbar.set_session_locked(True)

        npc_name = str(self.current_char.get("name", "AI"))
        scene_name = str(self.current_scene.get("name", sid)) if self.current_scene else sid
        saved_at = str(save_data.get("saved_at", ""))

        self.chat_area.clear_text()
        header_info = f"=== [已讀取存檔] 劇本：{scene_name}  |  角色：{npc_name}  |  玩家：{self.player_name}"
        if saved_at:
            header_info += f"  ({saved_at})"
        self.chat_area.append_text(header_info + " ===\n")
        if self.current_scene and self.current_scene.get("location"):
            self.chat_area.append_text(f"地點：{self.current_scene.get('location')}\n")
        self.chat_area.append_text("=" * 68 + "\n\n")

        for m in self.history:
            speaker = self.player_name if m.get("role") == "user" else npc_name
            self.chat_area.append_text(f"{speaker}：{m.get('content', '')}\n\n")

        self.chat_area.set_input_placeholder(f"以「{self.player_name}」的身分繼續輸入對話或動作...")
        self._refresh_action_states()
        self.chat_area.focus_input()

    @staticmethod
    def _resolve_opening_text(npc_char: dict, scene_data: dict | None, player_name: str) -> str:
        """優先採用場景的 opening_override，否則使用 NPC 的 first_message，並替換 {player} 與 {scene_name}"""
        scene_name = str(scene_data.get("name", "未知場景")) if scene_data else "未知場景"
        override = str(scene_data.get("opening_override", "") or "").strip() if scene_data else ""
        raw_opening = override if override else str(npc_char.get("first_message", "你好。") or "你好。")
        return raw_opening.replace("{player}", player_name).replace("{scene_name}", scene_name)

    def on_send_message(self, user_text: str) -> None:
        """純粹對話與動作送出（完全移除 / 斜線指令攔截）"""
        if self.is_busy or not self.session_active or not self.current_char:
            return

        port = load_settings()["LlamaCpp"].get("Port", 8080)
        self.chat_area.append_text(f"{self.player_name}：{user_text}\n\n")
        tok = int(len(user_text) * 1.5) if self.debug_mode else estimate_tokens(port, user_text)
        self.history.append({
            "role": "user",
            "content": user_text,
            "tokens": tok,
        })
        self._refresh_action_states()

        if self.debug_mode:
            self._render_debug_inspector(stage_label="發送玩家訊息後")
            return

        self._trigger_ai_generation(rollback_user_on_fail=True)

    def _trigger_ai_generation(self, rollback_user_on_fail: bool) -> None:
        if not self.current_char:
            return

        cfg = load_settings()
        catalog = load_catalog()
        _, prof = get_active_profile(cfg, catalog)
        port = cfg["LlamaCpp"].get("Port", 8080)
        game_cfg = cfg.get("GameConfig", {})
        max_hist_tokens = prof.get("max_history_tokens", 4000)
        npc_name = str(self.current_char.get("name", "AI"))

        self.stop_event.clear()
        self._thinking_active = False
        self._set_busy_state(True)
        self.chat_area.append_text(f"{npc_name}：")

        msgs, _, _ = build_prompt_messages(
            npc_char=self.current_char,
            player_char=self.current_player_char,
            player_name=self.player_name,
            scene=self.current_scene,
            nsfw_mode=self.nsfw_mode,
            summary=self.summary,
            history=self.history,
            max_hist_tokens=max_hist_tokens,
            port=port,
            scenario_id=self.active_scenario_id,
        )

        def on_thinking_chunk(chunk: str) -> None:
            def ui_update() -> None:
                if not self._thinking_active:
                    self.chat_area.append_text("\n[思考中] ")
                    self._thinking_active = True
                self.chat_area.append_text(chunk)
            self.after(0, ui_update)

        def on_token_chunk(chunk: str) -> None:
            def ui_update() -> None:
                if self._thinking_active:
                    self.chat_area.append_text("\n[回覆] ")
                    self._thinking_active = False
                self.chat_area.append_text(chunk)
            self.after(0, ui_update)

        def on_err_msg(err: str) -> None:
            self.after(0, lambda: self.chat_area.append_text(f"\n[錯誤] {err}"))

        def worker() -> None:
            reply = stream_chat_completion(
                port=port,
                messages=msgs,
                game_cfg=game_cfg,
                on_token=on_token_chunk,
                on_thinking=on_thinking_chunk,
                on_error=on_err_msg,
                stop_event=self.stop_event,
            )
            self.after(0, lambda: self._on_generation_finished(reply, port, rollback_user_on_fail))

        threading.Thread(target=worker, daemon=True).start()

    def _on_generation_finished(self, reply: str, port: int, rollback_user_on_fail: bool) -> None:
        self.chat_area.append_text("\n\n")
        if reply:
            self.history.append({
                "role": "assistant",
                "content": reply,
                "tokens": estimate_tokens(port, reply),
            })
        else:
            if rollback_user_on_fail and self.history and self.history[-1]["role"] == "user":
                self.history.pop()
            self.chat_area.append_text("[系統] AI 未產生有效回覆（或已手動中斷）。\n\n")
        self._set_busy_state(False)
        self.chat_area.focus_input()

    def on_stop_generation(self) -> None:
        self.stop_event.set()

    def on_save_session(self) -> None:
        if not self.session_active or not self.current_char or self.is_busy:
            return
        scene_name = str(self.current_scene.get("name", self.active_scenario_id)) if self.current_scene else self.active_scenario_id
        player_char_id = str(self.current_player_char.get("id", "")) if self.current_player_char else ""
        fname = save_session(
            scenario_id=self.active_scenario_id,
            scenario_name=scene_name,
            npc_char=self.current_char,
            player_char_id=player_char_id,
            player_name=self.player_name,
            scene_state_snapshot=self.current_scene or {},
            summary=self.summary,
            history=self.history,
        )
        self.chat_area.append_text(f"[系統] 進度已儲存至：{fname}\n\n")

    def on_retry_last(self) -> None:
        """重骰：重新生成上一句 AI 回覆（保護第一句開場白不被當作可重骰回應）"""
        if not self.session_active or not self.current_char or self.is_busy:
            return
        if not self._can_retry():
            messagebox.showinfo("提示", "目前沒有可重骰的 AI 回覆。", parent=self)
            return

        self.history.pop()
        self._refresh_action_states()
        if self.debug_mode:
            self._render_debug_inspector(stage_label="重骰上句預覽")
            return
        self.chat_area.append_text("[系統] 正在重新生成上一句回覆...\n")
        self._trigger_ai_generation(rollback_user_on_fail=False)

    def on_undo_turn(self) -> None:
        """撤回：撤回上一輪完整對話（玩家發言 + AI 回覆），嚴格保護開局第一句開場白"""
        if not self.session_active or not self.current_char or self.is_busy:
            return
        if not self._can_undo():
            messagebox.showinfo("提示", "目前沒有可撤回的完整對話輪次（開局開場白受保護）。", parent=self)
            return

        self.history.pop()
        self.history.pop()
        self._refresh_action_states()
        self.chat_area.append_text("[系統] 已撤回上一輪對話。\n\n")

    def on_rename_player(self) -> None:
        if self.is_busy or self.session_active or self.selected_player_id:
            return
        new_name = simpledialog.askstring(
            "修改玩家名稱",
            "請輸入自訂玩家名稱：",
            initialvalue=self.custom_player_name,
            parent=self,
        )
        if new_name and new_name.strip():
            cleaned = new_name.strip()
            self.custom_player_name = cleaned
            self.player_name = cleaned
            cfg = load_settings()
            cfg["GameConfig"]["PlayerName"] = cleaned
            save_settings(cfg)
            self._sync_rightbar_character_cards(persist_settings=False)

    # === Debug 預覽檢視器 ===

    def _render_debug_inspector(self, stage_label: str) -> None:
        if not self.current_char:
            return

        cfg = load_settings()
        catalog = load_catalog()
        _, prof = get_active_profile(cfg, catalog)
        port = cfg["LlamaCpp"].get("Port", 8080)
        game_cfg = cfg.get("GameConfig", {})
        max_hist_tokens = prof.get("max_history_tokens", 4000)

        _, trimmed_history, debug_info = build_prompt_messages(
            npc_char=self.current_char,
            player_char=self.current_player_char,
            player_name=self.player_name,
            scene=self.current_scene,
            nsfw_mode=self.nsfw_mode,
            summary=self.summary,
            history=self.history,
            max_hist_tokens=max_hist_tokens,
            port=port,
            scenario_id=self.active_scenario_id,
        )

        tb = debug_info.get("token_breakdown", {})
        avail_vars = ", ".join(debug_info.get("available_variables", []))

        lines = [
            f"==================== [DEBUG 檢視：{stage_label}] ====================",
            "【1. 完整組裝 System Prompt】",
            debug_info.get("system_prompt", ""),
            "\n--------------------------------------------------------------------",
            f"【2. 裁剪後的對話歷史 ({debug_info.get('kept_turns', 0)} / {debug_info.get('total_turns', 0)} 則)】",
        ]
        for idx, m in enumerate(trimmed_history, 1):
            preview = m["content"].replace("\n", "\\n")
            lines.append(f"  {idx}. [{m['role']}] {preview}")

        lines.extend([
            "\n--------------------------------------------------------------------",
            "【3. 各區塊 Token 估算值】",
            f"  - System Prompt 總計 : {tb.get('system_total', 0)} tokens",
            f"    ├─ NPC 角色欄位    : {tb.get('npc_fields', 0)} tokens",
            f"    ├─ 場景設定欄位    : {tb.get('scene_fields', 0)} tokens",
            f"    ├─ 主角身分區塊    : {tb.get('player_section', 0)} tokens",
            f"    ├─ 規則與分級宣告  : {tb.get('rules_and_nsfw', 0)} tokens",
            f"    └─ 劇情記憶摘要    : {tb.get('summary', 0)} tokens",
            f"  - 保留對話歷史       : {tb.get('history_kept', 0)} / {tb.get('history_budget', max_hist_tokens)} tokens",
            f"  - 本次送出總估算     : {tb.get('prompt_total', 0)} tokens",
            "\n--------------------------------------------------------------------",
            "【4. 當前生成參數 (settings.json -> GameConfig)】",
            f"  - Temperature   : {game_cfg.get('Temperature', 0.85)}",
            f"  - TopP          : {game_cfg.get('TopP', 0.92)}",
            f"  - MinP          : {game_cfg.get('MinP', 0.05)}",
            f"  - RepeatPenalty : {game_cfg.get('RepeatPenalty', 1.12)}",
            f"  - MaxTokens     : {game_cfg.get('MaxTokens', 1536)}",
            f"  - NSFWMode      : {self.nsfw_mode}",
            "\n--------------------------------------------------------------------",
            "【5. 所有可用 {變數名稱} 參考清單】",
            f"  {avail_vars}",
            "====================================================================\n\n",
        ])

        self.chat_area.append_text("\n".join(lines))

    # === 四大輔助彈窗群與獨立功能視窗入口 ===

    def on_change_scenario(self) -> None:
        """開啟劇本選擇器彈窗 (ScenarioSelectorDialog)"""
        if self.is_busy:
            messagebox.showinfo("提示", "請等待目前任務完成後再更換劇本。", parent=self)
            return

        has_active_chat = bool(self.session_active and self.history)
        ScenarioSelectorDialog(
            master=self,
            current_scenario_id=self.active_scenario_id,
            on_selected=self._on_scenario_chosen,
            has_active_chat=has_active_chat,
        )

    def on_load_dialog(self) -> None:
        """開啟多筆存檔管理視窗 (SaveManagerDialog)"""
        if self.is_busy:
            messagebox.showinfo("提示", "請等待目前任務完成後再讀取進度。", parent=self)
            return

        has_active_chat = bool(self.session_active and self.history)
        SaveManagerDialog(
            master=self,
            current_scenario_id=self.active_scenario_id,
            on_load_save=self.restore_saved_session_data,
            has_active_chat=has_active_chat,
        )

    def on_view_character(self, char_data: dict) -> None:
        """開啟唯讀角色詳細資訊視窗 (CharacterDetailDialog)"""
        cid = str(char_data.get("id", "") or "")
        png_path = (
            get_character_card_path(self.active_scenario_id, cid)
            if (cid and not char_data.get("_is_custom_player"))
            else None
        )
        CharacterDetailDialog(
            master=self,
            char_data=char_data,
            scenario_id=self.active_scenario_id,
            png_path=png_path,
        )

    def on_open_appearance(self) -> None:
        """開啟介面外觀獨立視窗 (AppearanceDialog)"""
        AppearanceDialog(master=self)

    def on_open_workshop(self) -> None:
        """開啟自訂工坊入口選單視窗 (WorkshopMenuDialog)"""
        if self.is_busy:
            messagebox.showinfo("提示", "請等待目前任務完成後再開啟自訂工坊。", parent=self)
            return

        WorkshopMenuDialog(
            master=self,
            scenario_id=self.active_scenario_id,
            on_changed_callback=self._on_workshop_changed,
        )

    def _on_workshop_changed(self, target_scenario_id: str) -> None:
        """當自訂工坊任一編輯器儲存變更時，熱重載主視窗劇本狀態、角色下拉選單與頭像"""
        if target_scenario_id and target_scenario_id != self.active_scenario_id:
            if not self.session_active:
                self.selected_npc_id = ""
                self.selected_player_id = ""
                self._load_scenario_context(target_scenario_id, reset_session=False)
                return

        self._load_scenario_context(self.active_scenario_id, reset_session=False)

    def on_open_env_settings(self) -> None:
        """開啟既有環境設定視窗 (SystemManagerDialog)"""
        if self.is_busy:
            messagebox.showinfo("提示", "請等待目前任務完成後再開啟環境設定。", parent=self)
            return
        SystemManagerDialog(self, on_closed_callback=self.bottombar.refresh_status)

    def _on_close(self) -> None:
        if self.session_active and self.current_char and self.history:
            ans = messagebox.askyesnocancel("離開確認", "離開前是否儲存目前的對話進度？", parent=self)
            if ans is None:
                return
            if ans is True:
                scene_name = (
                    str(self.current_scene.get("name", self.active_scenario_id))
                    if self.current_scene
                    else self.active_scenario_id
                )
                player_char_id = str(self.current_player_char.get("id", "")) if self.current_player_char else ""
                save_session(
                    scenario_id=self.active_scenario_id,
                    scenario_name=scene_name,
                    npc_char=self.current_char,
                    player_char_id=player_char_id,
                    player_name=self.player_name,
                    scene_state_snapshot=self.current_scene or {},
                    summary=self.summary,
                    history=self.history,
                )

        if self._status_poll_job is not None:
            try:
                self.after_cancel(self._status_poll_job)
            except Exception:
                pass
        unregister_font_listener(self._on_font_updated)
        stop_llama_server()
        self.destroy()