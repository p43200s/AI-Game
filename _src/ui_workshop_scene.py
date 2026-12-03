import copy
from tkinter import messagebox, simpledialog
from typing import Callable
import customtkinter as ctk

from data_schema import load_scenario_schema_scene
from data_store import (
    sanitize_id,
    list_scenarios,
    load_scenario_scene,
    save_scenario_scene,
    create_scenario,
    duplicate_scenario,
    delete_scenario,
)
from ui_theme import register_font_listener, unregister_font_listener, make_font


class WorkshopSceneDialog(ctk.CTkToplevel):
    """步驟 2：劇本編輯器（管理 data/scenarios/ 資料夾並動態生成 scene.json 表單）"""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        initial_scenario_id: str,
        on_changed_callback: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(master)
        self.selected_scenario_id: str = initial_scenario_id
        self.on_changed_callback = on_changed_callback

        self.scenarios: list[tuple[str, dict]] = []
        self.dynamic_widgets: dict[str, tuple[ctk.CTkBaseClass, bool]] = {}

        self.title("步驟 2：劇本編輯器 (Scenario & Scene Editor)")
        self.geometry("920x660")
        self.minsize(780, 540)

        self.transient(master)
        self.grab_set()

        self._build_ui()
        self._reload_all()
        register_font_listener(self._apply_fonts)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # === 1. 左側劇本清單與 CRUD 控制 ===
        left_panel = ctk.CTkFrame(self, width=250)
        left_panel.grid(row=0, column=0, sticky="nsew", padx=(12, 6), pady=12)
        left_panel.grid_propagate(False)
        left_panel.grid_rowconfigure(2, weight=1)
        left_panel.grid_columnconfigure(0, weight=1)

        self.lbl_list_title = ctk.CTkLabel(left_panel, text="劇本資料夾清單", anchor="w")
        self.lbl_list_title.grid(row=0, column=0, sticky="w", padx=10, pady=(10, 4))

        btn_bar = ctk.CTkFrame(left_panel, fg_color="transparent")
        btn_bar.grid(row=1, column=0, sticky="ew", padx=8, pady=(2, 6))
        btn_bar.grid_columnconfigure((0, 1, 2), weight=1)

        self.btn_new = ctk.CTkButton(btn_bar, text="新增", width=62, command=self._on_new)
        self.btn_new.grid(row=0, column=0, padx=2)

        self.btn_dup = ctk.CTkButton(btn_bar, text="複製", width=62, command=self._on_duplicate)
        self.btn_dup.grid(row=0, column=1, padx=2)

        self.btn_del = ctk.CTkButton(
            btn_bar,
            text="刪除",
            width=62,
            fg_color="#8B2E2E",
            hover_color="#6B2020",
            command=self._on_delete,
        )
        self.btn_del.grid(row=0, column=2, padx=2)

        self.list_scroll = ctk.CTkScrollableFrame(left_panel)
        self.list_scroll.grid(row=2, column=0, sticky="nsew", padx=8, pady=(0, 8))
        self.list_scroll.grid_columnconfigure(0, weight=1)

        # === 2. 右側動態表單區 ===
        right_panel = ctk.CTkFrame(self)
        right_panel.grid(row=0, column=1, sticky="nsew", padx=(6, 12), pady=12)
        right_panel.grid_rowconfigure(0, weight=1)
        right_panel.grid_columnconfigure(0, weight=1)

        self.form_scroll = ctk.CTkScrollableFrame(right_panel)
        self.form_scroll.grid(row=0, column=0, sticky="nsew", padx=8, pady=(8, 4))
        self.form_scroll.grid_columnconfigure(0, weight=1)

        footer = ctk.CTkFrame(right_panel, fg_color="transparent")
        footer.grid(row=1, column=0, sticky="ew", padx=10, pady=(4, 10))
        footer.grid_columnconfigure(0, weight=1)

        self.lbl_save_hint = ctk.CTkLabel(footer, text="", anchor="w", text_color="#81C784")
        self.lbl_save_hint.grid(row=0, column=0, sticky="w")

        self.btn_close = ctk.CTkButton(
            footer,
            text="關閉",
            width=90,
            fg_color="gray30",
            hover_color="gray40",
            command=self._on_close,
        )
        self.btn_close.grid(row=0, column=2, padx=(6, 0))

        self.btn_save = ctk.CTkButton(
            footer,
            text="儲存劇本變更",
            width=140,
            fg_color="#2E7D32",
            hover_color="#1B5E20",
            command=self._on_save,
        )
        self.btn_save.grid(row=0, column=1, padx=4)

        self._apply_fonts()

    def _reload_all(self) -> None:
        self.scenarios = list_scenarios()
        if not self.scenarios:
            self.selected_scenario_id = ""
        else:
            valid_ids = [sid for sid, _ in self.scenarios]
            if self.selected_scenario_id not in valid_ids:
                self.selected_scenario_id = valid_ids[0]

        self._rebuild_list()
        self._rebuild_form()

    def _rebuild_list(self) -> None:
        for child in self.list_scroll.winfo_children():
            child.destroy()

        font_btn = make_font(-1)
        for idx, (sid, data) in enumerate(self.scenarios):
            is_sel = (sid == self.selected_scenario_id)
            s_name = str(data.get("name", sid) or sid)
            btn = ctk.CTkButton(
                self.list_scroll,
                text=f"{s_name}\n[{sid}]",
                anchor="w",
                font=font_btn,
                fg_color="#1F6AA5" if is_sel else "gray25",
                hover_color="#144870" if is_sel else "gray35",
                command=lambda target_id=sid: self._on_select(target_id),
            )
            btn.grid(row=idx, column=0, sticky="ew", padx=2, pady=3)

    def _on_select(self, sid: str) -> None:
        self.selected_scenario_id = sid
        self.lbl_save_hint.configure(text="")
        self._rebuild_list()
        self._rebuild_form()

    def _rebuild_form(self) -> None:
        for child in self.form_scroll.winfo_children():
            child.destroy()
        self.dynamic_widgets.clear()

        if not self.selected_scenario_id:
            ctk.CTkLabel(
                self.form_scroll,
                text="目前沒有任何劇本，請點擊左側「新增」。",
                font=make_font(0),
            ).pack(pady=30)
            return

        scene_data = load_scenario_scene(self.selected_scenario_id)
        schema_scene = load_scenario_schema_scene(self.selected_scenario_id)

        font_sec = make_font(0, bold=True)
        font_lbl = make_font(-1, bold=True)
        font_inp = make_font(0)

        # === 系統核心欄位 ===
        ctk.CTkLabel(
            self.form_scroll,
            text="【系統核心欄位】",
            anchor="w",
            font=font_sec,
            text_color="#8AB4F8",
        ).pack(fill="x", padx=8, pady=(6, 4))

        # 1. id (唯讀)
        ctk.CTkLabel(
            self.form_scroll,
            text="劇本資料夾識別碼 id（系統鎖定唯讀）",
            anchor="w",
            font=font_lbl,
        ).pack(fill="x", padx=8, pady=(4, 2))
        ent_id = ctk.CTkEntry(self.form_scroll, font=font_inp)
        ent_id.insert(0, str(scene_data.get("id", self.selected_scenario_id)))
        ent_id.configure(state="disabled")
        ent_id.pack(fill="x", padx=8, pady=(0, 6))
        self.dynamic_widgets["id"] = (ent_id, False)

        # 2. name
        ctk.CTkLabel(
            self.form_scroll,
            text="劇本顯示標題 name（必填）",
            anchor="w",
            font=font_lbl,
        ).pack(fill="x", padx=8, pady=(4, 2))
        ent_name = ctk.CTkEntry(self.form_scroll, font=font_inp)
        ent_name.insert(0, str(scene_data.get("name", "")))
        ent_name.pack(fill="x", padx=8, pady=(0, 6))
        self.dynamic_widgets["name"] = (ent_name, False)

        # 3. opening_override
        ctk.CTkLabel(
            self.form_scroll,
            text="覆寫開場白 opening_override（留空則沿用 NPC 角色卡的預設開場白；支援 {player}、{scene_name}）",
            anchor="w",
            font=font_lbl,
        ).pack(fill="x", padx=8, pady=(4, 2))
        txt_open = ctk.CTkTextbox(self.form_scroll, height=96, wrap="word", font=font_inp)
        txt_open.insert("1.0", str(scene_data.get("opening_override", "") or ""))
        txt_open.pack(fill="x", padx=8, pady=(0, 10))
        self.dynamic_widgets["opening_override"] = (txt_open, True)

        # === 自訂動態欄位 (schema_scene.json) ===
        ctk.CTkLabel(
            self.form_scroll,
            text="【劇本自訂狀態欄位 (schema_scene.json)】",
            anchor="w",
            font=font_sec,
            text_color="#F0B429",
        ).pack(fill="x", padx=8, pady=(6, 4))

        fields = schema_scene.get("fields", [])
        if not fields:
            ctk.CTkLabel(
                self.form_scroll,
                text="（尚未在步驟 1 定義任何自訂劇本欄位）",
                anchor="w",
                font=font_inp,
                text_color="gray70",
            ).pack(fill="x", padx=8, pady=6)
            return

        for f_def in fields:
            fkey = f_def.get("key", "")
            flabel = f_def.get("label", fkey)
            multiline = bool(f_def.get("multiline", False))
            val = str(scene_data.get(fkey, "") or "")

            ctk.CTkLabel(
                self.form_scroll,
                text=f"{flabel}   [key: {fkey}  |  變數: {{scene_{fkey}}}]",
                anchor="w",
                font=font_lbl,
            ).pack(fill="x", padx=8, pady=(4, 2))

            if multiline:
                widget = ctk.CTkTextbox(self.form_scroll, height=88, wrap="word", font=font_inp)
                widget.insert("1.0", val)
            else:
                widget = ctk.CTkEntry(self.form_scroll, font=font_inp)
                widget.insert(0, val)
            widget.pack(fill="x", padx=8, pady=(0, 6))
            self.dynamic_widgets[fkey] = (widget, multiline)

    def _on_save(self) -> None:
        if not self.selected_scenario_id:
            return

        current_data = load_scenario_scene(self.selected_scenario_id)
        updated = copy.deepcopy(current_data)

        for key, (widget, is_multiline) in self.dynamic_widgets.items():
            if key == "id":
                continue
            if is_multiline:
                updated[key] = widget.get("1.0", "end-1c").strip()
            else:
                updated[key] = widget.get().strip()

        if not updated.get("name"):
            messagebox.showwarning("欄位必填", "劇本顯示標題 (name) 不可為空！", parent=self)
            return

        save_scenario_scene(self.selected_scenario_id, updated)
        self.lbl_save_hint.configure(text=f"已成功儲存劇本：{updated['name']} ({self.selected_scenario_id})")
        self._reload_all()
        if self.on_changed_callback:
            self.on_changed_callback(self.selected_scenario_id)

    def _on_new(self) -> None:
        raw_id = simpledialog.askstring(
            "新增劇本資料夾",
            "請輸入新劇本的英文識別碼 ID（將建立 data/scenarios/<id>/ 資料夾，例如 cyberpunk_city）：",
            parent=self,
        )
        if not raw_id or not raw_id.strip():
            return

        sid = sanitize_id(raw_id, "new_scenario")
        raw_name = simpledialog.askstring(
            "劇本標題",
            "請輸入劇本顯示名稱：",
            initialvalue=sid,
            parent=self,
        )
        if raw_name is None:
            return

        try:
            create_scenario(scenario_id=sid, name=raw_name.strip() or sid)
        except FileExistsError as e:
            messagebox.showwarning("建立失敗", str(e), parent=self)
            return
        except Exception as e:
            messagebox.showerror("建立失敗", f"建立劇本時發生錯誤：{e}", parent=self)
            return

        self.selected_scenario_id = sid
        self.lbl_save_hint.configure(text=f"已建立新劇本「{sid}」（已自動生成預設 Schema）。")
        self._reload_all()
        if self.on_changed_callback:
            self.on_changed_callback(self.selected_scenario_id)

    def _on_duplicate(self) -> None:
        if not self.selected_scenario_id:
            return

        raw_id = simpledialog.askstring(
            "複製劇本",
            f"正在複製「{self.selected_scenario_id}」（含所有角色卡與 Schema），\n請輸入新劇本的英文識別碼 ID：",
            initialvalue=f"{self.selected_scenario_id}_copy",
            parent=self,
        )
        if not raw_id or not raw_id.strip():
            return

        new_sid = sanitize_id(raw_id, f"{self.selected_scenario_id}_copy")
        try:
            duplicate_scenario(self.selected_scenario_id, new_sid)
        except (FileExistsError, FileNotFoundError) as e:
            messagebox.showwarning("複製失敗", str(e), parent=self)
            return
        except Exception as e:
            messagebox.showerror("複製失敗", f"複製劇本時發生錯誤：{e}", parent=self)
            return

        self.selected_scenario_id = new_sid
        self.lbl_save_hint.configure(text=f"已完整複製劇本為「{new_sid}」。")
        self._reload_all()
        if self.on_changed_callback:
            self.on_changed_callback(self.selected_scenario_id)

    def _on_delete(self) -> None:
        if not self.selected_scenario_id:
            return
        if len(self.scenarios) <= 1:
            messagebox.showwarning("無法刪除", "系統至少需保留一個劇本，無法刪除最後一個劇本。", parent=self)
            return

        ans = messagebox.askyesno(
            "刪除劇本確認",
            f"確定要永久刪除整個劇本資料夾「{self.selected_scenario_id}」嗎？\n"
            "（此操作將一併刪除該劇本內的所有角色卡與設定，且無法復原！）",
            parent=self,
        )
        if not ans:
            return

        try:
            delete_scenario(self.selected_scenario_id)
        except Exception as e:
            messagebox.showerror("刪除失敗", str(e), parent=self)
            return

        self.selected_scenario_id = ""
        self.lbl_save_hint.configure(text="已刪除選定劇本。")
        self._reload_all()
        if self.on_changed_callback and self.selected_scenario_id:
            self.on_changed_callback(self.selected_scenario_id)

    def _apply_fonts(self) -> None:
        if not self.winfo_exists():
            return
        font_sec = make_font(0, bold=True)
        font_btn = make_font(-1)
        font_std = make_font(0)

        self.lbl_list_title.configure(font=font_sec)
        for btn in (self.btn_new, self.btn_dup, self.btn_del, self.btn_close):
            btn.configure(font=font_btn)
        self.btn_save.configure(font=font_std)
        self.lbl_save_hint.configure(font=font_btn)
        self._rebuild_list()
        self._rebuild_form()

    def _on_close(self) -> None:
        unregister_font_listener(self._apply_fonts)
        self.destroy()