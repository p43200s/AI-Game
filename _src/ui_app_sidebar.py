from typing import Callable
import customtkinter as ctk

from ui_theme import (
    MIN_FONT_SIZE, MAX_FONT_SIZE,
    get_available_fonts, get_ui_font_config, update_ui_font_config, make_font
)


class AppSidebar(ctk.CTkFrame):
    """主視窗左側側邊欄：角色選擇、對話指令、字型設定與系統管理入口"""

    def __init__(
        self,
        master: ctk.CTk,
        player_name: str,
        on_start: Callable[[], None],
        on_save: Callable[[], None],
        on_retry: Callable[[], None],
        on_undo: Callable[[], None],
        on_rename: Callable[[], None],
        on_open_sys: Callable[[], None],
    ) -> None:
        super().__init__(master, width=250)
        self.grid_propagate(False)

        self._on_start = on_start
        self._on_save = on_save
        self._on_retry = on_retry
        self._on_undo = on_undo
        self._on_rename = on_rename
        self._on_open_sys = on_open_sys

        self._build_ui(player_name)
        self.apply_fonts()

    def _build_ui(self, player_name: str) -> None:
        # === 1. 角色選擇區 ===
        self.lbl_char_sec = ctk.CTkLabel(self, text="角色與操作", anchor="w")
        self.lbl_char_sec.pack(pady=(12, 4), padx=10, fill="x")

        self.char_var = ctk.StringVar(value="載入中...")
        self.char_menu = ctk.CTkOptionMenu(
            self, variable=self.char_var, values=["載入中..."]
        )
        self.char_menu.pack(fill="x", padx=10, pady=4)

        self.btn_start = ctk.CTkButton(
            self, text="開始 / 載入角色對話", command=self._on_start
        )
        self.btn_start.pack(fill="x", padx=10, pady=(4, 12))

        # === 2. 對話控制區 ===
        self.lbl_ctrl_sec = ctk.CTkLabel(self, text="對話控制", anchor="w")
        self.lbl_ctrl_sec.pack(pady=(4, 4), padx=10, fill="x")

        self.btn_save = ctk.CTkButton(
            self, text="儲存進度 (/save)", command=self._on_save, state="disabled"
        )
        self.btn_save.pack(fill="x", padx=10, pady=3)

        self.btn_retry = ctk.CTkButton(
            self, text="重骰上句 (/retry)", command=self._on_retry, state="disabled"
        )
        self.btn_retry.pack(fill="x", padx=10, pady=3)

        self.btn_undo = ctk.CTkButton(
            self, text="撤回一輪 (/undo)", command=self._on_undo, state="disabled"
        )
        self.btn_undo.pack(fill="x", padx=10, pady=3)

        self.btn_rename = ctk.CTkButton(
            self, text=f"玩家改名 ({player_name})", command=self._on_rename
        )
        self.btn_rename.pack(fill="x", padx=10, pady=3)

        # === 3. 介面外觀（字型與大小即時調整） ===
        self.lbl_font_sec = ctk.CTkLabel(self, text="顯示字型與大小", anchor="w")
        self.lbl_font_sec.pack(pady=(14, 4), padx=10, fill="x")

        cur_family, cur_size = get_ui_font_config()
        fonts = get_available_fonts()
        if cur_family not in fonts:
            fonts.insert(0, cur_family)

        self.font_var = ctk.StringVar(value=cur_family)
        self.font_menu = ctk.CTkOptionMenu(
            self,
            variable=self.font_var,
            values=fonts,
            command=self._on_font_family_changed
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

        # === 4. 底部系統管理入口 ===
        self.btn_sys = ctk.CTkButton(
            self, text="系統與模型管理", command=self._on_open_sys
        )
        self.btn_sys.pack(side="bottom", fill="x", padx=10, pady=(4, 12))

    def apply_fonts(self) -> None:
        font_sec = make_font(0, bold=True)
        font_ui = make_font(-1)
        for lbl in (self.lbl_char_sec, self.lbl_ctrl_sec, self.lbl_font_sec):
            lbl.configure(font=font_sec)

        self.char_menu.configure(font=font_ui, dropdown_font=font_ui)
        self.font_menu.configure(font=font_ui, dropdown_font=font_ui)
        self.lbl_font_size.configure(font=font_ui)

        for btn in (
            self.btn_start, self.btn_save, self.btn_retry,
            self.btn_undo, self.btn_rename, self.btn_sys,
            self.btn_font_dec, self.btn_font_inc
        ):
            btn.configure(font=font_ui)

    def _on_font_family_changed(self, selected_family: str) -> None:
        update_ui_font_config(family=selected_family)

    def _step_font_size(self, delta: int) -> None:
        _, cur_size = get_ui_font_config()
        target = max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, cur_size + delta))
        if target != cur_size:
            _, applied = update_ui_font_config(size=target)
            self.lbl_font_size.configure(text=f"{applied} pt")

    def set_character_options(self, labels: list[str], selected: str, enabled: bool) -> None:
        self.char_menu.configure(values=labels)
        self.char_var.set(selected)
        self.btn_start.configure(state="normal" if enabled else "disabled")

    def update_player_name(self, name: str) -> None:
        self.btn_rename.configure(text=f"玩家改名 ({name})")

    def set_busy_state(self, busy: bool, has_char: bool, has_chars_available: bool) -> None:
        if busy:
            self.btn_start.configure(state="disabled")
            self.btn_save.configure(state="disabled")
            self.btn_retry.configure(state="disabled")
            self.btn_undo.configure(state="disabled")
            self.btn_rename.configure(state="disabled")
            self.btn_sys.configure(state="disabled")
        else:
            self.btn_start.configure(state="normal" if has_chars_available else "disabled")
            self.btn_save.configure(state="normal" if has_char else "disabled")
            self.btn_retry.configure(state="normal" if has_char else "disabled")
            self.btn_undo.configure(state="normal" if has_char else "disabled")
            self.btn_rename.configure(state="normal")
            self.btn_sys.configure(state="normal")