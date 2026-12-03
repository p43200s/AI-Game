import threading
from tkinter import messagebox, simpledialog
import customtkinter as ctk

from sys_config import load_settings, save_settings, load_catalog, get_active_profile
from eng_server import get_engine_status, get_model_status, ensure_llama_server_ready, stop_llama_server
from llm_client import estimate_tokens, build_prompt_messages, stream_chat_completion
from data_store import (
    list_characters, load_character,
    list_scenes, load_scene,
    save_session, load_latest_session,
)
from ui_theme import register_font_listener, unregister_font_listener
from ui_app_sidebar import AppSidebar
from ui_app_chat import AppChatArea
from ui_sys_dialog import SystemManagerDialog
from ui_editor_dialog import ScriptEditorDialog

NO_PLAYER_CARD_LABEL = "不套用角色卡（自訂名稱）"


class AIGameApp(ctk.CTk):
    """主視窗總控：協調側邊欄、對話區、劇本配置、Debug 預覽與非同步推論生命週期"""

    def __init__(self) -> None:
        super().__init__()

        cfg = load_settings()
        proj = cfg.get("Project", {})
        game_cfg = cfg.get("GameConfig", {})

        self.title(f"{proj.get('Name', 'LoreBox')} v{proj.get('Version', '0.1.0')}")
        self.geometry("1120x760")
        self.minsize(900, 640)

        # 遊戲與劇本狀態
        self.char_list: list[tuple[str, dict]] = []
        self.scene_list: list[tuple[str, dict]] = []
        self.current_char: dict | None = None
        self.current_scene: dict | None = None
        self.current_player_char: dict | None = None

        self.custom_player_name: str = game_cfg.get("PlayerName", "旅人")
        self.player_name: str = self.custom_player_name
        self.nsfw_mode: bool = bool(game_cfg.get("NSFWMode", False))
        self.debug_mode: bool = bool(game_cfg.get("DebugMode", False))

        self.summary: str = ""
        self.history: list[dict] = []

        # 非同步任務控制旗標
        self.is_busy: bool = False
        self.stop_event = threading.Event()
        self._thinking_active: bool = False

        self._build_layout()
        register_font_listener(self._on_font_updated)

        self._reload_script_options(sync_active_entities=False)
        self.refresh_status_bar()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_layout(self) -> None:
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.sidebar = AppSidebar(
            master=self,
            player_name=self.player_name,
            nsfw_mode=self.nsfw_mode,
            debug_mode=self.debug_mode,
            on_start=self.on_start_session,
            on_open_editor=self.on_open_editor,
            on_toggle_nsfw=self.on_toggle_nsfw,
            on_toggle_debug=self.on_toggle_debug,
            on_save=self.on_save_session,
            on_retry=self.on_retry_last,
            on_undo=self.on_undo_turn,
            on_rename=self.on_rename_player,
            on_open_sys=self.on_open_sys_manager,
            on_player_card_changed=self._on_player_card_dropdown_changed,
        )
        self.sidebar.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)

        self.chat_area = AppChatArea(
            master=self,
            on_send=self.on_send_message,
            on_stop=self.on_stop_generation,
        )
        self.chat_area.grid(row=0, column=1, sticky="nsew", padx=(0, 8), pady=8)

    def _on_font_updated(self) -> None:
        if not self.winfo_exists():
            return
        self.sidebar.apply_fonts()
        self.chat_area.apply_fonts()

    def refresh_status_bar(self) -> None:
        mode_tag = "  |  [DEBUG 預覽模式]" if self.debug_mode else ""
        self.chat_area.set_status(f"{get_engine_status()}  |  {get_model_status()}{mode_tag}")

    # === 劇本選項與即時同步 ===

    def _reload_script_options(self, sync_active_entities: bool = True) -> None:
        cfg = load_settings()
        game_cfg = cfg.get("GameConfig", {})

        # 1. 場景下拉選單
        self.scene_list = list_scenes()
        if self.scene_list:
            scene_labels = [f"{s.get('name', fname)} ({fname})" for fname, s in self.scene_list]
            active_scene = game_cfg.get("ActiveScene", "")
            s_idx = next(
                (i for i, (fn, _) in enumerate(self.scene_list) if fn == active_scene), 0
            )
            self.sidebar.set_scene_options(scene_labels, scene_labels[s_idx], enabled=True)
        else:
            self.sidebar.set_scene_options(["無可用場景卡"], "無可用場景卡", enabled=False)

        # 2. NPC 與主角角色卡下拉選單
        self.char_list = list_characters()
        if self.char_list:
            char_labels = [f"{c.get('name', fname)} ({fname})" for fname, c in self.char_list]
            active_char = game_cfg.get("ActiveCharacter", "")
            c_idx = next(
                (i for i, (fn, _) in enumerate(self.char_list) if fn == active_char), 0
            )
            self.sidebar.set_character_options(char_labels, char_labels[c_idx], enabled=True)

            player_labels = [NO_PLAYER_CARD_LABEL] + char_labels
            active_p_char = game_cfg.get("ActivePlayerCharacter", "")
            p_selected = NO_PLAYER_CARD_LABEL
            for idx, (fn, _) in enumerate(self.char_list):
                if fn == active_p_char:
                    p_selected = char_labels[idx]
                    break
            self.sidebar.set_player_card_options(player_labels, p_selected)
        else:
            self.sidebar.set_character_options(["無可用角色卡"], "無可用角色卡", enabled=False)
            self.sidebar.set_player_card_options([NO_PLAYER_CARD_LABEL], NO_PLAYER_CARD_LABEL)

        self._resolve_player_identity(update_settings=False)

        # 若目前正在進行對話，從磁碟熱重載最新的 NPC / 主角 / 場景資料
        if sync_active_entities and self.current_char is not None:
            npc_file = self._get_selected_npc_filename()
            if npc_file:
                self.current_char = load_character(npc_file)
            scene_file = self._get_selected_scene_filename()
            self.current_scene = load_scene(scene_file) if scene_file else None
            p_file = self._get_selected_player_card_filename()
            self.current_player_char = load_character(p_file) if p_file else None
            self._resolve_player_identity(update_settings=False)
            if self.current_player_char:
                self.current_player_char = load_character(p_file)

    def _get_selected_npc_filename(self) -> str:
        selected = self.sidebar.char_var.get()
        for fname, c in self.char_list:
            if f"{c.get('name', fname)} ({fname})" == selected:
                return fname
        return self.char_list[0][0] if self.char_list else ""

    def _get_selected_scene_filename(self) -> str:
        selected = self.sidebar.scene_var.get()
        for fname, s in self.scene_list:
            if f"{s.get('name', fname)} ({fname})" == selected:
                return fname
        return self.scene_list[0][0] if self.scene_list else ""

    def _get_selected_player_card_filename(self) -> str:
        selected = self.sidebar.player_char_var.get()
        if not selected or selected == NO_PLAYER_CARD_LABEL:
            return ""
        for fname, c in self.char_list:
            if f"{c.get('name', fname)} ({fname})" == selected:
                return fname
        return ""

    def _on_player_card_dropdown_changed(self, _label: str) -> None:
        self._resolve_player_identity(update_settings=True)

    def _resolve_player_identity(self, update_settings: bool = True) -> None:
        p_file = self._get_selected_player_card_filename()
        if p_file:
            p_data = load_character(p_file)
            self.current_player_char = p_data
            self.player_name = str(p_data.get("name", "")).strip() or self.custom_player_name
            self.sidebar.update_player_name(self.player_name, locked_by_card=True)
        else:
            self.current_player_char = None
            self.player_name = self.custom_player_name
            self.sidebar.update_player_name(self.player_name, locked_by_card=False)

        if update_settings:
            cfg = load_settings()
            cfg["GameConfig"]["ActivePlayerCharacter"] = p_file
            save_settings(cfg)

        if self.current_char is not None:
            self.chat_area.set_input_placeholder(
                f"以「{self.player_name}」的身分輸入對話或動作（支援 /save, /retry, /undo, /name）..."
            )

    def _set_busy_state(self, busy: bool) -> None:
        self.is_busy = busy
        has_char = self.current_char is not None
        locked = self.current_player_char is not None
        self.sidebar.set_busy_state(busy, has_char, bool(self.char_list), player_locked_by_card=locked)
        self.chat_area.set_busy_state(busy, has_char)

    # === 開關與編輯器事件 ===

    def on_toggle_nsfw(self, enabled: bool) -> None:
        self.nsfw_mode = enabled
        cfg = load_settings()
        cfg["GameConfig"]["NSFWMode"] = enabled
        save_settings(cfg)
        state_str = "開啟 (NSFW ON)" if enabled else "關閉 (一般冒險)"
        self.chat_area.append_text(f"[系統] NSFW 模式已切換為：{state_str}\n\n")

    def on_toggle_debug(self, enabled: bool) -> None:
        self.debug_mode = enabled
        cfg = load_settings()
        cfg["GameConfig"]["DebugMode"] = enabled
        save_settings(cfg)
        self.refresh_status_bar()
        state_str = "開啟（跳過推論引擎，直接檢視組裝 Prompt 與變數）" if enabled else "關閉（正常連接本機 LLM 推論）"
        self.chat_area.append_text(f"[系統] Debug 模式已{state_str}\n\n")

    def on_open_editor(self) -> None:
        if self.is_busy:
            messagebox.showinfo("提示", "請等待目前任務完成後再開啟編輯器。")
            return
        ScriptEditorDialog(self, on_closed_callback=self._on_editor_closed)

    def _on_editor_closed(self) -> None:
        self._reload_script_options(sync_active_entities=True)
        self.chat_area.append_text("[系統] 已重新載入最新角色、場景與 Prompt 規則設定。\n\n")

    # === 遊戲流程與開場白 ===

    def on_start_session(self) -> None:
        if self.is_busy or not self.char_list:
            return

        npc_file = self._get_selected_npc_filename()
        scene_file = self._get_selected_scene_filename()
        player_file = self._get_selected_player_card_filename()

        cfg = load_settings()
        cfg["GameConfig"]["ActiveCharacter"] = npc_file
        cfg["GameConfig"]["ActiveScene"] = scene_file
        cfg["GameConfig"]["ActivePlayerCharacter"] = player_file
        save_settings(cfg)

        # Debug 模式：完全跳過 llama-server 啟動與健康檢查
        if self.debug_mode:
            self._initialize_session_state(npc_file, scene_file, player_file, skip_server=True)
            self._render_debug_inspector(stage_label="開始對話初始化")
            return

        self._set_busy_state(True)
        self.chat_area.clear_text()
        self.chat_area.append_text("[系統] 正在檢查並啟動推論引擎，請稍候...\n")

        def worker() -> None:
            ok, msg = ensure_llama_server_ready(
                on_status=lambda s: self.after(0, lambda m=s: self.chat_area.set_status(m))
            )
            self.after(0, lambda: self._on_engine_ready_callback(ok, msg, npc_file, scene_file, player_file))

        threading.Thread(target=worker, daemon=True).start()

    def _on_engine_ready_callback(
        self, ok: bool, msg: str, npc_file: str, scene_file: str, player_file: str
    ) -> None:
        self.refresh_status_bar()
        if not ok:
            self.chat_area.append_text(f"[錯誤] {msg}\n")
            self._set_busy_state(False)
            messagebox.showwarning("引擎未就緒", msg)
            return

        self._initialize_session_state(npc_file, scene_file, player_file, skip_server=False)

    def _initialize_session_state(
        self, npc_file: str, scene_file: str, player_file: str, skip_server: bool
    ) -> None:
        npc_char = load_character(npc_file)
        scene_data = load_scene(scene_file) if scene_file else None
        self.current_char = npc_char
        self.current_scene = scene_data
        self._resolve_player_identity(update_settings=False)

        self.summary = ""
        self.history = []
        npc_name = npc_char.get("name", "AI")
        scene_name = scene_data.get("name", "未知場景") if scene_data else "無指定場景"

        if not skip_server:
            existing_save = load_latest_session(npc_char.get("id", "char"))
            if existing_save:
                load_save = messagebox.askyesno(
                    "發現存檔",
                    f"偵測到 {existing_save['saved_at']} 的存檔，是否讀取繼續？\n（選「否」將開啟全新對話）",
                )
                if load_save:
                    self.summary = existing_save.get("summary", "")
                    self.history = existing_save.get("history", [])

                    # 還原存檔記錄的場景
                    saved_scene_id = existing_save.get("scene_id", "")
                    if saved_scene_id:
                        matched_scene = next(
                            ((fn, s) for fn, s in self.scene_list if s.get("id") == saved_scene_id),
                            None,
                        )
                        if matched_scene:
                            self.current_scene = matched_scene[1]
                            scene_data = matched_scene[1]
                            scene_name = scene_data.get("name", "未知場景")
                            self.sidebar.scene_var.set(f"{scene_name} ({matched_scene[0]})")

                    # 還原存檔記錄的主角角色卡或自訂玩家名稱
                    saved_p_id = existing_save.get("player_char_id", "")
                    if saved_p_id:
                        matched_p = next(
                            ((fn, c) for fn, c in self.char_list if c.get("id") == saved_p_id),
                            None,
                        )
                        if matched_p:
                            self.sidebar.player_char_var.set(f"{matched_p[1].get('name', matched_p[0])} ({matched_p[0]})")
                            self._resolve_player_identity(update_settings=False)
                    else:
                        self.sidebar.player_char_var.set(NO_PLAYER_CARD_LABEL)
                        self.custom_player_name = existing_save.get("player_name", self.custom_player_name)
                        self.player_name = self.custom_player_name
                        self.current_player_char = None
                        self.sidebar.update_player_name(self.player_name, locked_by_card=False)

        self.chat_area.clear_text()
        self.chat_area.append_text(f"=== NPC：{npc_name}  |  場景：{scene_name}  |  主角：{self.player_name} ===\n")
        if scene_data and scene_data.get("location"):
            self.chat_area.append_text(f"地點：{scene_data.get('location')}\n")
        self.chat_area.append_text("=" * 64 + "\n\n")

        port = load_settings()["LlamaCpp"].get("Port", 8080)
        if not self.history:
            opening = self._resolve_opening_text(npc_char, scene_data, self.player_name)
            tok = int(len(opening) * 1.5) if skip_server else estimate_tokens(port, opening)
            self.history.append({
                "role": "assistant",
                "content": opening,
                "tokens": tok,
            })
            self.chat_area.append_text(f"{npc_name}：{opening}\n\n")
        else:
            for m in self.history:
                speaker = self.player_name if m["role"] == "user" else npc_name
                self.chat_area.append_text(f"{speaker}：{m['content']}\n\n")

        self.chat_area.set_input_placeholder(
            f"以「{self.player_name}」的身分輸入對話或動作（支援 /save, /retry, /undo, /name）..."
        )
        self._set_busy_state(False)
        self.chat_area.focus_input()

    @staticmethod
    def _resolve_opening_text(npc_char: dict, scene_data: dict | None, player_name: str) -> str:
        """優先採用場景卡的 opening_override，否則使用 NPC 的 first_message，並替換 {player} 與 {scene_name}"""
        scene_name = str(scene_data.get("name", "未知場景")) if scene_data else "未知場景"
        override = str(scene_data.get("opening_override", "") or "").strip() if scene_data else ""
        raw_opening = override if override else str(npc_char.get("first_message", "你好。") or "你好。")
        return raw_opening.replace("{player}", player_name).replace("{scene_name}", scene_name)

    def on_send_message(self, user_text: str) -> None:
        if self.is_busy or not self.current_char:
            return

        if user_text.startswith("/"):
            self._handle_slash_command(user_text)
            return

        port = load_settings()["LlamaCpp"].get("Port", 8080)
        self.chat_area.append_text(f"{self.player_name}：{user_text}\n\n")
        tok = int(len(user_text) * 1.5) if self.debug_mode else estimate_tokens(port, user_text)
        self.history.append({
            "role": "user",
            "content": user_text,
            "tokens": tok,
        })

        if self.debug_mode:
            self._render_debug_inspector(stage_label="發送玩家訊息後")
            return

        self._trigger_ai_generation(rollback_user_on_fail=True)

    def _handle_slash_command(self, user_text: str) -> None:
        cmd = user_text.lower()
        if cmd == "/save":
            self.on_save_session()
        elif cmd == "/retry":
            self.on_retry_last()
        elif cmd == "/undo":
            self.on_undo_turn()
        elif cmd.startswith("/name "):
            if self.current_player_char:
                self.chat_area.append_text("[系統] 目前已套用主角角色卡，請先切回「不套用角色卡」再自訂名稱。\n\n")
                return
            new_name = user_text[6:].strip()
            if new_name:
                self._apply_new_player_name(new_name)
        else:
            self.chat_area.append_text("[系統] 未知指令。可用指令：/save, /retry, /undo, /name 新名字\n\n")

    def _render_debug_inspector(self, stage_label: str) -> None:
        """Debug 模式專用：組裝並輸出完整 Prompt、裁剪歷史、Token 統計、生成參數與變數清單"""
        if not self.current_char:
            return

        cfg = load_settings()
        catalog = load_catalog()
        _, prof = get_active_profile(cfg, catalog)
        port = cfg["LlamaCpp"].get("Port", 8080)
        game_cfg = cfg.get("GameConfig", {})
        max_hist_tokens = prof.get("max_history_tokens", 2000)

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

    def _trigger_ai_generation(self, rollback_user_on_fail: bool) -> None:
        if not self.current_char:
            return

        cfg = load_settings()
        catalog = load_catalog()
        _, prof = get_active_profile(cfg, catalog)
        port = cfg["LlamaCpp"].get("Port", 8080)
        game_cfg = cfg.get("GameConfig", {})
        max_hist_tokens = prof.get("max_history_tokens", 2000)
        npc_name = self.current_char.get("name", "AI")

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

    def on_stop_generation(self) -> None:
        self.stop_event.set()

    def on_save_session(self) -> None:
        if not self.current_char or self.is_busy:
            return
        scene_id = self.current_scene.get("id", "") if self.current_scene else ""
        player_char_id = self.current_player_char.get("id", "") if self.current_player_char else ""
        fname = save_session(
            char=self.current_char,
            player_name=self.player_name,
            summary=self.summary,
            history=self.history,
            scene_id=scene_id,
            player_char_id=player_char_id,
        )
        self.chat_area.append_text(f"[系統] 進度已儲存至：{fname}\n\n")

    def on_retry_last(self) -> None:
        if not self.current_char or self.is_busy:
            return
        if self.history and self.history[-1]["role"] == "assistant":
            self.history.pop()
            if self.debug_mode:
                self._render_debug_inspector(stage_label="重骰上句預覽")
                return
            self.chat_area.append_text("[系統] 正在重新生成上一句回覆...\n")
            self._trigger_ai_generation(rollback_user_on_fail=False)
        else:
            messagebox.showinfo("提示", "目前沒有可重骰的 AI 回覆。")

    def on_undo_turn(self) -> None:
        if not self.current_char or self.is_busy:
            return
        if len(self.history) >= 2 and self.history[-1]["role"] == "assistant":
            self.history.pop()
            self.history.pop()
            self.chat_area.append_text("[系統] 已撤回上一輪對話。\n\n")
        else:
            messagebox.showinfo("提示", "目前沒有可撤回的完整對話輪次。")

    def on_rename_player(self) -> None:
        if self.is_busy or self.current_player_char:
            return
        new_name = simpledialog.askstring(
            "修改玩家稱呼", "請輸入新的玩家名字：", initialvalue=self.custom_player_name, parent=self
        )
        if new_name and new_name.strip():
            self._apply_new_player_name(new_name.strip())

    def _apply_new_player_name(self, new_name: str) -> None:
        self.custom_player_name = new_name
        self.player_name = new_name
        cfg = load_settings()
        cfg["GameConfig"]["PlayerName"] = new_name
        save_settings(cfg)
        self.sidebar.update_player_name(self.player_name, locked_by_card=False)
        self.chat_area.append_text(f"[系統] 你的稱呼已變更為：{self.player_name}\n\n")

    def on_open_sys_manager(self) -> None:
        if self.is_busy:
            messagebox.showinfo("提示", "請等待目前任務完成後再開啟系統管理。")
            return
        SystemManagerDialog(self, on_closed_callback=self.refresh_status_bar)

    def _on_close(self) -> None:
        if self.current_char and self.history:
            ans = messagebox.askyesnocancel("離開確認", "離開前是否儲存目前的對話進度？")
            if ans is None:
                return
            if ans is True:
                scene_id = self.current_scene.get("id", "") if self.current_scene else ""
                player_char_id = self.current_player_char.get("id", "") if self.current_player_char else ""
                save_session(
                    char=self.current_char,
                    player_name=self.player_name,
                    summary=self.summary,
                    history=self.history,
                    scene_id=scene_id,
                    player_char_id=player_char_id,
                )
        unregister_font_listener(self._on_font_updated)
        stop_llama_server()
        self.destroy()