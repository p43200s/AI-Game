import copy
import re
from pathlib import Path
from tkinter import messagebox, simpledialog
import customtkinter as ctk

from sys_config import CHARS_DIR, SCENES_DIR
from data_schema import (
    load_schemas, save_schemas,
    load_prompts, save_prompts, reset_prompts_to_default,
    get_available_variable_names,
)
from data_store import list_characters, save_character, list_scenes, save_scene
from ui_theme import make_font

_ID_SANITIZE = re.compile(r"[^a-zA-Z0-9_-]")


def _sanitize_slug(raw: str, fallback: str = "item") -> str:
    cleaned = _ID_SANITIZE.sub("_", raw.strip()).strip("_")
    return cleaned if cleaned else fallback


class EntityEditorTab:
    """分頁 1 & 2 共用實作：角色卡編輯器 / 場景卡編輯器"""

    def __init__(self, parent: ctk.CTkFrame, entity_type: str, dialog_window: ctk.CTkToplevel) -> None:
        self.parent = parent
        self.entity_type = entity_type  # "character" or "scene"
        self.dialog = dialog_window
        self.is_char = entity_type == "character"

        self.items: list[tuple[str, dict]] = []
        self.selected_filename: str | None = None
        self.list_buttons: list[ctk.CTkButton] = []
        self.dynamic_widgets: dict[str, tuple[ctk.CTkBaseClass, bool]] = {}

        self._build_ui()
        self.reload_all()

    def _build_ui(self) -> None:
        self.parent.grid_columnconfigure(1, weight=1)
        self.parent.grid_rowconfigure(0, weight=1)

        # 左側列表與操作按鈕
        left_panel = ctk.CTkFrame(self.parent, width=230)
        left_panel.grid(row=0, column=0, sticky="nsew", padx=(6, 4), pady=6)
        left_panel.grid_propagate(False)
        left_panel.grid_rowconfigure(1, weight=1)
        left_panel.grid_columnconfigure(0, weight=1)

        btn_bar = ctk.CTkFrame(left_panel, fg_color="transparent")
        btn_bar.grid(row=0, column=0, sticky="ew", padx=6, pady=(6, 4))
        btn_bar.grid_columnconfigure((0, 1, 2), weight=1)

        self.btn_new = ctk.CTkButton(btn_bar, text="新增", width=55, command=self._on_new)
        self.btn_new.grid(row=0, column=0, padx=2)
        self.btn_dup = ctk.CTkButton(btn_bar, text="複製", width=55, command=self._on_duplicate)
        self.btn_dup.grid(row=0, column=1, padx=2)
        self.btn_del = ctk.CTkButton(
            btn_bar, text="刪除", width=55, fg_color="#8B2E2E", hover_color="#6B2020", command=self._on_delete
        )
        self.btn_del.grid(row=0, column=2, padx=2)

        self.list_scroll = ctk.CTkScrollableFrame(left_panel)
        self.list_scroll.grid(row=1, column=0, sticky="nsew", padx=6, pady=(2, 6))
        self.list_scroll.grid_columnconfigure(0, weight=1)

        # 右側動態表單區
        right_panel = ctk.CTkFrame(self.parent)
        right_panel.grid(row=0, column=1, sticky="nsew", padx=(4, 6), pady=6)
        right_panel.grid_rowconfigure(0, weight=1)
        right_panel.grid_columnconfigure(0, weight=1)

        self.form_scroll = ctk.CTkScrollableFrame(right_panel)
        self.form_scroll.grid(row=0, column=0, sticky="nsew", padx=6, pady=(6, 4))
        self.form_scroll.grid_columnconfigure(0, weight=1)

        footer = ctk.CTkFrame(right_panel, fg_color="transparent")
        footer.grid(row=1, column=0, sticky="ew", padx=8, pady=(2, 8))
        self.lbl_save_hint = ctk.CTkLabel(footer, text="", anchor="w")
        self.lbl_save_hint.pack(side="left", fill="x", expand=True)

        self.btn_save = ctk.CTkButton(
            footer, text="儲存變更", width=120, fg_color="#2E7D32", hover_color="#1B5E20", command=self._on_save
        )
        self.btn_save.pack(side="right")

    def reload_all(self) -> None:
        self.items = list_characters() if self.is_char else list_scenes()
        if not self.items:
            self.selected_filename = None
        elif not any(fn == self.selected_filename for fn, _ in self.items):
            self.selected_filename = self.items[0][0]
        self._rebuild_list()
        self._rebuild_form()

    def _rebuild_list(self) -> None:
        for child in self.list_scroll.winfo_children():
            child.destroy()
        self.list_buttons.clear()

        font_btn = make_font(-1)
        for idx, (fname, data) in enumerate(self.items):
            is_sel = (fname == self.selected_filename)
            title = f"{data.get('name', fname)}\n({fname})"
            btn = ctk.CTkButton(
                self.list_scroll,
                text=title,
                anchor="w",
                font=font_btn,
                fg_color="#1F6AA5" if is_sel else "gray25",
                hover_color="#144870" if is_sel else "gray35",
                command=lambda f=fname: self._on_select(f),
            )
            btn.grid(row=idx, column=0, sticky="ew", padx=2, pady=3)
            self.list_buttons.append(btn)

    def _on_select(self, fname: str) -> None:
        self.selected_filename = fname
        self._rebuild_list()
        self._rebuild_form()

    def _rebuild_form(self) -> None:
        for child in self.form_scroll.winfo_children():
            child.destroy()
        self.dynamic_widgets.clear()

        target_data = next((d for fn, d in self.items if fn == self.selected_filename), None)
        if target_data is None:
            ctk.CTkLabel(self.form_scroll, text="尚無資料，請點擊左側「新增」。", font=make_font(0)).pack(pady=20)
            return

        font_sec = make_font(0, bold=True)
        font_lbl = make_font(-1, bold=True)
        font_inp = make_font(0)

        # 系統保留鍵區塊
        ctk.CTkLabel(self.form_scroll, text="【系統核心欄位】", anchor="w", font=font_sec).pack(
            fill="x", padx=6, pady=(4, 4)
        )

        # 1. ID（鎖定唯讀）
        ctk.CTkLabel(self.form_scroll, text="識別碼 ID（系統鎖定，對應檔名）", anchor="w", font=font_lbl).pack(
            fill="x", padx=6, pady=(4, 2)
        )
        ent_id = ctk.CTkEntry(self.form_scroll, font=font_inp)
        ent_id.insert(0, str(target_data.get("id", "")))
        ent_id.configure(state="disabled")
        ent_id.pack(fill="x", padx=6, pady=(0, 6))
        self.dynamic_widgets["id"] = (ent_id, False)

        # 2. Name
        name_title = "角色顯示名稱 (name)" if self.is_char else "場景顯示名稱 (name)"
        ctk.CTkLabel(self.form_scroll, text=name_title, anchor="w", font=font_lbl).pack(
            fill="x", padx=6, pady=(4, 2)
        )
        ent_name = ctk.CTkEntry(self.form_scroll, font=font_inp)
        ent_name.insert(0, str(target_data.get("name", "")))
        ent_name.pack(fill="x", padx=6, pady=(0, 6))
        self.dynamic_widgets["name"] = (ent_name, False)

        # 3. 開場白專屬系統鍵
        open_key = "first_message" if self.is_char else "opening_override"
        open_label = (
            "預設開場白 first_message（支援 {player}、{scene_name}）"
            if self.is_char
            else "場景覆寫開場白 opening_override（留空則沿用 NPC 開場白）"
        )
        ctk.CTkLabel(self.form_scroll, text=open_label, anchor="w", font=font_lbl).pack(
            fill="x", padx=6, pady=(4, 2)
        )
        txt_open = ctk.CTkTextbox(self.form_scroll, height=90, wrap="word", font=font_inp)
        txt_open.insert("1.0", str(target_data.get(open_key, "") or ""))
        txt_open.pack(fill="x", padx=6, pady=(0, 8))
        self.dynamic_widgets[open_key] = (txt_open, True)

        # 動態 Schema 欄位
        schemas = load_schemas()
        fields = schemas.get(self.entity_type, {}).get("fields", [])
        ctk.CTkLabel(self.form_scroll, text="【自訂設定欄位 (schemas.json)】", anchor="w", font=font_sec).pack(
            fill="x", padx=6, pady=(6, 4)
        )

        for f_def in fields:
            key = f_def.get("key", "")
            label = f_def.get("label", key)
            multiline = bool(f_def.get("multiline", False))
            val = str(target_data.get(key, "") or "")

            ctk.CTkLabel(self.form_scroll, text=f"{label}  ({key})", anchor="w", font=font_lbl).pack(
                fill="x", padx=6, pady=(4, 2)
            )
            if multiline:
                widget = ctk.CTkTextbox(self.form_scroll, height=84, wrap="word", font=font_inp)
                widget.insert("1.0", val)
            else:
                widget = ctk.CTkEntry(self.form_scroll, font=font_inp)
                widget.insert(0, val)
            widget.pack(fill="x", padx=6, pady=(0, 6))
            self.dynamic_widgets[key] = (widget, multiline)

    def _collect_form_data(self) -> dict | None:
        target_data = next((d for fn, d in self.items if fn == self.selected_filename), None)
        if target_data is None:
            return None
        updated = copy.deepcopy(target_data)
        for key, (widget, is_multiline) in self.dynamic_widgets.items():
            if key == "id":
                continue
            if is_multiline:
                updated[key] = widget.get("1.0", "end-1c").strip()
            else:
                updated[key] = widget.get().strip()
        return updated

    def _on_save(self) -> None:
        if not self.selected_filename:
            return
        data = self._collect_form_data()
        if not data:
            return
        if not data.get("name"):
            messagebox.showwarning("欄位必填", "顯示名稱 (name) 不可為空。", parent=self.dialog)
            return

        if self.is_char:
            save_character(self.selected_filename, data)
        else:
            save_scene(self.selected_filename, data)

        self.lbl_save_hint.configure(text=f"已儲存：{self.selected_filename}")
        self.reload_all()

    def _on_new(self) -> None:
        prompt_title = "新增角色卡" if self.is_char else "新增場景卡"
        raw_id = simpledialog.askstring(
            prompt_title, "請輸入英文識別碼 ID（將作為 .json 檔名，例如 knight）：", parent=self.dialog
        )
        if not raw_id:
            return
        slug = _sanitize_slug(raw_id, "new_item")
        fname = f"{slug}.json"
        target_dir: Path = CHARS_DIR if self.is_char else SCENES_DIR
        if (target_dir / fname).exists():
            messagebox.showwarning("檔案已存在", f"{fname} 已存在，請使用其他識別碼。", parent=self.dialog)
            return

        new_data: dict = {"id": slug, "name": slug}
        if self.is_char:
            new_data["first_message"] = "你好，{player}。"
            save_character(fname, new_data)
        else:
            new_data["opening_override"] = ""
            save_scene(fname, new_data)

        self.selected_filename = fname
        self.reload_all()

    def _on_duplicate(self) -> None:
        if not self.selected_filename:
            return
        src_data = next((d for fn, d in self.items if fn == self.selected_filename), None)
        if not src_data:
            return
        raw_id = simpledialog.askstring(
            "複製項目",
            "請輸入新項目的英文識別碼 ID：",
            initialvalue=f"{src_data.get('id', 'item')}_copy",
            parent=self.dialog,
        )
        if not raw_id:
            return
        slug = _sanitize_slug(raw_id, "copy_item")
        fname = f"{slug}.json"
        target_dir: Path = CHARS_DIR if self.is_char else SCENES_DIR
        if (target_dir / fname).exists():
            messagebox.showwarning("檔案已存在", f"{fname} 已存在。", parent=self.dialog)
            return

        cloned = copy.deepcopy(src_data)
        cloned["id"] = slug
        cloned["name"] = f"{cloned.get('name', slug)} (複製)"
        if self.is_char:
            save_character(fname, cloned)
        else:
            save_scene(fname, cloned)

        self.selected_filename = fname
        self.reload_all()

    def _on_delete(self) -> None:
        if not self.selected_filename:
            return
        if len(self.items) <= 1 and self.is_char:
            messagebox.showwarning("無法刪除", "至少需保留一張 NPC 角色卡。", parent=self.dialog)
            return
        if not messagebox.askyesno("刪除確認", f"確定永久刪除「{self.selected_filename}」？", parent=self.dialog):
            return

        target_dir: Path = CHARS_DIR if self.is_char else SCENES_DIR
        (target_dir / self.selected_filename).unlink(missing_ok=True)
        self.selected_filename = None
        self.reload_all()

    def apply_fonts(self) -> None:
        font_btn = make_font(-1)
        for btn in (self.btn_new, self.btn_dup, self.btn_del, self.btn_save):
            btn.configure(font=font_btn)
        self.lbl_save_hint.configure(font=font_btn)
        self._rebuild_list()
        self._rebuild_form()


class SchemaEditorTab:
    """分頁 3：欄位結構 Schema 管理（角色 / 場景自訂欄位增刪與排序）"""

    def __init__(
        self,
        parent: ctk.CTkFrame,
        dialog_window: ctk.CTkToplevel,
        on_schema_changed: callable,
    ) -> None:
        self.parent = parent
        self.dialog = dialog_window
        self.on_schema_changed = on_schema_changed
        self.target_type = ctk.StringVar(value="character")

        self._build_ui()
        self.refresh_fields()

    def _build_ui(self) -> None:
        self.parent.grid_columnconfigure(0, weight=1)
        self.parent.grid_rowconfigure(2, weight=1)

        # 頂部目標切換與說明
        top_bar = ctk.CTkFrame(self.parent)
        top_bar.grid(row=0, column=0, sticky="ew", padx=6, pady=(6, 4))

        self.lbl_target = ctk.CTkLabel(top_bar, text="編輯結構對象：")
        self.lbl_target.pack(side="left", padx=(8, 4), pady=6)

        self.seg_target = ctk.CTkSegmentedButton(
            top_bar,
            values=["character", "scene"],
            variable=self.target_type,
            command=lambda _v: self.refresh_fields(),
        )
        self.seg_target.pack(side="left", padx=4, pady=6)

        self.lbl_notice = ctk.CTkLabel(
            top_bar,
            text="※ 非破壞性設計：刪除欄位僅從表單與 Prompt 隱藏，既有 JSON 舊值仍保留於檔案中。",
            text_color="#F0B429",
            anchor="w",
        )
        self.lbl_notice.pack(side="left", padx=10, pady=6)

        # 新增欄位列
        add_bar = ctk.CTkFrame(self.parent)
        add_bar.grid(row=1, column=0, sticky="ew", padx=6, pady=4)

        self.ent_key = ctk.CTkEntry(add_bar, placeholder_text="英文鍵名 key (如 hobby)", width=180)
        self.ent_key.pack(side="left", padx=(8, 4), pady=6)

        self.ent_label = ctk.CTkEntry(add_bar, placeholder_text="中文顯示標籤 (如 興趣嗜好)", width=200)
        self.ent_label.pack(side="left", padx=4, pady=6)

        self.chk_multi_var = ctk.BooleanVar(value=True)
        self.chk_multi = ctk.CTkCheckBox(add_bar, text="多行文字框 (multiline)", variable=self.chk_multi_var)
        self.chk_multi.pack(side="left", padx=8, pady=6)

        self.btn_add_field = ctk.CTkButton(add_bar, text="＋ 新增欄位", width=110, command=self._on_add_field)
        self.btn_add_field.pack(side="right", padx=8, pady=6)

        # 現有欄位清單
        self.fields_scroll = ctk.CTkScrollableFrame(self.parent)
        self.fields_scroll.grid(row=2, column=0, sticky="nsew", padx=6, pady=(4, 6))
        self.fields_scroll.grid_columnconfigure(0, weight=1)

    def refresh_fields(self) -> None:
        for child in self.fields_scroll.winfo_children():
            child.destroy()

        schemas = load_schemas()
        etype = self.target_type.get()
        section = schemas.get(etype, {})
        sys_keys = section.get("system_keys", [])
        fields = section.get("fields", [])

        font_sec = make_font(0, bold=True)
        font_std = make_font(0)
        font_btn = make_font(-1)

        sys_lbl = ctk.CTkLabel(
            self.fields_scroll,
            text=f"系統鎖定保留鍵（不可刪除）：{', '.join(sys_keys)}",
            anchor="w",
            font=font_sec,
            text_color="gray75",
        )
        sys_lbl.grid(row=0, column=0, sticky="ew", padx=8, pady=(4, 8))

        for idx, f_def in enumerate(fields):
            row = ctk.CTkFrame(self.fields_scroll)
            row.grid(row=idx + 1, column=0, sticky="ew", padx=4, pady=3)
            row.grid_columnconfigure(0, weight=1)

            m_tag = "多行輸入" if f_def.get("multiline") else "單行輸入"
            var_prefix = "npc_ / player_" if etype == "character" else "scene_"
            info = f"#{idx + 1}  {f_def.get('label')}  [key: {f_def.get('key')}]  ({m_tag})  → 變數: {{{var_prefix}{f_def.get('key')}}}"
            ctk.CTkLabel(row, text=info, anchor="w", font=font_std).grid(row=0, column=0, sticky="w", padx=8, pady=6)

            btn_up = ctk.CTkButton(
                row, text="▲", width=36, font=font_btn,
                state="normal" if idx > 0 else "disabled",
                command=lambda i=idx: self._move_field(i, -1),
            )
            btn_up.grid(row=0, column=1, padx=2, pady=4)

            btn_dn = ctk.CTkButton(
                row, text="▼", width=36, font=font_btn,
                state="normal" if idx < len(fields) - 1 else "disabled",
                command=lambda i=idx: self._move_field(i, 1),
            )
            btn_dn.grid(row=0, column=2, padx=2, pady=4)

            btn_del = ctk.CTkButton(
                row, text="移除", width=60, font=font_btn,
                fg_color="#8B2E2E", hover_color="#6B2020",
                command=lambda i=idx: self._remove_field(i),
            )
            btn_del.grid(row=0, column=3, padx=(4, 8), pady=4)

    def _on_add_field(self) -> None:
        raw_key = self.ent_key.get().strip()
        label = self.ent_label.get().strip()
        if not raw_key or not label:
            messagebox.showwarning("輸入不完整", "請同時填寫英文鍵名 (key) 與中文標籤 (label)。", parent=self.dialog)
            return

        key = _sanitize_slug(raw_key, "")
        if not key:
            messagebox.showwarning("鍵名無效", "英文鍵名僅能包含英數字與底線。", parent=self.dialog)
            return

        schemas = load_schemas()
        etype = self.target_type.get()
        section = schemas[etype]
        reserved = set(section.get("system_keys", [])) | {"opening_override"}
        existing = {f["key"] for f in section.get("fields", [])}

        if key in reserved or key in existing:
            messagebox.showwarning("鍵名重複", f"鍵名「{key}」已存在或為系統保留鍵。", parent=self.dialog)
            return

        section["fields"].append({
            "key": key,
            "label": label,
            "multiline": bool(self.chk_multi_var.get()),
        })
        save_schemas(schemas)

        self.ent_key.delete(0, "end")
        self.ent_label.delete(0, "end")
        self.refresh_fields()
        self.on_schema_changed()

    def _move_field(self, index: int, direction: int) -> None:
        schemas = load_schemas()
        fields = schemas[self.target_type.get()]["fields"]
        target_idx = index + direction
        if 0 <= target_idx < len(fields):
            fields[index], fields[target_idx] = fields[target_idx], fields[index]
            save_schemas(schemas)
            self.refresh_fields()
            self.on_schema_changed()

    def _remove_field(self, index: int) -> None:
        schemas = load_schemas()
        fields = schemas[self.target_type.get()]["fields"]
        target = fields[index]
        if not messagebox.askyesno(
            "隱藏欄位確認",
            f"確定從結構中移除欄位「{target['label']} ({target['key']})」？\n（既有人物/場景 JSON 內的資料不會被刪除）",
            parent=self.dialog,
        ):
            return
        fields.pop(index)
        save_schemas(schemas)
        self.refresh_fields()
        self.on_schema_changed()

    def apply_fonts(self) -> None:
        font_std = make_font(0)
        font_small = make_font(-1)
        self.lbl_target.configure(font=font_std)
        self.seg_target.configure(font=font_std)
        self.lbl_notice.configure(font=font_small)
        self.ent_key.configure(font=font_std)
        self.ent_label.configure(font=font_std)
        self.chk_multi.configure(font=font_std)
        self.btn_add_field.configure(font=font_std)
        self.refresh_fields()


class PromptRulesEditorTab:
    """分頁 4：Prompt 規則模板編輯（編輯 data/prompts.json 與可用變數參考）"""

    PROMPT_SECTIONS = [
        ("system_template", "1. 總系統提示詞框架 (system_template)", 120),
        ("player_with_card", "2. 主角套用角色卡區塊 (player_with_card)", 70),
        ("player_without_card", "3. 主角未套用角色卡區塊 (player_without_card)", 70),
        ("rules_text", "4. 核心互動規則 (rules_text)", 95),
        ("nsfw_enabled_text", "5. 成人無限制模式宣告 (nsfw_enabled_text)", 70),
        ("nsfw_disabled_text", "6. 一般冒險模式宣告 (nsfw_disabled_text)", 70),
        ("summary_template", "7. 劇情記憶摘要外框 (summary_template)", 65),
    ]

    def __init__(self, parent: ctk.CTkFrame, dialog_window: ctk.CTkToplevel) -> None:
        self.parent = parent
        self.dialog = dialog_window
        self.textboxes: dict[str, ctk.CTkTextbox] = {}

        self._build_ui()
        self.load_values()

    def _build_ui(self) -> None:
        self.parent.grid_columnconfigure(0, weight=1)
        self.parent.grid_rowconfigure(1, weight=1)

        # 頂部可用變數參考列
        var_frame = ctk.CTkFrame(self.parent)
        var_frame.grid(row=0, column=0, sticky="ew", padx=6, pady=(6, 4))
        self.lbl_var_title = ctk.CTkLabel(var_frame, text="可用模板變數（點擊複製或直接輸入）：", anchor="w")
        self.lbl_var_title.pack(fill="x", padx=8, pady=(4, 2))

        self.txt_vars = ctk.CTkTextbox(var_frame, height=54, wrap="word")
        self.txt_vars.pack(fill="x", padx=8, pady=(0, 6))

        # 中央各區塊編輯器
        self.scroll = ctk.CTkScrollableFrame(self.parent)
        self.scroll.grid(row=1, column=0, sticky="nsew", padx=6, pady=4)
        self.scroll.grid_columnconfigure(0, weight=1)

        self.section_labels: list[ctk.CTkLabel] = []
        for key, title, height in self.PROMPT_SECTIONS:
            lbl = ctk.CTkLabel(self.scroll, text=title, anchor="w")
            lbl.pack(fill="x", padx=6, pady=(6, 2))
            self.section_labels.append(lbl)

            tb = ctk.CTkTextbox(self.scroll, height=height, wrap="word")
            tb.pack(fill="x", padx=6, pady=(0, 6))
            self.textboxes[key] = tb

        # 底部操作列
        footer = ctk.CTkFrame(self.parent, fg_color="transparent")
        footer.grid(row=2, column=0, sticky="ew", padx=8, pady=(4, 8))

        self.btn_reset = ctk.CTkButton(
            footer,
            text="還原預設範本",
            width=130,
            fg_color="#8B2E2E",
            hover_color="#6B2020",
            command=self._on_reset_defaults,
        )
        self.btn_reset.pack(side="left")

        self.lbl_status = ctk.CTkLabel(footer, text="", anchor="w")
        self.lbl_status.pack(side="left", padx=12, fill="x", expand=True)

        self.btn_save = ctk.CTkButton(
            footer,
            text="儲存 Prompt 規則",
            width=150,
            fg_color="#2E7D32",
            hover_color="#1B5E20",
            command=self._on_save,
        )
        self.btn_save.pack(side="right")

        self.apply_fonts()

    def refresh_variable_list(self) -> None:
        vars_str = "  ".join(get_available_variable_names())
        self.txt_vars.configure(state="normal")
        self.txt_vars.delete("1.0", "end")
        self.txt_vars.insert("1.0", vars_str)
        self.txt_vars.configure(state="disabled")

    def load_values(self) -> None:
        self.refresh_variable_list()
        prompts = load_prompts()
        for key, _, _ in self.PROMPT_SECTIONS:
            tb = self.textboxes[key]
            tb.delete("1.0", "end")
            tb.insert("1.0", str(prompts.get(key, "")))

    def _on_save(self) -> None:
        prompts = load_prompts()
        for key, _, _ in self.PROMPT_SECTIONS:
            prompts[key] = self.textboxes[key].get("1.0", "end-1c")
        save_prompts(prompts)
        self.lbl_status.configure(text="已成功儲存至 data/prompts.json")

    def _on_reset_defaults(self) -> None:
        if not messagebox.askyesno(
            "還原預設確認",
            "確定要將所有 Prompt 模板還原為系統出廠預設值嗎？\n（目前的自訂修改將會被覆蓋）",
            parent=self.dialog,
        ):
            return
        reset_prompts_to_default()
        self.load_values()
        self.lbl_status.configure(text="已還原為系統預設 Prompt 範本。")

    def apply_fonts(self) -> None:
        font_sec = make_font(0, bold=True)
        font_std = make_font(0)
        font_small = make_font(-1)

        self.lbl_var_title.configure(font=font_small)
        self.txt_vars.configure(font=font_small)
        for lbl in self.section_labels:
            lbl.configure(font=font_sec)
        for tb in self.textboxes.values():
            tb.configure(font=font_std)
        self.btn_reset.configure(font=font_std)
        self.btn_save.configure(font=font_std)
        self.lbl_status.configure(font=font_small)