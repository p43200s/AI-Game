from tkinter import messagebox
from typing import Callable
import customtkinter as ctk

from data_schema import (
    has_scenario_prompt_override,
    load_effective_prompts,
    save_scenario_prompts,
    clear_scenario_prompts_override,
    get_available_variable_names,
)
from ui_theme import register_font_listener, unregister_font_listener, make_font


class WorkshopPromptsDialog(ctk.CTkToplevel):
    """步驟 4：提示詞編輯器（編輯指定劇本的 prompts.json，支援繼承與還原全局預設）"""

    PROMPT_SECTIONS = [
        ("system_template", "1. 總系統提示詞框架 (system_template)", 125),
        ("player_with_card", "2. 主角套用角色卡區塊 (player_with_card)", 72),
        ("player_without_card", "3. 主角未套用角色卡區塊 (player_without_card)", 72),
        ("rules_text", "4. 核心互動規則 (rules_text)", 105),
        ("nsfw_enabled_text", "5. 成人無限制模式宣告 (nsfw_enabled_text — 僅 NSFW ON 時注入)", 72),
        ("summary_template", "6. 劇情記憶摘要外框 (summary_template)", 68),
    ]

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        scenario_id: str,
        on_changed_callback: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(master)
        self.scenario_id = scenario_id
        self.on_changed_callback = on_changed_callback

        self.textboxes: dict[str, ctk.CTkTextbox] = {}
        self.section_labels: list[ctk.CTkLabel] = []

        self.title(f"步驟 4：提示詞編輯器 — [{self.scenario_id}]")
        self.geometry("880x680")
        self.minsize(740, 540)

        self.transient(master)
        self.grab_set()

        self._build_ui()
        self._load_values()
        register_font_listener(self._apply_fonts)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # === 1. 頂部來源狀態與動態可用變數參考區 ===
        top_card = ctk.CTkFrame(self)
        top_card.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        top_card.grid_columnconfigure(0, weight=1)

        hdr_row = ctk.CTkFrame(top_card, fg_color="transparent")
        hdr_row.grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 2))
        hdr_row.grid_columnconfigure(0, weight=1)

        self.lbl_var_title = ctk.CTkLabel(
            hdr_row,
            text="本劇本所有可用模板變數（含步驟 1 自訂欄位變數，可直接選取複製貼入下方規則）：",
            anchor="w",
        )
        self.lbl_var_title.grid(row=0, column=0, sticky="w")

        self.lbl_source_badge = ctk.CTkLabel(
            hdr_row,
            text="",
            anchor="e",
            text_color="#8AB4F8",
        )
        self.lbl_source_badge.grid(row=0, column=1, sticky="e")

        self.txt_vars = ctk.CTkTextbox(top_card, height=62, wrap="word")
        self.txt_vars.grid(row=1, column=0, sticky="ew", padx=10, pady=(2, 10))

        # === 2. 中央 Prompt 區塊捲動編輯區 ===
        self.scroll = ctk.CTkScrollableFrame(self)
        self.scroll.grid(row=1, column=0, sticky="nsew", padx=12, pady=4)
        self.scroll.grid_columnconfigure(0, weight=1)

        for key, title, height in self.PROMPT_SECTIONS:
            lbl = ctk.CTkLabel(self.scroll, text=title, anchor="w")
            lbl.pack(fill="x", padx=8, pady=(8, 2))
            self.section_labels.append(lbl)

            tb = ctk.CTkTextbox(self.scroll, height=height, wrap="word")
            tb.pack(fill="x", padx=8, pady=(0, 6))
            self.textboxes[key] = tb

        # === 3. 底部操作按鈕列 ===
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=2, column=0, sticky="ew", padx=12, pady=(6, 12))
        footer.grid_columnconfigure(1, weight=1)

        self.btn_reset = ctk.CTkButton(
            footer,
            text="還原為全局預設",
            width=145,
            fg_color="#8B2E2E",
            hover_color="#6B2020",
            command=self._on_reset_to_global,
        )
        self.btn_reset.grid(row=0, column=0, sticky="w")

        self.lbl_status = ctk.CTkLabel(footer, text="", anchor="w", text_color="#81C784")
        self.lbl_status.grid(row=0, column=1, sticky="w", padx=12)

        self.btn_save = ctk.CTkButton(
            footer,
            text="儲存劇本專屬 Prompt",
            width=175,
            fg_color="#2E7D32",
            hover_color="#1B5E20",
            command=self._on_save,
        )
        self.btn_save.grid(row=0, column=2, padx=(0, 6))

        self.btn_close = ctk.CTkButton(
            footer,
            text="關閉",
            width=90,
            fg_color="gray30",
            hover_color="gray40",
            command=self._on_close,
        )
        self.btn_close.grid(row=0, column=3)

        self._apply_fonts()

    def _refresh_variable_list(self) -> None:
        vars_list = get_available_variable_names(scenario_id=self.scenario_id)
        vars_str = "   ".join(vars_list)
        self.txt_vars.configure(state="normal")
        self.txt_vars.delete("1.0", "end")
        self.txt_vars.insert("1.0", vars_str)
        self.txt_vars.configure(state="disabled")

    def _update_source_badge(self) -> None:
        if has_scenario_prompt_override(self.scenario_id):
            self.lbl_source_badge.configure(
                text=f"● 目前使用劇本專屬覆寫 (scenarios/{self.scenario_id}/prompts.json)",
                text_color="#F0B429",
            )
        else:
            self.lbl_source_badge.configure(
                text="○ 目前繼承全局預設 (data/default_prompts.json)",
                text_color="#8AB4F8",
            )

    def _load_values(self) -> None:
        self._refresh_variable_list()
        self._update_source_badge()
        prompts = load_effective_prompts(self.scenario_id)
        for key, _, _ in self.PROMPT_SECTIONS:
            tb = self.textboxes[key]
            tb.delete("1.0", "end")
            tb.insert("1.0", str(prompts.get(key, "") or ""))

    def _on_save(self) -> None:
        prompts = load_effective_prompts(self.scenario_id)
        prompts["version"] = "0.2.0"
        for key, _, _ in self.PROMPT_SECTIONS:
            prompts[key] = self.textboxes[key].get("1.0", "end-1c")

        save_scenario_prompts(self.scenario_id, prompts)
        self._update_source_badge()
        self.lbl_status.configure(text=f"已儲存至 scenarios/{self.scenario_id}/prompts.json")
        if self.on_changed_callback:
            self.on_changed_callback()

    def _on_reset_to_global(self) -> None:
        has_override = has_scenario_prompt_override(self.scenario_id)
        msg = (
            f"確定要移除劇本「{self.scenario_id}」的專屬 Prompt 覆寫檔，並還原為全局預設範本嗎？"
            if has_override
            else "目前尚未建立專屬覆寫檔，確定要重新載入全局預設範本內容嗎？"
        )
        if not messagebox.askyesno("還原全局預設確認", msg, parent=self):
            return

        clear_scenario_prompts_override(self.scenario_id)
        self._load_values()
        self.lbl_status.configure(text="已移除劇本專屬覆寫，恢復繼承全局 default_prompts.json。")
        if self.on_changed_callback:
            self.on_changed_callback()

    def _apply_fonts(self) -> None:
        if not self.winfo_exists():
            return
        font_sec = make_font(0, bold=True)
        font_std = make_font(0)
        font_small = make_font(-1)

        self.lbl_var_title.configure(font=font_small)
        self.lbl_source_badge.configure(font=font_small)
        self.txt_vars.configure(font=font_small)

        for lbl in self.section_labels:
            lbl.configure(font=font_sec)
        for tb in self.textboxes.values():
            tb.configure(font=font_std)

        self.btn_reset.configure(font=font_std)
        self.btn_save.configure(font=font_std)
        self.btn_close.configure(font=font_std)
        self.lbl_status.configure(font=font_small)

    def _on_close(self) -> None:
        unregister_font_listener(self._apply_fonts)
        self.destroy()