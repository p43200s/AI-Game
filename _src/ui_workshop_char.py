import copy
import os
import subprocess
import tempfile
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog
from typing import Callable
import customtkinter as ctk

from data_schema import load_scenario_schema_char
from data_store import (
    sanitize_id,
    list_scenario_characters,
    load_scenario_character,
    save_scenario_character,
    delete_scenario_character,
    get_character_card_path,
)
from png_card import PNG_SIGNATURE
from ui_theme import register_font_listener, unregister_font_listener, make_font

PREVIEW_SIZE = 148


def _convert_image_to_standard_png(src_path: Path) -> Path:
    """
    無外部依賴圖片轉換器：
    - 若為標準 PNG 檔案，直接回傳原路徑。
    - 若為 JPG / BMP / GIF / WEBP 等非 PNG 格式，透過 Windows 內建 PowerShell (System.Drawing)
      轉存為暫存標準 PNG 檔案，確保後續可無損注入 chara metadata。
    """
    raw_head = src_path.read_bytes()[:8]
    if raw_head == PNG_SIGNATURE:
        return src_path

    if os.name != "nt":
        raise RuntimeError("目前作業系統不支援自動轉檔，請先將圖片轉存為標準 .png 格式後再匯入。")

    fd, tmp_name = tempfile.mkstemp(prefix="lorebox_avatar_", suffix=".png")
    os.close(fd)
    tmp_png = Path(tmp_name)

    src_escaped = str(src_path.resolve()).replace("'", "''")
    dst_escaped = str(tmp_png.resolve()).replace("'", "''")
    ps_script = (
        "Add-Type -AssemblyName System.Drawing; "
        f"$img = [System.Drawing.Image]::FromFile('{src_escaped}'); "
        "try { "
        f"  $img.Save('{dst_escaped}', [System.Drawing.Imaging.ImageFormat]::Png); "
        "} finally { "
        "  $img.Dispose(); "
        "}"
    )

    creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
        capture_output=True,
        text=True,
        timeout=15,
        creationflags=creation_flags,
    )
    if proc.returncode != 0 or not tmp_png.exists() or tmp_png.stat().st_size == 0:
        tmp_png.unlink(missing_ok=True)
        err_msg = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"無法將圖片轉換為標準 PNG 格式：{err_msg or '不支援的圖片編碼'}")

    return tmp_png


def _load_scaled_photo(png_path: Path | None, target_size: int = PREVIEW_SIZE) -> tk.PhotoImage | None:
    """使用內建 tk.PhotoImage 載入 PNG 並等比例縮放至接近 target_size x target_size"""
    if png_path is None or not png_path.exists() or png_path.suffix.lower() != ".png":
        return None
    try:
        raw_img = tk.PhotoImage(file=str(png_path))
        w = raw_img.width()
        h = raw_img.height()
        if w <= 0 or h <= 0:
            return None

        max_dim = max(w, h)
        if max_dim > target_size:
            factor = max(1, round(max_dim / target_size))
            return raw_img.subsample(factor, factor)
        if max_dim < target_size // 2:
            factor = max(1, round(target_size / max_dim))
            return raw_img.zoom(factor, factor)
        return raw_img
    except Exception:
        return None


class WorkshopCharDialog(ctk.CTkToplevel):
    """步驟 3：角色編輯器（管理劇本專屬角色卡、動態屬性表單與 PNG 大頭照 metadata 封裝）"""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        scenario_id: str,
        on_changed_callback: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(master)
        self.scenario_id = scenario_id
        self.on_changed_callback = on_changed_callback

        self.chars: list[tuple[str, dict]] = []
        self.selected_char_id: str = ""
        self.dynamic_widgets: dict[str, tuple[ctk.CTkBaseClass, bool]] = {}

        # 暫存待寫入的新匯入大頭照路徑（以及是否為暫存轉檔檔案）
        self._pending_avatar_png: Path | None = None
        self._pending_is_temp: bool = False
        self._preview_photo_ref: tk.PhotoImage | None = None

        self.title(f"步驟 3：角色編輯器 — [{self.scenario_id}]")
        self.geometry("960x680")
        self.minsize(820, 560)

        self.transient(master)
        self.grab_set()

        self._build_ui()
        self._reload_all()
        register_font_listener(self._apply_fonts)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # === 1. 左側角色清單與 CRUD 控制 ===
        left_panel = ctk.CTkFrame(self, width=250)
        left_panel.grid(row=0, column=0, sticky="nsew", padx=(12, 6), pady=12)
        left_panel.grid_propagate(False)
        left_panel.grid_rowconfigure(2, weight=1)
        left_panel.grid_columnconfigure(0, weight=1)

        self.lbl_list_title = ctk.CTkLabel(left_panel, text="劇本專屬角色卡", anchor="w")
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

        # === 2. 右側：上方大頭照預覽與匯入區 + 中央動態表單區 + 底部儲存列 ===
        right_panel = ctk.CTkFrame(self)
        right_panel.grid(row=0, column=1, sticky="nsew", padx=(6, 12), pady=12)
        right_panel.grid_rowconfigure(1, weight=1)
        right_panel.grid_columnconfigure(0, weight=1)

        # 2a. 大頭照預覽與 PNG 封裝控制卡
        avatar_card = ctk.CTkFrame(right_panel)
        avatar_card.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))
        avatar_card.grid_columnconfigure(1, weight=1)

        avatar_box = ctk.CTkFrame(avatar_card, width=PREVIEW_SIZE, height=PREVIEW_SIZE, fg_color="gray20")
        avatar_box.grid(row=0, column=0, padx=12, pady=10)
        avatar_box.grid_propagate(False)

        self.lbl_avatar_preview = tk.Label(
            avatar_box,
            text="無頭像",
            bg="#2B3A4A",
            fg="#DCE4EE",
        )
        self.lbl_avatar_preview.place(
            relx=0.5, rely=0.5, anchor="center", width=PREVIEW_SIZE, height=PREVIEW_SIZE
        )

        avatar_ctrl = ctk.CTkFrame(avatar_card, fg_color="transparent")
        avatar_ctrl.grid(row=0, column=1, sticky="nsew", padx=(0, 12), pady=10)
        avatar_ctrl.grid_columnconfigure(0, weight=1)

        self.lbl_avatar_title = ctk.CTkLabel(
            avatar_ctrl,
            text="PNG 角色卡封面大頭照（內嵌 chara metadata）",
            anchor="w",
        )
        self.lbl_avatar_title.grid(row=0, column=0, sticky="w", pady=(2, 4))

        self.lbl_avatar_status = ctk.CTkLabel(
            avatar_ctrl,
            text="尚未選擇角色",
            anchor="w",
            justify="left",
            wraplength=420,
            text_color="gray75",
        )
        self.lbl_avatar_status.grid(row=1, column=0, sticky="w", pady=(0, 8))

        btn_img_row = ctk.CTkFrame(avatar_ctrl, fg_color="transparent")
        btn_img_row.grid(row=2, column=0, sticky="w")

        self.btn_import_img = ctk.CTkButton(
            btn_img_row,
            text="匯入大頭照 (.png / .jpg)",
            width=185,
            fg_color="#1F6AA5",
            hover_color="#144870",
            command=self._on_import_avatar,
        )
        self.btn_import_img.pack(side="left", padx=(0, 8))

        self.btn_clear_pending = ctk.CTkButton(
            btn_img_row,
            text="取消待匯入圖片",
            width=125,
            fg_color="gray30",
            hover_color="gray40",
            state="disabled",
            command=self._on_cancel_pending_avatar,
        )
        self.btn_clear_pending.pack(side="left")

        # 2b. 中央動態表單區
        self.form_scroll = ctk.CTkScrollableFrame(right_panel)
        self.form_scroll.grid(row=1, column=0, sticky="nsew", padx=8, pady=4)
        self.form_scroll.grid_columnconfigure(0, weight=1)

        # 2c. 底部儲存列
        footer = ctk.CTkFrame(right_panel, fg_color="transparent")
        footer.grid(row=2, column=0, sticky="ew", padx=10, pady=(4, 10))
        footer.grid_columnconfigure(0, weight=1)

        self.lbl_save_hint = ctk.CTkLabel(footer, text="", anchor="w", text_color="#81C784")
        self.lbl_save_hint.grid(row=0, column=0, sticky="w")

        self.btn_save = ctk.CTkButton(
            footer,
            text="儲存角色卡 (PNG)",
            width=155,
            fg_color="#2E7D32",
            hover_color="#1B5E20",
            command=self._on_save,
        )
        self.btn_save.grid(row=0, column=1, padx=4)

        self.btn_close = ctk.CTkButton(
            footer,
            text="關閉",
            width=90,
            fg_color="gray30",
            hover_color="gray40",
            command=self._on_close,
        )
        self.btn_close.grid(row=0, column=2, padx=(6, 0))

        self._apply_fonts()

    def _cleanup_pending_temp(self) -> None:
        if self._pending_is_temp and self._pending_avatar_png is not None:
            self._pending_avatar_png.unlink(missing_ok=True)
        self._pending_avatar_png = None
        self._pending_is_temp = False

    def _reload_all(self) -> None:
        self._cleanup_pending_temp()
        self.chars = list_scenario_characters(self.scenario_id)
        if not self.chars:
            self.selected_char_id = ""
        else:
            valid_ids = [cid for cid, _ in self.chars]
            if self.selected_char_id not in valid_ids:
                self.selected_char_id = valid_ids[0]

        self._rebuild_list()
        self._refresh_avatar_preview()
        self._rebuild_form()

    def _rebuild_list(self) -> None:
        for child in self.list_scroll.winfo_children():
            child.destroy()

        font_btn = make_font(-1)
        for idx, (cid, data) in enumerate(self.chars):
            is_sel = (cid == self.selected_char_id)
            c_name = str(data.get("name", cid) or cid)
            btn = ctk.CTkButton(
                self.list_scroll,
                text=f"{c_name}\n(char_{cid}.png)",
                anchor="w",
                font=font_btn,
                fg_color="#1F6AA5" if is_sel else "gray25",
                hover_color="#144870" if is_sel else "gray35",
                command=lambda target_id=cid: self._on_select(target_id),
            )
            btn.grid(row=idx, column=0, sticky="ew", padx=2, pady=3)

    def _on_select(self, cid: str) -> None:
        self._cleanup_pending_temp()
        self.selected_char_id = cid
        self.lbl_save_hint.configure(text="")
        self._rebuild_list()
        self._refresh_avatar_preview()
        self._rebuild_form()

    def _refresh_avatar_preview(self) -> None:
        if not self.selected_char_id:
            self._preview_photo_ref = None
            self.lbl_avatar_preview.configure(image="", text="無")
            self.lbl_avatar_status.configure(text="請先新增或選擇一張角色卡。")
            self.btn_import_img.configure(state="disabled")
            self.btn_clear_pending.configure(state="disabled")
            return

        self.btn_import_img.configure(state="normal")
        char_data = load_scenario_character(self.scenario_id, self.selected_char_id)
        c_name = str(char_data.get("name", self.selected_char_id))

        if self._pending_avatar_png is not None and self._pending_avatar_png.exists():
            target_png = self._pending_avatar_png
            status_txt = (
                f"待寫入新頭像：{target_png.name}\n"
                "※ 點擊下方「儲存角色卡 (PNG)」後將正式封裝寫入 char_"
                f"{self.selected_char_id}.png。"
            )
            self.btn_clear_pending.configure(state="normal")
        else:
            target_png = get_character_card_path(self.scenario_id, self.selected_char_id)
            if target_png and target_png.suffix.lower() == ".png":
                status_txt = f"目前檔案：{target_png.name}（已封裝 chara metadata）"
            elif target_png:
                status_txt = f"目前檔案：{target_png.name}（純 JSON，儲存後將自動升級為 PNG 卡片）"
            else:
                status_txt = "尚未產生 PNG 檔案，儲存時將自動生成預設卡面底圖。"
            self.btn_clear_pending.configure(state="disabled")

        self.lbl_avatar_status.configure(text=status_txt)
        photo = _load_scaled_photo(target_png, target_size=PREVIEW_SIZE)
        self._preview_photo_ref = photo

        if photo is not None:
            self.lbl_avatar_preview.configure(image=photo, text="")
        else:
            initial = c_name.strip()[:1] if c_name.strip() else "角"
            self.lbl_avatar_preview.configure(image="", text=initial)

    def _on_import_avatar(self) -> None:
        if not self.selected_char_id:
            return
        file_str = filedialog.askopenfilename(
            parent=self,
            title="選擇角色大頭照圖片",
            filetypes=[
                ("支援的圖片格式", "*.png;*.jpg;*.jpeg;*.bmp;*.gif"),
                ("PNG 圖片", "*.png"),
                ("JPEG 圖片", "*.jpg;*.jpeg"),
                ("所有檔案", "*.*"),
            ],
        )
        if not file_str:
            return

        src_path = Path(file_str)
        if not src_path.exists():
            return

        try:
            converted_png = _convert_image_to_standard_png(src_path)
        except Exception as e:
            messagebox.showerror(
                "圖片匯入失敗",
                f"無法讀取或轉換所選圖片：\n{e}\n\n建議使用標準 .png 或 .jpg 圖片檔。",
                parent=self,
            )
            return

        self._cleanup_pending_temp()
        self._pending_avatar_png = converted_png
        self._pending_is_temp = (converted_png != src_path)
        self._refresh_avatar_preview()

    def _on_cancel_pending_avatar(self) -> None:
        self._cleanup_pending_temp()
        self._refresh_avatar_preview()

    def _rebuild_form(self) -> None:
        for child in self.form_scroll.winfo_children():
            child.destroy()
        self.dynamic_widgets.clear()

        if not self.selected_char_id:
            ctk.CTkLabel(
                self.form_scroll,
                text="目前劇本尚無任何角色卡，請點擊左側「新增」。",
                font=make_font(0),
            ).pack(pady=30)
            return

        char_data = load_scenario_character(self.scenario_id, self.selected_char_id)
        schema_char = load_scenario_schema_char(self.scenario_id)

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
            text="角色識別碼 id（系統鎖定唯讀，對應 char_<id>.png）",
            anchor="w",
            font=font_lbl,
        ).pack(fill="x", padx=8, pady=(4, 2))
        ent_id = ctk.CTkEntry(self.form_scroll, font=font_inp)
        ent_id.insert(0, str(char_data.get("id", self.selected_char_id)))
        ent_id.configure(state="disabled")
        ent_id.pack(fill="x", padx=8, pady=(0, 6))
        self.dynamic_widgets["id"] = (ent_id, False)

        # 2. name
        ctk.CTkLabel(
            self.form_scroll,
            text="角色顯示名稱 name（必填）",
            anchor="w",
            font=font_lbl,
        ).pack(fill="x", padx=8, pady=(4, 2))
        ent_name = ctk.CTkEntry(self.form_scroll, font=font_inp)
        ent_name.insert(0, str(char_data.get("name", "")))
        ent_name.pack(fill="x", padx=8, pady=(0, 6))
        self.dynamic_widgets["name"] = (ent_name, False)

        # 3. first_message
        ctk.CTkLabel(
            self.form_scroll,
            text="預設開場白 first_message（作為 NPC 開局時的第一句話；支援 {player}、{scene_name}）",
            anchor="w",
            font=font_lbl,
        ).pack(fill="x", padx=8, pady=(4, 2))
        txt_open = ctk.CTkTextbox(self.form_scroll, height=96, wrap="word", font=font_inp)
        txt_open.insert("1.0", str(char_data.get("first_message", "") or ""))
        txt_open.pack(fill="x", padx=8, pady=(0, 10))
        self.dynamic_widgets["first_message"] = (txt_open, True)

        # === 自訂動態欄位 (schema_char.json) ===
        ctk.CTkLabel(
            self.form_scroll,
            text="【角色自訂設定欄位 (schema_char.json)】",
            anchor="w",
            font=font_sec,
            text_color="#F0B429",
        ).pack(fill="x", padx=8, pady=(6, 4))

        fields = schema_char.get("fields", [])
        if not fields:
            ctk.CTkLabel(
                self.form_scroll,
                text="（尚未在步驟 1 定義任何自訂角色欄位）",
                anchor="w",
                font=font_inp,
                text_color="gray70",
            ).pack(fill="x", padx=8, pady=6)
            return

        for f_def in fields:
            fkey = f_def.get("key", "")
            flabel = f_def.get("label", fkey)
            multiline = bool(f_def.get("multiline", False))
            val = str(char_data.get(fkey, "") or "")

            ctk.CTkLabel(
                self.form_scroll,
                text=f"{flabel}   [key: {fkey}  |  變數: {{npc_{fkey}}} / {{player_{fkey}}}]",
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
        if not self.selected_char_id:
            return

        current_data = load_scenario_character(self.scenario_id, self.selected_char_id)
        updated = copy.deepcopy(current_data)

        for key, (widget, is_multiline) in self.dynamic_widgets.items():
            if key == "id":
                continue
            if is_multiline:
                updated[key] = widget.get("1.0", "end-1c").strip()
            else:
                updated[key] = widget.get().strip()

        if not updated.get("name"):
            messagebox.showwarning("欄位必填", "角色顯示名稱 (name) 不可為空！", parent=self)
            return

        src_png = (
            self._pending_avatar_png
            if (self._pending_avatar_png is not None and self._pending_avatar_png.exists())
            else None
        )

        try:
            saved_path = save_scenario_character(
                scenario_id=self.scenario_id,
                char_id=self.selected_char_id,
                char_data=updated,
                source_png_path=src_png,
            )
        except Exception as e:
            messagebox.showerror("儲存角色卡失敗", f"寫入 PNG 角色卡時發生錯誤：\n{e}", parent=self)
            return

        self.lbl_save_hint.configure(text=f"已封裝儲存：{saved_path.name}")
        self._reload_all()
        if self.on_changed_callback:
            self.on_changed_callback()

    def _on_new(self) -> None:
        raw_id = simpledialog.askstring(
            "新增角色卡",
            "請輸入新角色的英文識別碼 ID（將建立 char_<id>.png，例如 aria）：",
            parent=self,
        )
        if not raw_id or not raw_id.strip():
            return

        cid = sanitize_id(raw_id, "new_char")
        if get_character_card_path(self.scenario_id, cid) is not None:
            messagebox.showwarning("角色已存在", f"角色識別碼「{cid}」已存在，請使用其他 ID。", parent=self)
            return

        raw_name = simpledialog.askstring(
            "角色名稱",
            "請輸入角色顯示名稱：",
            initialvalue=cid,
            parent=self,
        )
        if raw_name is None:
            return

        new_char = {
            "id": cid,
            "name": raw_name.strip() or cid,
            "first_message": "你好，{player}。",
        }
        save_scenario_character(self.scenario_id, cid, new_char)
        self.selected_char_id = cid
        self.lbl_save_hint.configure(text=f"已新增角色卡：char_{cid}.png")
        self._reload_all()
        if self.on_changed_callback:
            self.on_changed_callback()

    def _on_duplicate(self) -> None:
        if not self.selected_char_id:
            return

        raw_id = simpledialog.askstring(
            "複製角色卡",
            f"正在複製「{self.selected_char_id}」（含大頭照與所有設定），\n請輸入新角色的英文識別碼 ID：",
            initialvalue=f"{self.selected_char_id}_copy",
            parent=self,
        )
        if not raw_id or not raw_id.strip():
            return

        new_cid = sanitize_id(raw_id, f"{self.selected_char_id}_copy")
        if get_character_card_path(self.scenario_id, new_cid) is not None:
            messagebox.showwarning("角色已存在", f"角色識別碼「{new_cid}」已存在。", parent=self)
            return

        src_data = load_scenario_character(self.scenario_id, self.selected_char_id)
        src_path = get_character_card_path(self.scenario_id, self.selected_char_id)
        src_png = src_path if (src_path and src_path.suffix.lower() == ".png") else None

        cloned = copy.deepcopy(src_data)
        cloned["id"] = new_cid
        cloned["name"] = f"{cloned.get('name', new_cid)} (複製)"

        save_scenario_character(
            scenario_id=self.scenario_id,
            char_id=new_cid,
            char_data=cloned,
            source_png_path=src_png,
        )
        self.selected_char_id = new_cid
        self.lbl_save_hint.configure(text=f"已複製為：char_{new_cid}.png")
        self._reload_all()
        if self.on_changed_callback:
            self.on_changed_callback()

    def _on_delete(self) -> None:
        if not self.selected_char_id:
            return
        if len(self.chars) <= 1:
            messagebox.showwarning("無法刪除", "每個劇本至少需保留一張角色卡。", parent=self)
            return

        ans = messagebox.askyesno(
            "刪除角色卡確認",
            f"確定要永久刪除角色卡「char_{self.selected_char_id}.png」嗎？",
            parent=self,
        )
        if not ans:
            return

        delete_scenario_character(self.scenario_id, self.selected_char_id)
        self.selected_char_id = ""
        self.lbl_save_hint.configure(text="已刪除選定角色卡。")
        self._reload_all()
        if self.on_changed_callback:
            self.on_changed_callback()

    def _apply_fonts(self) -> None:
        if not self.winfo_exists():
            return
        font_sec = make_font(0, bold=True)
        font_btn = make_font(-1)
        font_std = make_font(0)

        self.lbl_list_title.configure(font=font_sec)
        self.lbl_avatar_title.configure(font=font_sec)
        self.lbl_avatar_status.configure(font=font_btn)
        self.lbl_avatar_preview.configure(font=make_font(12, bold=True))

        for btn in (
            self.btn_new,
            self.btn_dup,
            self.btn_del,
            self.btn_import_img,
            self.btn_clear_pending,
            self.btn_close,
        ):
            btn.configure(font=font_btn)
        self.btn_save.configure(font=font_std)
        self.lbl_save_hint.configure(font=font_btn)

        self._rebuild_list()
        self._rebuild_form()

    def _on_close(self) -> None:
        self._cleanup_pending_temp()
        unregister_font_listener(self._apply_fonts)
        self.destroy()