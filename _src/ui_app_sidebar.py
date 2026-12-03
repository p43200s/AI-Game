from typing import Callable
import customtkinter as ctk

from ui_theme import make_font


class AppSidebar(ctk.CTkFrame):
    """主視窗左欄：劇本狀況卡片、開始/存讀檔控制、NSFW/Debug 開關與三大獨立功能視窗入口"""

    def __init__(
        self,
        master: ctk.CTk,
        nsfw_mode: bool,
        debug_mode: bool,
        on_change_scenario: Callable[[], None],
        on_start: Callable[[], None],
        on_save: Callable[[], None],
        on_load_dialog: Callable[[], None],
        on_toggle_nsfw: Callable[[bool], None],
        on_toggle_debug: Callable[[bool], None],
        on_open_appearance: Callable[[], None],
        on_open_workshop: Callable[[], None],
        on_open_env_settings: Callable[[], None],
    ) -> None:
        super().__init__(master, width=265)
        self.grid_propagate(False)

        self._on_change_scenario = on_change_scenario
        self._on_start = on_start
        self._on_save = on_save
        self._on_load_dialog = on_load_dialog
        self._on_toggle_nsfw = on_toggle_nsfw
        self._on_toggle_debug = on_toggle_debug
        self._on_open_appearance = on_open_appearance
        self._on_open_workshop = on_open_workshop
        self._on_open_env_settings = on_open_env_settings

        self._cached_scene: dict | None = None
        self._cached_schema_scene: dict | None = None

        self._build_ui(nsfw_mode, debug_mode)
        self.apply_fonts()

    def _build_ui(self, nsfw_mode: bool, debug_mode: bool) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)  # 上半部劇本狀況卡片可彈性延展高度

        # === 1. 上方：劇本狀況動態卡片 ===
        self.scenario_card = ctk.CTkFrame(self)
        self.scenario_card.grid(row=0, column=0, sticky="nsew", padx=10, pady=(10, 6))
        self.scenario_card.grid_columnconfigure(0, weight=1)
        self.scenario_card.grid_rowconfigure(2, weight=1)

        hdr_row = ctk.CTkFrame(self.scenario_card, fg_color="transparent")
        hdr_row.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))
        hdr_row.grid_columnconfigure(0, weight=1)

        self.lbl_sec_scenario = ctk.CTkLabel(hdr_row, text="劇本狀況", anchor="w")
        self.lbl_sec_scenario.grid(row=0, column=0, sticky="w")

        self.btn_change_scenario = ctk.CTkButton(
            hdr_row,
            text="更換",
            width=62,
            height=24,
            fg_color="#1F6AA5",
            hover_color="#144870",
            command=self._on_change_scenario,
        )
        self.btn_change_scenario.grid(row=0, column=1, sticky="e")

        self.lbl_scenario_name = ctk.CTkLabel(
            self.scenario_card,
            text="載入中...",
            anchor="w",
            justify="left",
            wraplength=220,
            text_color="#8AB4F8",
        )
        self.lbl_scenario_name.grid(row=1, column=0, sticky="ew", padx=10, pady=(2, 4))

        self.scenario_fields_scroll = ctk.CTkScrollableFrame(
            self.scenario_card,
            fg_color="gray17",
        )
        self.scenario_fields_scroll.grid(row=2, column=0, sticky="nsew", padx=8, pady=(0, 8))
        self.scenario_fields_scroll.grid_columnconfigure(0, weight=1)

        # === 2. 中段：核心進度操作與模式開關 ===
        ctrl_card = ctk.CTkFrame(self)
        ctrl_card.grid(row=1, column=0, sticky="ew", padx=10, pady=(2, 6))
        ctrl_card.grid_columnconfigure(0, weight=1)

        self.btn_start = ctk.CTkButton(
            ctrl_card,
            text="開始劇本",
            height=34,
            fg_color="#2E7D32",
            hover_color="#1B5E20",
            command=self._on_start,
        )
        self.btn_start.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 6))

        save_row = ctk.CTkFrame(ctrl_card, fg_color="transparent")
        save_row.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 6))
        save_row.grid_columnconfigure((0, 1), weight=1)

        self.btn_save = ctk.CTkButton(
            save_row,
            text="儲存進度",
            height=30,
            state="disabled",
            command=self._on_save,
        )
        self.btn_save.grid(row=0, column=0, sticky="ew", padx=(0, 3))

        self.btn_load = ctk.CTkButton(
            save_row,
            text="讀取進度",
            height=30,
            fg_color="gray30",
            hover_color="gray40",
            command=self._on_load_dialog,
        )
        self.btn_load.grid(row=0, column=1, sticky="ew", padx=(3, 0))

        mode_row = ctk.CTkFrame(ctrl_card, fg_color="transparent")
        mode_row.grid(row=2, column=0, sticky="ew", padx=8, pady=(2, 8))
        mode_row.grid_columnconfigure((0, 1), weight=1)

        self.nsfw_var = ctk.BooleanVar(value=nsfw_mode)
        self.sw_nsfw = ctk.CTkSwitch(
            mode_row,
            text="NSFW",
            variable=self.nsfw_var,
            command=lambda: self._on_toggle_nsfw(bool(self.nsfw_var.get())),
        )
        self.sw_nsfw.grid(row=0, column=0, sticky="w", padx=(2, 4))

        self.debug_var = ctk.BooleanVar(value=debug_mode)
        self.sw_debug = ctk.CTkSwitch(
            mode_row,
            text="Debug",
            variable=self.debug_var,
            command=lambda: self._on_toggle_debug(bool(self.debug_var.get())),
        )
        self.sw_debug.grid(row=0, column=1, sticky="w", padx=(4, 2))

        # === 3. 下方：三大獨立功能視窗入口 ===
        tools_card = ctk.CTkFrame(self)
        tools_card.grid(row=2, column=0, sticky="ew", padx=10, pady=(2, 10))
        tools_card.grid_columnconfigure(0, weight=1)

        self.btn_appearance = ctk.CTkButton(
            tools_card,
            text="介面外觀",
            height=32,
            fg_color="gray28",
            hover_color="gray38",
            command=self._on_open_appearance,
        )
        self.btn_appearance.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))

        self.btn_workshop = ctk.CTkButton(
            tools_card,
            text="自訂工坊",
            height=32,
            fg_color="#2B5B84",
            hover_color="#1E4363",
            command=self._on_open_workshop,
        )
        self.btn_workshop.grid(row=1, column=0, sticky="ew", padx=8, pady=4)

        self.btn_env_settings = ctk.CTkButton(
            tools_card,
            text="環境設定",
            height=32,
            fg_color="gray28",
            hover_color="gray38",
            command=self._on_open_env_settings,
        )
        self.btn_env_settings.grid(row=2, column=0, sticky="ew", padx=8, pady=(4, 8))

    def update_scenario_status(self, scene_data: dict | None, schema_scene: dict | None) -> None:
        """依據當前劇本 scene.json 與 schema_scene.json 動態刷新左側劇本狀況卡片"""
        self._cached_scene = scene_data
        self._cached_schema_scene = schema_scene

        for child in self.scenario_fields_scroll.winfo_children():
            child.destroy()

        font_lbl = make_font(-2, bold=True)
        font_val = make_font(-2)

        if not scene_data:
            self.lbl_scenario_name.configure(text="尚未選擇劇本")
            ctk.CTkLabel(
                self.scenario_fields_scroll,
                text="請點擊右上角「更換」或前往「自訂工坊」建立劇本。",
                anchor="w",
                justify="left",
                wraplength=195,
                font=font_val,
                text_color="gray70",
            ).grid(row=0, column=0, sticky="ew", padx=6, pady=8)
            return

        s_name = str(scene_data.get("name", scene_data.get("id", "未命名劇本")))
        self.lbl_scenario_name.configure(text=s_name)

        fields = (schema_scene or {}).get("fields", [])
        row_idx = 0
        for f_def in fields:
            fkey = f_def.get("key", "")
            flabel = f_def.get("label", fkey)
            val = str(scene_data.get(fkey, "") or "").strip()
            if not val:
                continue

            ctk.CTkLabel(
                self.scenario_fields_scroll,
                text=f"▪ {flabel}",
                anchor="w",
                font=font_lbl,
                text_color="#F0B429",
            ).grid(row=row_idx, column=0, sticky="ew", padx=6, pady=(6, 1))
            row_idx += 1

            ctk.CTkLabel(
                self.scenario_fields_scroll,
                text=val,
                anchor="nw",
                justify="left",
                wraplength=195,
                font=font_val,
                text_color="gray88",
            ).grid(row=row_idx, column=0, sticky="ew", padx=10, pady=(0, 4))
            row_idx += 1

        if row_idx == 0:
            ctk.CTkLabel(
                self.scenario_fields_scroll,
                text="（此劇本尚未填寫狀態欄位）",
                anchor="w",
                font=font_val,
                text_color="gray70",
            ).grid(row=0, column=0, sticky="ew", padx=6, pady=8)

    def set_busy_state(
        self,
        busy: bool,
        session_active: bool,
        has_chars_available: bool,
    ) -> None:
        if busy:
            for w in (
                self.btn_change_scenario,
                self.btn_start,
                self.btn_save,
                self.btn_load,
                self.sw_nsfw,
                self.sw_debug,
                self.btn_appearance,
                self.btn_workshop,
                self.btn_env_settings,
            ):
                w.configure(state="disabled")
        else:
            self.btn_change_scenario.configure(state="normal")
            self.btn_start.configure(state="normal" if has_chars_available else "disabled")
            self.btn_save.configure(state="normal" if session_active else "disabled")
            self.btn_load.configure(state="normal")
            self.sw_nsfw.configure(state="normal")
            self.sw_debug.configure(state="normal")
            self.btn_appearance.configure(state="normal")
            self.btn_workshop.configure(state="normal")
            self.btn_env_settings.configure(state="normal")

    def apply_fonts(self) -> None:
        font_sec = make_font(-1, bold=True)
        font_title = make_font(0, bold=True)
        font_ui = make_font(-1)
        font_small = make_font(-2)

        self.lbl_sec_scenario.configure(font=font_sec)
        self.lbl_scenario_name.configure(font=font_title)
        self.btn_change_scenario.configure(font=font_small)

        for btn in (
            self.btn_start,
            self.btn_save,
            self.btn_load,
            self.btn_appearance,
            self.btn_workshop,
            self.btn_env_settings,
        ):
            btn.configure(font=font_ui)

        self.sw_nsfw.configure(font=font_small)
        self.sw_debug.configure(font=font_small)
        self.update_scenario_status(self._cached_scene, self._cached_schema_scene)