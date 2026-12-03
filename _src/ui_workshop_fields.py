import re
from tkinter import messagebox
from typing import Callable
import customtkinter as ctk

from data_schema import (
    load_scenario_schema_scene,
    save_scenario_schema_scene,
    load_scenario_schema_char,
    save_scenario_schema_char,
)
from ui_theme import register_font_listener, unregister_font_listener, make_font

_KEY_FILTER = re.compile(r"[^a-zA-Z0-9_]")


def _sanitize_field_key(raw: str) -> str:
    cleaned = _KEY_FILTER.sub("_", raw.strip()).strip("_").lower()
    if cleaned and cleaned[0].isdigit():
        cleaned = f"f_{cleaned}"
    return cleaned


class WorkshopFieldsDialog(ctk.CTkToplevel):
    """步驟 1：欄位編輯器（針對指定 scenario_id 編輯 schema_scene.json 與 schema_char.json）"""

    TAB_SCENE = "劇本欄位 (schema_scene.json)"
    TAB_CHAR = "角色欄位 (schema_char.json)"

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        scenario_id: str,
        on_changed_callback: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(master)
        self.scenario_id = scenario_id
        self.on_changed_callback = on_changed_callback

        self.target_var = ctk.StringVar(value=self.TAB_SCENE)

        self.title(f"步驟 1：欄位編輯器 — [{self.scenario_id}]")
        self.geometry("840x620")
        self.minsize(720, 500)

        self.transient(master)
        self.grab_set()

        self._build_ui()
        self._refresh_fields()
        register_font_listener(self._apply_fonts)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # === 1. 頂部目標切換列 ===
        top_bar = ctk.CTkFrame(self)
        top_bar.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        top_bar.grid_columnconfigure(2, weight=1)

        self.lbl_target = ctk.CTkLabel(top_bar, text="編輯結構對象：")
        self.lbl_target.grid(row=0, column=0, padx=(10, 6), pady=8)

        self.seg_target = ctk.CTkSegmentedButton(
            top_bar,
            values=[self.TAB_SCENE, self.TAB_CHAR],
            variable=self.target_var,
            command=lambda _v: self._refresh_fields(),
        )
        self.seg_target.grid(row=0, column=1, padx=4, pady=8)

        self.lbl_notice = ctk.CTkLabel(
            top_bar,
            text="※ 非破壞性移除：移除欄位僅從表單隱藏，既有 JSON 舊值仍保留。",
            text_color="#F0B429",
            anchor="e",
        )
        self.lbl_notice.grid(row=0, column=2, sticky="e", padx=(8, 10), pady=8)

        # === 2. 新增欄位輸入列 ===
        add_bar = ctk.CTkFrame(self)
        add_bar.grid(row=1, column=0, sticky="ew", padx=12, pady=4)
        add_bar.grid_columnconfigure(1, weight=1)

        self.ent_key = ctk.CTkEntry(
            add_bar,
            placeholder_text="英文鍵名 key (如 money / mana)",
            width=200,
        )
        self.ent_key.grid(row=0, column=0, padx=(10, 6), pady=8)
        self.ent_key.bind("<KeyRelease>", self._on_key_typing)

        self.ent_label = ctk.CTkEntry(
            add_bar,
            placeholder_text="中文顯示標籤 label (如 持有金錢 / 靈力值)",
        )
        self.ent_label.grid(row=0, column=1, sticky="ew", padx=6, pady=8)

        self.chk_multi_var = ctk.BooleanVar(value=False)
        self.chk_multi = ctk.CTkCheckBox(
            add_bar,
            text="多行文字框 (multiline)",
            variable=self.chk_multi_var,
        )
        self.chk_multi.grid(row=0, column=2, padx=8, pady=8)

        self.btn_add = ctk.CTkButton(
            add_bar,
            text="＋ 新增欄位",
            width=116,
            fg_color="#2E7D32",
            hover_color="#1B5E20",
            command=self._on_add_field,
        )
        self.btn_add.grid(row=0, column=3, padx=(4, 10), pady=8)

        # === 3. 現有欄位清單捲動區 ===
        self.scroll = ctk.CTkScrollableFrame(self)
        self.scroll.grid(row=2, column=0, sticky="nsew", padx=12, pady=4)
        self.scroll.grid_columnconfigure(0, weight=1)

        # === 4. 底部操作列 ===
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=3, column=0, sticky="ew", padx=12, pady=(6, 12))
        footer.grid_columnconfigure(0, weight=1)

        self.lbl_status = ctk.CTkLabel(footer, text="", anchor="w", text_color="#81C784")
        self.lbl_status.grid(row=0, column=0, sticky="w")

        self.btn_close = ctk.CTkButton(
            footer,
            text="完成關閉",
            width=110,
            command=self._on_close,
        )
        self.btn_close.grid(row=0, column=1, sticky="e")

        self._apply_fonts()

    def _is_scene_target(self) -> bool:
        return self.target_var.get() == self.TAB_SCENE

    def _load_current_schema(self) -> dict:
        if self._is_scene_target():
            return load_scenario_schema_scene(self.scenario_id)
        return load_scenario_schema_char(self.scenario_id)

    def _save_current_schema(self, schema: dict) -> None:
        if self._is_scene_target():
            save_scenario_schema_scene(self.scenario_id, schema)
        else:
            save_scenario_schema_char(self.scenario_id, schema)
        if self.on_changed_callback:
            self.on_changed_callback()

    def _on_key_typing(self, _event=None) -> None:
        """即時過濾英文鍵名中的非法字元"""
        raw = self.ent_key.get()
        cleaned = _KEY_FILTER.sub("", raw)
        if cleaned != raw:
            pos = self.ent_key.index("insert")
            self.ent_key.delete(0, "end")
            self.ent_key.insert(0, cleaned)
            try:
                self.ent_key.icursor(max(0, pos - 1))
            except Exception:
                pass

    def _refresh_fields(self) -> None:
        for child in self.scroll.winfo_children():
            child.destroy()

        schema = self._load_current_schema()
        sys_keys = schema.get("system_keys", [])
        fields = schema.get("fields", [])
        is_scene = self._is_scene_target()

        font_sec = make_font(0, bold=True)
        font_std = make_font(0)
        font_small = make_font(-1)
        font_btn = make_font(-1)

        # 系統鎖定保留鍵提示列
        sys_box = ctk.CTkFrame(self.scroll, fg_color="gray20")
        sys_box.grid(row=0, column=0, sticky="ew", padx=4, pady=(4, 8))
        ctk.CTkLabel(
            sys_box,
            text=f"🔒 系統鎖定保留鍵（不可刪除或覆蓋）：{', '.join(sys_keys)}",
            anchor="w",
            font=font_sec,
            text_color="#8AB4F8",
        ).pack(fill="x", padx=10, pady=8)

        if not fields:
            ctk.CTkLabel(
                self.scroll,
                text="目前尚未定義任何自訂動態欄位，請由上方輸入框新增。",
                font=font_std,
                text_color="gray70",
            ).grid(row=1, column=0, pady=24)
            return

        for idx, f_def in enumerate(fields):
            row = ctk.CTkFrame(self.scroll, border_width=1, border_color="gray30")
            row.grid(row=idx + 1, column=0, sticky="ew", padx=4, pady=3)
            row.grid_columnconfigure(0, weight=1)

            fkey = f_def.get("key", "")
            flabel = f_def.get("label", fkey)
            is_multi = bool(f_def.get("multiline", False))
            mode_tag = "多行文字" if is_multi else "單行文字"
            var_hint = (
                f"{{scene_{fkey}}}"
                if is_scene
                else f"{{npc_{fkey}}} / {{player_{fkey}}}"
            )

            info_frame = ctk.CTkFrame(row, fg_color="transparent")
            info_frame.grid(row=0, column=0, sticky="ew", padx=10, pady=6)
            info_frame.grid_columnconfigure(0, weight=1)

            ctk.CTkLabel(
                info_frame,
                text=f"#{idx + 1}   {flabel}   [key: {fkey}]   ({mode_tag})",
                anchor="w",
                font=font_std,
            ).grid(row=0, column=0, sticky="w")

            ctk.CTkLabel(
                info_frame,
                text=f"Prompt 可用變數：{var_hint}",
                anchor="w",
                font=font_small,
                text_color="#81C784",
            ).grid(row=1, column=0, sticky="w")

            btn_up = ctk.CTkButton(
                row,
                text="▲ 上移",
                width=68,
                height=28,
                font=font_btn,
                state="normal" if idx > 0 else "disabled",
                command=lambda i=idx: self._move_field(i, -1),
            )
            btn_up.grid(row=0, column=1, padx=3, pady=6)

            btn_dn = ctk.CTkButton(
                row,
                text="▼ 下移",
                width=68,
                height=28,
                font=font_btn,
                state="normal" if idx < len(fields) - 1 else "disabled",
                command=lambda i=idx: self._move_field(i, 1),
            )
            btn_dn.grid(row=0, column=2, padx=3, pady=6)

            btn_del = ctk.CTkButton(
                row,
                text="移除",
                width=64,
                height=28,
                font=font_btn,
                fg_color="#8B2E2E",
                hover_color="#6B2020",
                command=lambda i=idx: self._remove_field(i),
            )
            btn_del.grid(row=0, column=3, padx=(4, 10), pady=6)

    def _on_add_field(self) -> None:
        raw_key = self.ent_key.get().strip()
        label = self.ent_label.get().strip()
        if not raw_key or not label:
            messagebox.showwarning(
                "輸入不完整",
                "請同時填寫英文鍵名 (key) 與中文顯示標籤 (label)。",
                parent=self,
            )
            return

        key = _sanitize_field_key(raw_key)
        if not key:
            messagebox.showwarning(
                "鍵名無效",
                "英文鍵名僅能包含英文字母、數字與底線。",
                parent=self,
            )
            return

        schema = self._load_current_schema()
        reserved = set(schema.get("system_keys", [])) | {"id", "name", "first_message", "opening_override"}
        existing = {f.get("key") for f in schema.get("fields", [])}

        if key in reserved or key in existing:
            messagebox.showwarning(
                "鍵名重複或受保護",
                f"鍵名「{key}」已存在或為系統保留鍵，請更換其他英文鍵名。",
                parent=self,
            )
            return

        schema["fields"].append({
            "key": key,
            "label": label,
            "multiline": bool(self.chk_multi_var.get()),
        })
        self._save_current_schema(schema)

        self.ent_key.delete(0, "end")
        self.ent_label.delete(0, "end")
        self.lbl_status.configure(text=f"已新增欄位「{label} ({key})」並同步儲存。")
        self._refresh_fields()

    def _move_field(self, index: int, direction: int) -> None:
        schema = self._load_current_schema()
        fields = schema.get("fields", [])
        target_idx = index + direction
        if 0 <= target_idx < len(fields):
            fields[index], fields[target_idx] = fields[target_idx], fields[index]
            self._save_current_schema(schema)
            self.lbl_status.configure(text="已更新欄位排序。")
            self._refresh_fields()

    def _remove_field(self, index: int) -> None:
        schema = self._load_current_schema()
        fields = schema.get("fields", [])
        if not (0 <= index < len(fields)):
            return
        target = fields[index]
        ans = messagebox.askyesno(
            "非破壞性移除確認",
            f"確定要從結構定義中移除欄位「{target.get('label')} ({target.get('key')})」嗎？\n\n"
            "※ 既有劇本或角色卡檔案中的該欄位數值仍會安全保留，不會遺失。",
            parent=self,
        )
        if not ans:
            return
        fields.pop(index)
        self._save_current_schema(schema)
        self.lbl_status.configure(text=f"已移除欄位「{target.get('label')}」（保留既有資料）。")
        self._refresh_fields()

    def _apply_fonts(self) -> None:
        if not self.winfo_exists():
            return
        font_std = make_font(0)
        font_small = make_font(-1)

        self.lbl_target.configure(font=font_std)
        self.seg_target.configure(font=font_small)
        self.lbl_notice.configure(font=font_small)
        self.ent_key.configure(font=font_std)
        self.ent_label.configure(font=font_std)
        self.chk_multi.configure(font=font_small)
        self.btn_add.configure(font=font_std)
        self.lbl_status.configure(font=font_small)
        self.btn_close.configure(font=font_std)
        self._refresh_fields()

    def _on_close(self) -> None:
        unregister_font_listener(self._apply_fonts)
        self.destroy()