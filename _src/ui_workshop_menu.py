from typing import Callable
import customtkinter as ctk

from data_store import list_scenarios
from ui_theme import register_font_listener, unregister_font_listener, make_font
from ui_workshop_fields import WorkshopFieldsDialog
from ui_workshop_scene import WorkshopSceneDialog
from ui_workshop_char import WorkshopCharDialog
from ui_workshop_prompts import WorkshopPromptsDialog


class WorkshopMenuDialog(ctk.CTkToplevel):
    """自訂工坊入口選單視窗：支援快速切換目標劇本，並依序啟動四步創作工作流獨立編輯器"""

    def __init__(
        self,
        master: ctk.CTk,
        scenario_id: str,
        on_changed_callback: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(master)
        self.scenario_id = scenario_id
        self.on_changed_callback = on_changed_callback

        self._scenarios: list[tuple[str, dict]] = []
        self._scenario_labels: list[str] = []
        self._has_any_changes: bool = False

        self.title("自訂工坊 (LoreBox Creator Workshop)")
        self.geometry("760x620")
        self.minsize(660, 540)

        self.transient(master)
        self.grab_set()

        self._build_ui()
        self._refresh_scenarios()
        register_font_listener(self._apply_fonts)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # === 1. 頂部目標劇本切換列 ===
        top_card = ctk.CTkFrame(self)
        top_card.grid(row=0, column=0, sticky="ew", padx=14, pady=(14, 8))
        top_card.grid_columnconfigure(1, weight=1)

        self.lbl_target_title = ctk.CTkLabel(
            top_card,
            text="當前編輯目標劇本：",
            anchor="w",
        )
        self.lbl_target_title.grid(row=0, column=0, padx=(12, 6), pady=(10, 4), sticky="w")

        self.scenario_var = ctk.StringVar(value="載入中...")
        self.menu_scenario = ctk.CTkOptionMenu(
            top_card,
            variable=self.scenario_var,
            values=["載入中..."],
            command=self._on_scenario_dropdown_changed,
        )
        self.menu_scenario.grid(row=0, column=1, sticky="ew", padx=(4, 12), pady=(10, 4))

        self.lbl_target_info = ctk.CTkLabel(
            top_card,
            text="",
            anchor="w",
            text_color="#8AB4F8",
        )
        self.lbl_target_info.grid(row=1, column=0, columnspan=2, sticky="w", padx=12, pady=(0, 10))

        # === 2. 四步創作工作流卡片區 ===
        steps_scroll = ctk.CTkScrollableFrame(self)
        steps_scroll.grid(row=1, column=0, sticky="nsew", padx=14, pady=4)
        steps_scroll.grid_columnconfigure(0, weight=1)

        self._step_cards: list[dict] = []
        steps_spec = [
            (
                "步驟 1：欄位編輯器 (Schema)",
                "定義該劇本（schema_scene.json）與角色（schema_char.json）的自訂欄位結構，決定可用的數值與變數。",
                "#1F6AA5",
                "#144870",
                "開啟欄位編輯器",
                self._open_step_fields,
            ),
            (
                "步驟 2：劇本編輯器 (Scenarios)",
                "新增、複製或刪除劇本資料夾，並依步驟 1 定義的欄位填寫時間、地點、世界觀與初始狀態數值（scene.json）。",
                "#2B5B84",
                "#1E4363",
                "開啟劇本編輯器",
                self._open_step_scene,
            ),
            (
                "步驟 3：角色編輯器 (Characters & PNG)",
                "管理該劇本專屬的 NPC 與主角角色卡，填寫動態屬性並匯入 PNG/JPG 大頭照封裝為標準 char_<id>.png。",
                "#2E7D32",
                "#1B5E20",
                "開啟角色編輯器",
                self._open_step_char,
            ),
            (
                "步驟 4：提示詞編輯器 (Prompts & Rules)",
                "編寫該劇本專屬的 System Prompt 與互動規則，運用步驟 1 新增的 {scene_*} / {npc_*} / {player_*} 變數。",
                "#6A4C93",
                "#4D356E",
                "開啟提示詞編輯器",
                self._open_step_prompts,
            ),
        ]

        for idx, (title, desc, fg_col, hov_col, btn_txt, cmd) in enumerate(steps_spec):
            card = ctk.CTkFrame(steps_scroll, border_width=1, border_color="gray32")
            card.grid(row=idx, column=0, sticky="ew", padx=4, pady=6)
            card.grid_columnconfigure(0, weight=1)

            lbl_t = ctk.CTkLabel(card, text=title, anchor="w")
            lbl_t.grid(row=0, column=0, sticky="w", padx=12, pady=(10, 2))

            lbl_d = ctk.CTkLabel(
                card,
                text=desc,
                anchor="nw",
                justify="left",
                wraplength=500,
                text_color="gray80",
            )
            lbl_d.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 10))

            btn = ctk.CTkButton(
                card,
                text=btn_txt,
                width=148,
                height=36,
                fg_color=fg_col,
                hover_color=hov_col,
                command=cmd,
            )
            btn.grid(row=0, column=1, rowspan=2, padx=(8, 12), pady=12)

            self._step_cards.append({
                "title": lbl_t,
                "desc": lbl_d,
                "button": btn,
            })

        # === 3. 底部狀態與關閉列 ===
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=2, column=0, sticky="ew", padx=14, pady=(6, 14))
        footer.grid_columnconfigure(0, weight=1)

        self.lbl_footer_hint = ctk.CTkLabel(
            footer,
            text="提示：所有編輯器儲存後皆會即時熱重載至主視窗。",
            anchor="w",
            text_color="gray70",
        )
        self.lbl_footer_hint.grid(row=0, column=0, sticky="w")

        self.btn_close = ctk.CTkButton(
            footer,
            text="完成並返回主視窗",
            width=160,
            command=self._on_close,
        )
        self.btn_close.grid(row=0, column=1, sticky="e")

        self._apply_fonts()

    def _refresh_scenarios(self) -> None:
        self._scenarios = list_scenarios()
        if not self._scenarios:
            self._scenario_labels = ["（尚無可用劇本）"]
            self.menu_scenario.configure(values=self._scenario_labels, state="disabled")
            self.scenario_var.set(self._scenario_labels[0])
            self.lbl_target_info.configure(text="請先至步驟 2「劇本編輯器」建立至少一個劇本。")
            return

        valid_ids = [sid for sid, _ in self._scenarios]
        if self.scenario_id not in valid_ids:
            self.scenario_id = valid_ids[0]

        self._scenario_labels = [
            f"{data.get('name', sid)}  [{sid}]" for sid, data in self._scenarios
        ]
        sel_idx = valid_ids.index(self.scenario_id)
        sel_name = str(self._scenarios[sel_idx][1].get("name", self.scenario_id))

        self.menu_scenario.configure(values=self._scenario_labels, state="normal")
        self.scenario_var.set(self._scenario_labels[sel_idx])
        self.lbl_target_info.configure(
            text=f"劇本名稱：{sel_name}   |   資料夾識別碼 (scenario_id)：{self.scenario_id}"
        )

    def _on_scenario_dropdown_changed(self, selected_label: str) -> None:
        if selected_label not in self._scenario_labels or not self._scenarios:
            return
        idx = self._scenario_labels.index(selected_label)
        self.scenario_id = self._scenarios[idx][0]
        self._refresh_scenarios()

    def _on_sub_editor_changed(self, updated_scenario_id: str | None = None) -> None:
        self._has_any_changes = True
        if updated_scenario_id:
            self.scenario_id = updated_scenario_id
        self._refresh_scenarios()
        if self.on_changed_callback:
            self.on_changed_callback(self.scenario_id)

    def _open_step_fields(self) -> None:
        WorkshopFieldsDialog(
            master=self,
            scenario_id=self.scenario_id,
            on_changed_callback=lambda: self._on_sub_editor_changed(self.scenario_id),
        )

    def _open_step_scene(self) -> None:
        WorkshopSceneDialog(
            master=self,
            initial_scenario_id=self.scenario_id,
            on_changed_callback=lambda sid: self._on_sub_editor_changed(sid),
        )

    def _open_step_char(self) -> None:
        WorkshopCharDialog(
            master=self,
            scenario_id=self.scenario_id,
            on_changed_callback=lambda: self._on_sub_editor_changed(self.scenario_id),
        )

    def _open_step_prompts(self) -> None:
        WorkshopPromptsDialog(
            master=self,
            scenario_id=self.scenario_id,
            on_changed_callback=lambda: self._on_sub_editor_changed(self.scenario_id),
        )

    def _apply_fonts(self) -> None:
        if not self.winfo_exists():
            return
        font_sec = make_font(0, bold=True)
        font_std = make_font(0)
        font_small = make_font(-1)

        self.lbl_target_title.configure(font=font_sec)
        self.menu_scenario.configure(font=font_std, dropdown_font=font_std)
        self.lbl_target_info.configure(font=font_small)

        for item in self._step_cards:
            item["title"].configure(font=font_sec)
            item["desc"].configure(font=font_small)
            item["button"].configure(font=font_std)

        self.lbl_footer_hint.configure(font=font_small)
        self.btn_close.configure(font=font_std)

    def _on_close(self) -> None:
        unregister_font_listener(self._apply_fonts)
        if self._has_any_changes and self.on_changed_callback:
            self.on_changed_callback(self.scenario_id)
        self.destroy()