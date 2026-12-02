import threading
from tkinter import messagebox, simpledialog
import customtkinter as ctk

from sys_config import load_settings, save_settings, load_catalog, get_active_profile
from eng_server import get_engine_status, get_model_status, ensure_llama_server_ready, stop_llama_server
from llm_client import estimate_tokens, build_prompt_messages, stream_chat_completion
from data_store import list_characters, load_character, save_session, load_latest_session
from ui_theme import register_font_listener, unregister_font_listener
from ui_app_sidebar import AppSidebar
from ui_app_chat import AppChatArea
from ui_sys_dialog import SystemManagerDialog


class AIGameApp(ctk.CTk):
    """主視窗總控：協調側邊欄、對話區、遊戲狀態與非同步推論生命週期"""

    def __init__(self) -> None:
        super().__init__()

        cfg = load_settings()
        proj = cfg.get("Project", {})
        self.title(f"{proj.get('Name', 'AI Game')} v{proj.get('Version', '0.0.4')}")
        self.geometry("1060x740")
        self.minsize(860, 620)

        # 遊戲狀態變數
        self.char_list: list[tuple[str, dict]] = []
        self.current_char: dict | None = None
        self.player_name: str = cfg.get("GameConfig", {}).get("PlayerName", "旅人")
        self.summary: str = ""
        self.history: list[dict] = []

        # 非同步任務控制旗標
        self.is_busy: bool = False
        self.stop_event = threading.Event()
        self._thinking_active: bool = False

        self._build_layout()
        register_font_listener(self._on_font_updated)

        self._load_character_options()
        self.refresh_status_bar()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_layout(self) -> None:
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.sidebar = AppSidebar(
            master=self,
            player_name=self.player_name,
            on_start=self.on_start_session,
            on_save=self.on_save_session,
            on_retry=self.on_retry_last,
            on_undo=self.on_undo_turn,
            on_rename=self.on_rename_player,
            on_open_sys=self.on_open_sys_manager,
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
        self.chat_area.set_status(f"{get_engine_status()}  |  {get_model_status()}")

    def _load_character_options(self) -> None:
        self.char_list = list_characters()
        if not self.char_list:
            self.sidebar.set_character_options(["無可用角色卡"], "無可用角色卡", enabled=False)
            return

        display_names = [f"{c.get('name', fname)} ({fname})" for fname, c in self.char_list]
        active_file = load_settings().get("GameConfig", {}).get("ActiveCharacter", "")
        default_idx = 0
        for idx, (fname, _) in enumerate(self.char_list):
            if fname == active_file:
                default_idx = idx
                break

        self.sidebar.set_character_options(display_names, display_names[default_idx], enabled=True)

    def _set_busy_state(self, busy: bool) -> None:
        self.is_busy = busy
        has_char = self.current_char is not None
        self.sidebar.set_busy_state(busy, has_char, bool(self.char_list))
        self.chat_area.set_busy_state(busy, has_char)

    # === 遊戲流程事件 ===

    def on_start_session(self) -> None:
        if self.is_busy or not self.char_list:
            return

        selected_label = self.sidebar.char_var.get()
        selected_file = self.char_list[0][0]
        for fname, c in self.char_list:
            if f"{c.get('name', fname)} ({fname})" == selected_label:
                selected_file = fname
                break

        cfg = load_settings()
        cfg["GameConfig"]["ActiveCharacter"] = selected_file
        save_settings(cfg)

        self._set_busy_state(True)
        self.chat_area.clear_text()
        self.chat_area.append_text("[系統] 正在檢查並啟動推論引擎，請稍候...\n")

        def worker() -> None:
            ok, msg = ensure_llama_server_ready(
                on_status=lambda s: self.after(0, lambda m=s: self.chat_area.set_status(m))
            )
            self.after(0, lambda: self._on_engine_ready_callback(ok, msg, selected_file))

        threading.Thread(target=worker, daemon=True).start()

    def _on_engine_ready_callback(self, ok: bool, msg: str, char_file: str) -> None:
        self.refresh_status_bar()
        if not ok:
            self.chat_area.append_text(f"[錯誤] {msg}\n")
            self._set_busy_state(False)
            messagebox.showwarning("引擎未就緒", msg)
            return

        char = load_character(char_file)
        self.current_char = char
        self.summary = ""
        self.history = []
        char_name = char.get("name", "AI")

        existing_save = load_latest_session(char.get("id", "char"))
        if existing_save:
            load_save = messagebox.askyesno(
                "發現存檔",
                f"偵測到 {existing_save['saved_at']} 的存檔，是否讀取繼續？\n（選「否」將開啟全新對話）"
            )
            if load_save:
                self.summary = existing_save.get("summary", "")
                self.history = existing_save.get("history", [])
                self.player_name = existing_save.get("player_name", self.player_name)
                self.sidebar.update_player_name(self.player_name)

        self.chat_area.clear_text()
        self.chat_area.append_text(f"=== 角色：{char_name} ===\n")
        self.chat_area.append_text(f"場景：{char.get('world_setting', '')}\n")
        self.chat_area.append_text("=" * 50 + "\n\n")

        port = load_settings()["LlamaCpp"].get("Port", 8080)
        if not self.history:
            opening = char.get("first_message", "你好。").replace("{player}", self.player_name)
            self.history.append({
                "role": "assistant",
                "content": opening,
                "tokens": estimate_tokens(port, opening)
            })
            self.chat_area.append_text(f"{char_name}：{opening}\n\n")
        else:
            for m in self.history:
                speaker = self.player_name if m["role"] == "user" else char_name
                self.chat_area.append_text(f"{speaker}：{m['content']}\n\n")

        self.chat_area.set_input_placeholder(
            f"以「{self.player_name}」的身分輸入對話或動作（支援 /save, /retry, /undo, /name）..."
        )
        self._set_busy_state(False)
        self.chat_area.focus_input()

    def on_send_message(self, user_text: str) -> None:
        if self.is_busy or not self.current_char:
            return

        if user_text.startswith("/"):
            self._handle_slash_command(user_text)
            return

        port = load_settings()["LlamaCpp"].get("Port", 8080)
        self.chat_area.append_text(f"{self.player_name}：{user_text}\n\n")
        self.history.append({
            "role": "user",
            "content": user_text,
            "tokens": estimate_tokens(port, user_text)
        })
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
            new_name = user_text[6:].strip()
            if new_name:
                self._apply_new_player_name(new_name)
        else:
            self.chat_area.append_text("[系統] 未知指令。可用指令：/save, /retry, /undo, /name 新名字\n\n")

    def _trigger_ai_generation(self, rollback_user_on_fail: bool) -> None:
        if not self.current_char:
            return

        cfg = load_settings()
        catalog = load_catalog()
        _, prof = get_active_profile(cfg, catalog)
        port = cfg["LlamaCpp"].get("Port", 8080)
        game_cfg = cfg.get("GameConfig", {})
        max_hist_tokens = prof.get("max_history_tokens", 2000)
        char_name = self.current_char.get("name", "AI")

        self.stop_event.clear()
        self._thinking_active = False
        self._set_busy_state(True)
        self.chat_area.append_text(f"{char_name}：")

        msgs, _ = build_prompt_messages(
            self.current_char, self.player_name, self.summary,
            self.history, max_hist_tokens, port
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
                stop_event=self.stop_event
            )
            self.after(0, lambda: self._on_generation_finished(reply, port, rollback_user_on_fail))

        threading.Thread(target=worker, daemon=True).start()

    def _on_generation_finished(self, reply: str, port: int, rollback_user_on_fail: bool) -> None:
        self.chat_area.append_text("\n\n")
        if reply:
            self.history.append({
                "role": "assistant",
                "content": reply,
                "tokens": estimate_tokens(port, reply)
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
        fname = save_session(self.current_char, self.player_name, self.summary, self.history)
        self.chat_area.append_text(f"[系統] 進度已儲存至：{fname}\n\n")

    def on_retry_last(self) -> None:
        if not self.current_char or self.is_busy:
            return
        if self.history and self.history[-1]["role"] == "assistant":
            self.history.pop()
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
        if self.is_busy:
            return
        new_name = simpledialog.askstring(
            "修改玩家稱呼", "請輸入新的玩家名字：", initialvalue=self.player_name, parent=self
        )
        if new_name and new_name.strip():
            self._apply_new_player_name(new_name.strip())

    def _apply_new_player_name(self, new_name: str) -> None:
        self.player_name = new_name
        cfg = load_settings()
        cfg["GameConfig"]["PlayerName"] = new_name
        save_settings(cfg)
        self.sidebar.update_player_name(self.player_name)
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
                save_session(self.current_char, self.player_name, self.summary, self.history)
        unregister_font_listener(self._on_font_updated)
        stop_llama_server()
        self.destroy()