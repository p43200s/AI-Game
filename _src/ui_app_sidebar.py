from typing import Callable
import customtkinter as ctk

from ui_theme import (
    MIN_FONT_SIZE, MAX_FONT_SIZE,
    get_available_fonts, get_ui_font_config, update_ui_font_config, make_font
)


class AppSidebar(ctk.CTkFrame):
    """主視窗左側側邊欄：劇本配置、啟動與編輯器入口、模式開關、2x2 對話控制與外觀設定"""

    def __init__(
        self,
        master: ctk.CTk,
        player_name: str,
        nsfw_mode: bool,
        debug_mode: bool,
        on_start: Callable[[], None],
        on_open_editor: Callable[[], None],
        on_toggle_nsfw: Callable[[bool], None],
        on_toggle_debug: Callable[[bool], None],
        on_save: Callable[[], None],
        on_retry: Callable[[], None],
        on_undo: Callable[[], None],
        on_rename: Callable[[], None],
        on_open_sys: Callable[[], None],
        on_player_card_changed: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(master, width=280)
        self.grid_propagate(False)

        self._on_start = on_start
        self._on_open_editor = on_open_editor
        self._on_toggle_nsfw = on_toggle_nsfw
        self._on_toggle_debug = on_toggle_debug
        self._on_save = on_save
        self._on_retry = on_retry
        self._on_undo = on_undo
        self._on_rename = on_rename
        self._on_open_sys = on_open_sys
        self._on_player_card_changed = on_player_card_changed

        self._build_ui(player_name, nsfw_mode, debug_mode)
        self.apply_fonts()

    def _build_ui(self, player_name: str, nsfw_mode: bool, debug_mode: bool) -> None:
        # === 1. 劇本配置區 ===
        self.lbl_script_sec = ctk.CTkLabel(self, text="劇本配置", anchor="w")
        self.lbl_script_sec.pack(pady=(10, 2), padx=10, fill="x")

        self.lbl_scene = ctk.CTkLabel(self, text="場景選擇：", anchor="w")
        self.lbl_scene.pack(padx=10, pady=(2, 0), fill="x")
        self.scene_var = ctk.StringVar(value="載入中...")
        self.scene_menu = ctk.CTkOptionMenu(self, variable=self.scene_var, values=["載入中..."])
        self.scene_menu.pack(fill="x", padx=10, pady=(2, 4))

        self.lbl_npc = ctk.CTkLabel(self, text="NPC 角色：", anchor="w")
        self.lbl_npc.pack(padx=10, pady=(2, 0), fill="x")
        self.char_var = ctk.StringVar(value="載入中...")
        self.char_menu = ctk.CTkOptionMenu(self, variable=self.char_var, values=["載入中..."])
        self.char_menu.pack(fill="x", padx=10, pady=(2, 4))

        self.lbl_player = ctk.CTkLabel(self, text="主角身分：", anchor="w")
        self.lbl_player.pack(padx=10, pady=(2, 0), fill="x")
        self.player_char_var = ctk.StringVar(value="不套用角色卡（自訂名稱）")
        self.player_char_menu = ctk.CTkOptionMenu(
            self,
            variable=self.player_char_var,
            values=["不套用角色卡（自訂名稱）"],
            command=self._handle_player_card_select,
        )
        self.player_char_menu.pack(fill="x", padx=10, pady=(2, 8))

        # === 2. 啟動與編輯區 ===
        self.btn_start = ctk.CTkButton(
            self, text="開始 / 載入對話", command=self._on_start
        )
        self.btn_start.pack(fill="x", padx=10, pady=(2, 4))

        self.btn_editor = ctk.CTkButton(
            self,
            text="劇本與規則編輯器",
            fg_color="#2B5B84",
            hover_color="#1E4363",
            command=self._on_open_editor,
        )
        self.btn_editor.pack(fill="x", padx=10, pady=(2, 8))

        # === 3. 模式開關區（橫向並排） ===
        mode_row = ctk.CTkFrame(self, fg_color="transparent")
        mode_row.pack(fill="x", padx=10, pady=(2, 8))
        mode_row.grid_columnconfigure((0, 1), weight=1)

        self.nsfw_var = ctk.BooleanVar(value=nsfw_mode)
        self.sw_nsfw = ctk.CTkSwitch(
            mode_row,
            text="NSFW 模式",
            variable=self.nsfw_var,
            command=lambda: self._on_toggle_nsfw(bool(self.nsfw_var.get())),
        )
        self.sw_nsfw.grid(row=0, column=0, sticky="w", padx=(0, 4))

        self.debug_var = ctk.BooleanVar(value=debug_mode)
        self.sw_debug = ctk.CTkSwitch(
            mode_row,
            text="Debug 模式",
            variable=self.debug_var,
            command=lambda: self._on_toggle_debug(bool(self.debug_var.get())),
        )
        self.sw_debug.grid(row=0, column=1, sticky="w", padx=(4, 0))

        # === 4. 對話控制區（2x2 緊湊網格） ===
        self.lbl_ctrl_sec = ctk.CTkLabel(self, text="對話控制", anchor="w")
        self.lbl_ctrl_sec.pack(pady=(2, 2), padx=10, fill="x")

        ctrl_grid = ctk.CTkFrame(self, fg_color="transparent")
        ctrl_grid.pack(fill="x", padx=10, pady=(2, 8))
        ctrl_grid.grid_columnconfigure((0, 1), weight=1)

        self.btn_save = ctk.CTkButton(
            ctrl_grid, text="儲存進度", command=self._on_save, state="disabled"
        )
        self.btn_save.grid(row=0, column=0, sticky="ew", padx=(0, 3), pady=2)

        self.btn_retry = ctk.CTkButton(
            ctrl_grid, text="重骰上句", command=self._on_retry, state="disabled"
        )
        self.btn_retry.grid(row=0, column=1, sticky="ew", padx=(3, 0), pady=2)

        self.btn_undo = ctk.CTkButton(
            ctrl_grid, text="撤回一輪", command=self._on_undo, state="disabled"
        )
        self.btn_undo.grid(row=1, column=0, sticky="ew", padx=(0, 3), pady=2)

        self.btn_rename = ctk.CTkButton(
            ctrl_grid, text=f"改名:{player_name}", command=self._on_rename
        )
        self.btn_rename.grid(row=1, column=1, sticky="ew", padx=(3, 0), pady=2)

        # === 5. 外觀與系統區 ===
        self.lbl_font_sec = ctk.CTkLabel(self, text="介面外觀", anchor="w")
        self.lbl_font_sec.pack(pady=(4, 2), padx=10, fill="x")

        cur_family, cur_size = get_ui_font_config()
        fonts = get_available_fonts()
        if cur_family not in fonts:
            fonts.insert(0, cur_family)

        self.font_var = ctk.StringVar(value=cur_family)
        self.font_menu = ctk.CTkOptionMenu(
            self,
            variable=self.font_var,
            values=fonts,
            command=self._on_font_family_changed,
        )
        self.font_menu.pack(fill="x", padx=10, pady=(2, 4))

        size_row = ctk.CTkFrame(self, fg_color="transparent")
        size_row.pack(fill="x", padx=10, pady=2)
        size_row.grid_columnconfigure(1, weight=1)

        self.btn_font_dec = ctk.CTkButton(
            size_row, text="A-", width=44, command=lambda: self._step_font_size(-1)
        )
        self.btn_font_dec.grid(row=0, column=0, padx=(0, 4))

        self.lbl_font_size = ctk.CTkLabel(size_row, text=f"{cur_size} pt", anchor="center")
        self.lbl_font_size.grid(row=0, column=1, sticky="ew")

        self.btn_font_inc = ctk.CTkButton(
            size_row, text="A+", width=44, command=lambda: self._step_font_size(1)
        )
        self.btn_font_inc.grid(row=0, column=2, padx=(4, 0))

        # 置底系統管理入口
        self.btn_sys = ctk.CTkButton(
            self, text="系統與模型管理", command=self._on_open_sys
        )
        self.btn_sys.pack(side="bottom", fill="x", padx=10, pady=(4, 10))

    def apply_fonts(self) -> None:
        font_sec = make_font(0, bold=True)
        font_sub = make_font(-2)
        font_ui = make_font(-1)

        for lbl in (self.lbl_script_sec, self.lbl_ctrl_sec, self.lbl_font_sec):
            lbl.configure(font=font_sec)

        for lbl in (self.lbl_scene, self.lbl_npc, self.lbl_player):
            lbl.configure(font=font_sub)

        for menu in (self.scene_menu, self.char_menu, self.player_char_menu, self.font_menu):
            menu.configure(font=font_ui, dropdown_font=font_ui)

        self.sw_nsfw.configure(font=font_sub)
        self.sw_debug.configure(font=font_sub)
        self.lbl_font_size.configure(font=font_ui)

        for btn in (
            self.btn_start, self.btn_editor, self.btn_save, self.btn_retry,
            self.btn_undo, self.btn_rename, self.btn_sys,
            self.btn_font_dec, self.btn_font_inc,
        ):
            btn.configure(font=font_ui)

    def _handle_player_card_select(self, label: str) -> None:
        if self._on_player_card_changed:
            self._on_player_card_changed(label)

    def _on_font_family_changed(self, selected_family: str) -> None:
        update_ui_font_config(family=selected_family)

    def _step_font_size(self, delta: int) -> None:
        _, cur_size = get_ui_font_config()
        target = max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, cur_size + delta))
        if target != cur_size:
            _, applied = update_ui_font_config(size=target)
            self.lbl_font_size.configure(text=f"{applied} pt")

    def set_scene_options(self, labels: list[str], selected: str, enabled: bool = True) -> None:
        self.scene_menu.configure(values=labels, state="normal" if enabled else "disabled")
        self.scene_var.set(selected)

    def set_character_options(self, labels: list[str], selected: str, enabled: bool) -> None:
        self.char_menu.configure(values=labels, state="normal" if enabled else "disabled")
        self.char_var.set(selected)
        self.btn_start.configure(state="normal" if enabled else "disabled")

    def set_player_card_options(self, labels: list[str], selected: str) -> None:
        self.player_char_menu.configure(values=labels)
        self.player_char_var.set(selected)

    def update_player_name(self, name: str, locked_by_card: bool = False) -> None:
        short_name = name if len(name) <= 6 else f"{name[:5]}…"
        if locked_by_card:
            self.btn_rename.configure(text=f"主角:{short_name}", state="disabled")
        else:
            self.btn_rename.configure(text=f"改名:{short_name}", state="normal")

    def set_busy_state(
        self,
        busy: bool,
        has_char: bool,
        has_chars_available: bool,
        player_locked_by_card: bool = False,
    ) -> None:
        state_off = "disabled"
        if busy:
            for w in (
                self.scene_menu, self.char_menu, self.player_char_menu,
                self.btn_start, self.btn_editor, self.btn_save,
                self.btn_retry, self.btn_undo, self.btn_rename, self.btn_sys,
            ):
                w.configure(state=state_off)
        else:
            self.scene_menu.configure(state="normal")
            self.char_menu.configure(state="normal" if has_chars_available else "disabled")
            self.player_char_menu.configure(state="normal")
            self.btn_start.configure(state="normal" if has_chars_available else "disabled")
            self.btn_editor.configure(state="normal")
            self.btn_save.configure(state="normal" if has_char else "disabled")
            self.btn_retry.configure(state="normal" if has_char else "disabled")
            self.btn_undo.configure(state="normal" if has_char else "disabled")
            self.btn_rename.configure(state="disabled" if player_locked_by_card else "normal")
            self.btn_sys.configure(state="normal")