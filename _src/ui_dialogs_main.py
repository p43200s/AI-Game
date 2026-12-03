from pathlib import Path
import tkinter as tk
from tkinter import messagebox
from typing import Callable
import customtkinter as ctk

from data_schema import load_scenario_schema_scene, load_scenario_schema_char
from data_store import (
    list_scenarios,
    list_scenario_characters,
    list_saves,
    delete_session,
    get_character_card_path,
)
from ui_theme import (
    DEFAULT_GLOBAL_FONT_FAMILY,
    DEFAULT_GLOBAL_FONT_SIZE,
    DEFAULT_CHAT_FONT_FAMILY,
    DEFAULT_CHAT_FONT_SIZE,
    MIN_FONT_SIZE,
    MAX_FONT_SIZE,
    get_available_fonts,
    get_ui_font_config,
    update_ui_font_config,
    register_font_listener,
    unregister_font_listener,
    make_font,
)


def _load_scaled_avatar(png_path: Path | None, target_size: int = 140) -> tk.PhotoImage | None:
    """使用 Python 內建 tk.PhotoImage 等比例縮放角色卡 PNG 至約 target_size x target_size"""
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


class ScenarioSelectorDialog(ctk.CTkToplevel):
    """1. 劇本選擇器彈窗：掃描 data/scenarios/、檢視關鍵設定欄位並切換劇本"""

    def __init__(
        self,
        master: ctk.CTk,
        current_scenario_id: str,
        on_selected: Callable[[str], None],
        has_active_chat: bool = False,
    ) -> None:
        super().__init__(master)
        self.current_scenario_id = current_scenario_id
        self.selected_scenario_id = current_scenario_id
        self.on_selected = on_selected
        self.has_active_chat = has_active_chat

        self.scenarios: list[tuple[str, dict]] = []
        self._card_frames: dict[str, ctk.CTkFrame] = {}

        self.title("選擇劇本 (Scenario Selector)")
        self.geometry("760x580")
        self.minsize(640, 480)

        self.transient(master)
        self.grab_set()

        self._build_ui()
        self._load_scenarios()
        register_font_listener(self._apply_fonts)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # 頂部說明列
        header = ctk.CTkFrame(self)
        header.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        header.grid_columnconfigure(0, weight=1)

        self.lbl_title = ctk.CTkLabel(
            header,
            text="可用劇本清單（點擊卡片檢視並選定劇本）：",
            anchor="w",
        )
        self.lbl_title.grid(row=0, column=0, sticky="w", padx=10, pady=(8, 2))

        self.lbl_sub = ctk.CTkLabel(
            header,
            text="※ 每個劇本擁有獨立的角色卡、世界觀與欄位結構；切換劇本將重設當前未儲存的對話。",
            anchor="w",
            text_color="gray70",
        )
        self.lbl_sub.grid(row=1, column=0, sticky="w", padx=10, pady=(0, 8))

        # 中央劇本卡片捲動區
        self.scroll = ctk.CTkScrollableFrame(self)
        self.scroll.grid(row=1, column=0, sticky="nsew", padx=12, pady=4)
        self.scroll.grid_columnconfigure(0, weight=1)

        # 底部操作按鈕列
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=2, column=0, sticky="ew", padx=12, pady=(6, 12))

        self.btn_cancel = ctk.CTkButton(
            footer,
            text="取消",
            width=100,
            fg_color="gray30",
            hover_color="gray40",
            command=self._on_close,
        )
        self.btn_cancel.pack(side="right", padx=(6, 0))

        self.btn_apply = ctk.CTkButton(
            footer,
            text="套用選定劇本",
            width=150,
            fg_color="#2E7D32",
            hover_color="#1B5E20",
            command=self._on_apply,
        )
        self.btn_apply.pack(side="right")

        self._apply_fonts()

    def _load_scenarios(self) -> None:
        self.scenarios = list_scenarios()
        if not self.scenarios:
            ctk.CTkLabel(
                self.scroll,
                text="找不到任何劇本，請先至「自訂工坊」建立劇本。",
                font=make_font(0),
            ).pack(pady=30)
            self.btn_apply.configure(state="disabled")
            return

        valid_ids = {sid for sid, _ in self.scenarios}
        if self.selected_scenario_id not in valid_ids:
            self.selected_scenario_id = self.scenarios[0][0]

        self._rebuild_cards()

    def _rebuild_cards(self) -> None:
        for child in self.scroll.winfo_children():
            child.destroy()
        self._card_frames.clear()

        font_title = make_font(1, bold=True)
        font_badge = make_font(-2, bold=True)
        font_field = make_font(-1)
        font_btn = make_font(-1)

        for idx, (sid, scene_data) in enumerate(self.scenarios):
            is_current = (sid == self.current_scenario_id)
            is_selected = (sid == self.selected_scenario_id)

            border_col = "#3B8ED0" if is_selected else ("#2E7D32" if is_current else "gray30")
            fg_col = "#1E2D3D" if is_selected else "gray17"

            card = ctk.CTkFrame(
                self.scroll,
                border_width=2,
                border_color=border_col,
                fg_color=fg_col,
            )
            card.grid(row=idx, column=0, sticky="ew", padx=4, pady=6)
            card.grid_columnconfigure(0, weight=1)
            self._card_frames[sid] = card

            # 卡片標頭：劇本名稱 + ID + 標籤
            top_row = ctk.CTkFrame(card, fg_color="transparent")
            top_row.grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 4))
            top_row.grid_columnconfigure(0, weight=1)

            s_name = str(scene_data.get("name", sid) or sid)
            char_cnt = len(list_scenario_characters(sid))
            title_text = f"{s_name}   [ID: {sid}]   (內含 {char_cnt} 張角色卡)"

            lbl_name = ctk.CTkLabel(top_row, text=title_text, anchor="w", font=font_title)
            lbl_name.grid(row=0, column=0, sticky="w")

            if is_current:
                lbl_cur = ctk.CTkLabel(
                    top_row,
                    text=" ● 當前使用中 ",
                    font=font_badge,
                    fg_color="#2E7D32",
                    text_color="white",
                    corner_radius=6,
                )
                lbl_cur.grid(row=0, column=1, padx=(6, 4))

            btn_pick = ctk.CTkButton(
                top_row,
                text="已選定" if is_selected else "選擇此劇本",
                width=96,
                height=26,
                font=font_btn,
                fg_color="#1F6AA5" if is_selected else "gray32",
                hover_color="#144870" if is_selected else "gray42",
                command=lambda target_id=sid: self._select_card(target_id),
            )
            btn_pick.grid(row=0, column=2, padx=(4, 0))

            # 動態讀取該劇本的 schema_scene.json 顯示關鍵狀態欄位
            schema_scene = load_scenario_schema_scene(sid)
            fields = schema_scene.get("fields", [])
            preview_lines: list[str] = []
            for f_def in fields:
                fkey = f_def.get("key", "")
                flabel = f_def.get("label", fkey)
                fval = str(scene_data.get(fkey, "") or "").strip()
                if fval:
                    compact = fval.replace("\n", " ")
                    if len(compact) > 120:
                        compact = compact[:117] + "..."
                    preview_lines.append(f"• {flabel}：{compact}")

            body_text = "\n".join(preview_lines) if preview_lines else "（此劇本尚未填寫場景狀態描述）"
            lbl_body = ctk.CTkLabel(
                card,
                text=body_text,
                anchor="nw",
                justify="left",
                wraplength=680,
                font=font_field,
                text_color="gray85",
            )
            lbl_body.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 10))

            # 支援點擊卡片空白處快速選取
            for w in (card, top_row, lbl_name, lbl_body):
                w.bind("<Button-1>", lambda _e, target_id=sid: self._select_card(target_id))

    def _select_card(self, scenario_id: str) -> None:
        if self.selected_scenario_id == scenario_id:
            return
        self.selected_scenario_id = scenario_id
        self._rebuild_cards()

    def _on_apply(self) -> None:
        target_id = self.selected_scenario_id
        if not target_id:
            return

        if self.has_active_chat:
            ans = messagebox.askyesno(
                "切換劇本確認",
                "切換劇本將重置當前未儲存的對話畫面，是否繼續？",
                parent=self,
            )
            if not ans:
                return

        self._on_close()
        self.on_selected(target_id)

    def _apply_fonts(self) -> None:
        if not self.winfo_exists():
            return
        self.lbl_title.configure(font=make_font(0, bold=True))
        self.lbl_sub.configure(font=make_font(-1))
        self.btn_cancel.configure(font=make_font(0))
        self.btn_apply.configure(font=make_font(0, bold=True))
        if self.scenarios:
            self._rebuild_cards()

    def _on_close(self) -> None:
        unregister_font_listener(self._apply_fonts)
        self.destroy()


class SaveManagerDialog(ctk.CTkToplevel):
    """2. 多筆存檔管理視窗：支援劇本過濾切換、卡片資訊預覽、載入與刪除"""

    FILTER_CURRENT = "僅顯示當前劇本存檔"
    FILTER_ALL = "顯示全部劇本存檔"

    def __init__(
        self,
        master: ctk.CTk,
        current_scenario_id: str,
        on_load_save: Callable[[dict], None],
        has_active_chat: bool = False,
    ) -> None:
        super().__init__(master)
        self.current_scenario_id = current_scenario_id
        self.on_load_save = on_load_save
        self.has_active_chat = has_active_chat

        self.filter_var = ctk.StringVar(value=self.FILTER_CURRENT)
        self.saves_list: list[tuple[str, dict]] = []

        self.title("讀取進度與存檔管理 (Save Manager)")
        self.geometry("820x600")
        self.minsize(680, 480)

        self.transient(master)
        self.grab_set()

        self._build_ui()
        self._refresh_list()
        register_font_listener(self._apply_fonts)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # 頂部過濾切換列
        top_bar = ctk.CTkFrame(self)
        top_bar.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        top_bar.grid_columnconfigure(1, weight=1)

        self.lbl_filter = ctk.CTkLabel(top_bar, text="顯示範圍：")
        self.lbl_filter.grid(row=0, column=0, padx=(10, 6), pady=8)

        self.seg_filter = ctk.CTkSegmentedButton(
            top_bar,
            values=[self.FILTER_CURRENT, self.FILTER_ALL],
            variable=self.filter_var,
            command=lambda _v: self._refresh_list(),
        )
        self.seg_filter.grid(row=0, column=1, sticky="w", padx=4, pady=8)

        self.lbl_count = ctk.CTkLabel(top_bar, text="共 0 筆存檔", text_color="gray75")
        self.lbl_count.grid(row=0, column=2, padx=(6, 12), pady=8)

        # 中央存檔列表捲動區
        self.scroll = ctk.CTkScrollableFrame(self)
        self.scroll.grid(row=1, column=0, sticky="nsew", padx=12, pady=4)
        self.scroll.grid_columnconfigure(0, weight=1)

        # 底部關閉列
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=2, column=0, sticky="ew", padx=12, pady=(6, 12))

        self.btn_close = ctk.CTkButton(
            footer,
            text="關閉視窗",
            width=110,
            fg_color="gray30",
            hover_color="gray40",
            command=self._on_close,
        )
        self.btn_close.pack(side="right")

        self._apply_fonts()

    def _refresh_list(self) -> None:
        only_current = (self.filter_var.get() == self.FILTER_CURRENT)
        self.saves_list = list_saves(self.current_scenario_id if only_current else None)
        self.lbl_count.configure(text=f"共 {len(self.saves_list)} 筆存檔")
        self._rebuild_cards()

    @staticmethod
    def _extract_preview_text(save_data: dict) -> str:
        summary = str(save_data.get("summary", "") or "").strip()
        if summary:
            compact = summary.replace("\n", " ")
            if len(compact) > 130:
                compact = compact[:127] + "..."
            return f"【記憶摘要】{compact}"

        history = save_data.get("history", [])
        if isinstance(history, list) and history:
            for msg in reversed(history):
                content = str(msg.get("content", "") or "").strip()
                if content:
                    role_tag = "玩家" if msg.get("role") == "user" else "角色"
                    compact = content.replace("\n", " ")
                    if len(compact) > 130:
                        compact = compact[:127] + "..."
                    return f"【最新對話 - {role_tag}】{compact}"
        return "（此存檔尚無對話內容）"

    def _rebuild_cards(self) -> None:
        for child in self.scroll.winfo_children():
            child.destroy()

        if not self.saves_list:
            ctk.CTkLabel(
                self.scroll,
                text="目前篩選條件下沒有任何存檔紀錄。",
                font=make_font(0),
                text_color="gray70",
            ).pack(pady=36)
            return

        font_header = make_font(0, bold=True)
        font_meta = make_font(-1)
        font_preview = make_font(-1)
        font_btn = make_font(-1)

        for idx, (fname, data) in enumerate(self.saves_list):
            card = ctk.CTkFrame(self.scroll, border_width=1, border_color="gray32")
            card.grid(row=idx, column=0, sticky="ew", padx=4, pady=5)
            card.grid_columnconfigure(0, weight=1)

            sid = str(data.get("scenario_id", ""))
            sname = str(data.get("scenario_name", "") or sid)
            npc_name = str(data.get("npc_char_name", "") or data.get("npc_char_id", "未知NPC"))
            player_name = str(data.get("player_name", "旅人") or "旅人")
            saved_at = str(data.get("saved_at", "未知時間"))
            turns = int(data.get("turn_count", 0))

            # 左側資訊區
            info_box = ctk.CTkFrame(card, fg_color="transparent")
            info_box.grid(row=0, column=0, sticky="nsew", padx=10, pady=8)
            info_box.grid_columnconfigure(0, weight=1)

            title_line = f"劇本：{sname}   |   互動角色：{npc_name}   |   玩家：{player_name}"
            ctk.CTkLabel(
                info_box,
                text=title_line,
                anchor="w",
                font=font_header,
            ).grid(row=0, column=0, sticky="w")

            meta_line = f"存檔時間：{saved_at}   •   對話回合數：{turns} 回合   •   檔案：{fname}"
            ctk.CTkLabel(
                info_box,
                text=meta_line,
                anchor="w",
                font=font_meta,
                text_color="#8AB4F8",
            ).grid(row=1, column=0, sticky="w", pady=(2, 4))

            preview_line = self._extract_preview_text(data)
            ctk.CTkLabel(
                info_box,
                text=preview_line,
                anchor="w",
                justify="left",
                wraplength=580,
                font=font_preview,
                text_color="gray80",
            ).grid(row=2, column=0, sticky="w")

            # 右側操作按鈕區
            btn_box = ctk.CTkFrame(card, fg_color="transparent")
            btn_box.grid(row=0, column=1, sticky="ns", padx=(4, 10), pady=8)

            btn_load = ctk.CTkButton(
                btn_box,
                text="載入進度",
                width=92,
                height=30,
                font=font_btn,
                fg_color="#2E7D32",
                hover_color="#1B5E20",
                command=lambda f=fname, d=data: self._on_load_clicked(f, d),
            )
            btn_load.pack(pady=(4, 4))

            btn_del = ctk.CTkButton(
                btn_box,
                text="刪除",
                width=92,
                height=28,
                font=font_btn,
                fg_color="#8B2E2E",
                hover_color="#6B2020",
                command=lambda f=fname, s=sname, t=saved_at: self._on_delete_clicked(f, s, t),
            )
            btn_del.pack(pady=(0, 4))

    def _on_load_clicked(self, filename: str, save_data: dict) -> None:
        if self.has_active_chat:
            ans = messagebox.askyesno(
                "載入存檔確認",
                "載入進度將覆蓋目前畫面上未儲存的對話內容，確定要載入嗎？",
                parent=self,
            )
            if not ans:
                return

        payload = dict(save_data)
        payload["_filename"] = filename
        self._on_close()
        self.on_load_save(payload)

    def _on_delete_clicked(self, filename: str, scenario_name: str, saved_at: str) -> None:
        ans = messagebox.askyesno(
            "刪除存檔確認",
            f"確定要永久刪除這筆存檔嗎？\n\n劇本：{scenario_name}\n時間：{saved_at}\n檔名：{filename}",
            parent=self,
        )
        if not ans:
            return
        delete_session(filename)
        self._refresh_list()

    def _apply_fonts(self) -> None:
        if not self.winfo_exists():
            return
        self.lbl_filter.configure(font=make_font(0))
        self.seg_filter.configure(font=make_font(-1))
        self.lbl_count.configure(font=make_font(-1))
        self.btn_close.configure(font=make_font(0))
        self._rebuild_cards()

    def _on_close(self) -> None:
        unregister_font_listener(self._apply_fonts)
        self.destroy()


class CharacterDetailDialog(ctk.CTkToplevel):
    """3. 唯讀角色詳細資訊視窗：顯示放大版頭像、名稱、ID 與動態 Schema 欄位卡片"""

    def __init__(
        self,
        master: ctk.CTk,
        char_data: dict,
        scenario_id: str,
        png_path: Path | None = None,
    ) -> None:
        super().__init__(master)
        self.char_data = char_data or {}
        self.scenario_id = scenario_id
        self.is_custom_player = bool(self.char_data.get("_is_custom_player", False))

        if png_path is None and not self.is_custom_player:
            cid = str(self.char_data.get("id", "") or "")
            if cid:
                png_path = get_character_card_path(scenario_id, cid)
        self.png_path = png_path
        self._avatar_photo_ref: tk.PhotoImage | None = None

        char_name = str(self.char_data.get("name", "角色資訊") or "角色資訊")
        self.title(f"角色詳細資料 — {char_name}")
        self.geometry("620x640")
        self.minsize(500, 480)

        self.transient(master)
        self.grab_set()

        self._build_ui()
        register_font_listener(self._apply_fonts)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # 1. 頂部頭像與基本識別卡
        top_card = ctk.CTkFrame(self)
        top_card.grid(row=0, column=0, sticky="ew", padx=14, pady=(14, 8))
        top_card.grid_columnconfigure(1, weight=1)

        avatar_box = ctk.CTkFrame(top_card, width=140, height=140, fg_color="gray20")
        avatar_box.grid(row=0, column=0, padx=14, pady=14)
        avatar_box.grid_propagate(False)

        self._avatar_photo_ref = _load_scaled_avatar(self.png_path, target_size=140)
        char_name = str(self.char_data.get("name", "未命名角色") or "未命名角色")
        char_id = str(self.char_data.get("id", "unknown") or "unknown")

        self.lbl_avatar = tk.Label(
            avatar_box,
            bg="#2B3A4A",
            fg="#DCE4EE",
        )
        self.lbl_avatar.place(relx=0.5, rely=0.5, anchor="center", width=140, height=140)
        if self._avatar_photo_ref is not None:
            self.lbl_avatar.configure(image=self._avatar_photo_ref, text="")
        else:
            initial = char_name.strip()[:1] if char_name.strip() else "角"
            self.lbl_avatar.configure(image="", text=initial)

        info_col = ctk.CTkFrame(top_card, fg_color="transparent")
        info_col.grid(row=0, column=1, sticky="nsew", padx=(0, 14), pady=14)
        info_col.grid_columnconfigure(0, weight=1)

        self.lbl_char_name = ctk.CTkLabel(info_col, text=char_name, anchor="w", justify="left")
        self.lbl_char_name.grid(row=0, column=0, sticky="w", pady=(8, 4))

        id_display = (
            "自訂玩家名稱模式（未套用角色卡）"
            if self.is_custom_player
            else f"角色識別碼 (ID)：{char_id}   |   所屬劇本：{self.scenario_id}"
        )
        self.lbl_char_id = ctk.CTkLabel(
            info_col,
            text=id_display,
            anchor="w",
            text_color="#8AB4F8",
        )
        self.lbl_char_id.grid(row=1, column=0, sticky="w", pady=(0, 8))

        # 2. 中央動態 Schema 欄位唯讀卡片列表
        self.scroll = ctk.CTkScrollableFrame(self)
        self.scroll.grid(row=1, column=0, sticky="nsew", padx=14, pady=4)
        self.scroll.grid_columnconfigure(0, weight=1)

        # 3. 底部關閉按鈕
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=2, column=0, sticky="ew", padx=14, pady=(6, 14))

        self.btn_close = ctk.CTkButton(
            footer,
            text="關閉",
            width=110,
            command=self._on_close,
        )
        self.btn_close.pack(side="right")

        self._apply_fonts()

    def _rebuild_field_cards(self) -> None:
        for child in self.scroll.winfo_children():
            child.destroy()

        font_lbl = make_font(0, bold=True)
        font_val = make_font(0)

        if self.is_custom_player:
            card = ctk.CTkFrame(self.scroll)
            card.grid(row=0, column=0, sticky="ew", padx=4, pady=6)
            ctk.CTkLabel(
                card,
                text="目前玩家採用「純自訂名稱模式」，未綁定額外角色外貌、性格或背景設定卡。",
                anchor="w",
                justify="left",
                wraplength=540,
                font=font_val,
            ).pack(fill="x", padx=12, pady=12)
            return

        schema_char = load_scenario_schema_char(self.scenario_id)
        fields = schema_char.get("fields", [])

        row_idx = 0
        for f_def in fields:
            fkey = f_def.get("key", "")
            flabel = f_def.get("label", fkey)
            val = str(self.char_data.get(fkey, "") or "").strip()
            if not val:
                continue

            card = ctk.CTkFrame(self.scroll)
            card.grid(row=row_idx, column=0, sticky="ew", padx=4, pady=5)
            card.grid_columnconfigure(0, weight=1)

            ctk.CTkLabel(
                card,
                text=flabel,
                anchor="w",
                font=font_lbl,
                text_color="#F0B429",
            ).grid(row=0, column=0, sticky="w", padx=12, pady=(8, 2))

            ctk.CTkLabel(
                card,
                text=val,
                anchor="nw",
                justify="left",
                wraplength=540,
                font=font_val,
            ).grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 10))

            row_idx += 1

        first_msg = str(self.char_data.get("first_message", "") or "").strip()
        if first_msg:
            card = ctk.CTkFrame(self.scroll)
            card.grid(row=row_idx, column=0, sticky="ew", padx=4, pady=5)
            card.grid_columnconfigure(0, weight=1)

            ctk.CTkLabel(
                card,
                text="預設開場白 (first_message)",
                anchor="w",
                font=font_lbl,
                text_color="#81C784",
            ).grid(row=0, column=0, sticky="w", padx=12, pady=(8, 2))

            ctk.CTkLabel(
                card,
                text=first_msg,
                anchor="nw",
                justify="left",
                wraplength=540,
                font=font_val,
            ).grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 10))
            row_idx += 1

        if row_idx == 0:
            ctk.CTkLabel(
                self.scroll,
                text="此角色卡尚未填寫任何詳細設定欄位。",
                font=font_val,
                text_color="gray70",
            ).pack(pady=30)

    def _apply_fonts(self) -> None:
        if not self.winfo_exists():
            return
        self.lbl_avatar.configure(font=make_font(12, bold=True))
        self.lbl_char_name.configure(font=make_font(4, bold=True))
        self.lbl_char_id.configure(font=make_font(-1))
        self.btn_close.configure(font=make_font(0))
        self._rebuild_field_cards()

    def _on_close(self) -> None:
        unregister_font_listener(self._apply_fonts)
        self.destroy()


class AppearanceDialog(ctk.CTkToplevel):
    """4. 介面外觀獨立視窗：雙軌字型（全局介面 / 故事發展區）即時預覽與調整"""

    SAMPLE_STORY_TEXT = (
        "*雨滴敲打著酒館的彩繪玻璃窗，壁爐裡的木柴發出輕微的劈啪聲。"
        "坐在角落卡座的銀髮少女抬起眼簾，將面前的熱麥酒推向對面空位。*\n\n"
        "「外頭的霧可不小啊，旅人。這就是故事發展區的實際閱讀排版效果——"
        "你可以在上方隨時調整對話文字的字型家族與字級大小。」"
    )

    def __init__(self, master: ctk.CTk) -> None:
        super().__init__(master)

        self.title("介面外觀與字型設定 (Appearance Settings)")
        self.geometry("640x560")
        self.minsize(560, 500)

        self.transient(master)
        self.grab_set()

        self.available_fonts = get_available_fonts()
        self._build_ui()
        self._sync_controls_from_config()
        register_font_listener(self._apply_fonts)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # === 第一組：全局介面外觀 (target="global") ===
        global_box = ctk.CTkFrame(self)
        global_box.grid(row=0, column=0, sticky="ew", padx=14, pady=(14, 8))
        global_box.grid_columnconfigure(1, weight=1)

        self.lbl_global_sec = ctk.CTkLabel(
            global_box,
            text="1. 全局介面外觀（側邊欄、按鈕、標籤與各設定彈窗）",
            anchor="w",
        )
        self.lbl_global_sec.grid(row=0, column=0, columnspan=4, sticky="w", padx=12, pady=(10, 6))

        self.lbl_global_fam = ctk.CTkLabel(global_box, text="字型家族：")
        self.lbl_global_fam.grid(row=1, column=0, padx=(12, 6), pady=(4, 12))

        g_fam, g_size = get_ui_font_config(target="global")
        g_fonts = list(self.available_fonts)
        if g_fam not in g_fonts:
            g_fonts.insert(0, g_fam)

        self.global_family_var = ctk.StringVar(value=g_fam)
        self.menu_global_family = ctk.CTkOptionMenu(
            global_box,
            variable=self.global_family_var,
            values=g_fonts,
            command=lambda fam: update_ui_font_config(target="global", family=fam),
        )
        self.menu_global_family.grid(row=1, column=1, sticky="ew", padx=4, pady=(4, 12))

        size_ctrl_g = ctk.CTkFrame(global_box, fg_color="transparent")
        size_ctrl_g.grid(row=1, column=2, padx=(10, 12), pady=(4, 12))

        self.btn_g_dec = ctk.CTkButton(
            size_ctrl_g,
            text="A-",
            width=44,
            command=lambda: self._step_font_size("global", -1),
        )
        self.btn_g_dec.pack(side="left", padx=(0, 6))

        self.lbl_global_size = ctk.CTkLabel(size_ctrl_g, text=f"{g_size} pt", width=56)
        self.lbl_global_size.pack(side="left")

        self.btn_g_inc = ctk.CTkButton(
            size_ctrl_g,
            text="A+",
            width=44,
            command=lambda: self._step_font_size("global", 1),
        )
        self.btn_g_inc.pack(side="left", padx=(6, 0))

        # === 第二組：故事發展區外觀 (target="chat") ===
        chat_box = ctk.CTkFrame(self)
        chat_box.grid(row=1, column=0, sticky="nsew", padx=14, pady=6)
        chat_box.grid_columnconfigure(1, weight=1)
        chat_box.grid_rowconfigure(3, weight=1)

        self.lbl_chat_sec = ctk.CTkLabel(
            chat_box,
            text="2. 故事發展區外觀（中央對話與旁白閱讀區專屬字型）",
            anchor="w",
        )
        self.lbl_chat_sec.grid(row=0, column=0, columnspan=4, sticky="w", padx=12, pady=(10, 6))

        self.lbl_chat_fam = ctk.CTkLabel(chat_box, text="字型家族：")
        self.lbl_chat_fam.grid(row=1, column=0, padx=(12, 6), pady=(4, 8))

        c_fam, c_size = get_ui_font_config(target="chat")
        c_fonts = list(self.available_fonts)
        if c_fam not in c_fonts:
            c_fonts.insert(0, c_fam)

        self.chat_family_var = ctk.StringVar(value=c_fam)
        self.menu_chat_family = ctk.CTkOptionMenu(
            chat_box,
            variable=self.chat_family_var,
            values=c_fonts,
            command=lambda fam: update_ui_font_config(target="chat", family=fam),
        )
        self.menu_chat_family.grid(row=1, column=1, sticky="ew", padx=4, pady=(4, 8))

        size_ctrl_c = ctk.CTkFrame(chat_box, fg_color="transparent")
        size_ctrl_c.grid(row=1, column=2, padx=(10, 12), pady=(4, 8))

        self.btn_c_dec = ctk.CTkButton(
            size_ctrl_c,
            text="A-",
            width=44,
            command=lambda: self._step_font_size("chat", -1),
        )
        self.btn_c_dec.pack(side="left", padx=(0, 6))

        self.lbl_chat_size = ctk.CTkLabel(size_ctrl_c, text=f"{c_size} pt", width=56)
        self.lbl_chat_size.pack(side="left")

        self.btn_c_inc = ctk.CTkButton(
            size_ctrl_c,
            text="A+",
            width=44,
            command=lambda: self._step_font_size("chat", 1),
        )
        self.btn_c_inc.pack(side="left", padx=(6, 0))

        self.lbl_preview_title = ctk.CTkLabel(
            chat_box,
            text="故事發展區即時排版預覽：",
            anchor="w",
            text_color="gray75",
        )
        self.lbl_preview_title.grid(row=2, column=0, columnspan=3, sticky="w", padx=12, pady=(2, 4))

        self.txt_preview = ctk.CTkTextbox(chat_box, wrap="word", height=150)
        self.txt_preview.grid(row=3, column=0, columnspan=3, sticky="nsew", padx=12, pady=(0, 12))
        self.txt_preview.insert("1.0", self.SAMPLE_STORY_TEXT)
        self.txt_preview.configure(state="disabled")

        # === 底部操作列 ===
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=2, column=0, sticky="ew", padx=14, pady=(6, 14))

        self.btn_reset = ctk.CTkButton(
            footer,
            text="還原預設外觀",
            width=130,
            fg_color="#8B2E2E",
            hover_color="#6B2020",
            command=self._on_reset_defaults,
        )
        self.btn_reset.pack(side="left")

        self.btn_close = ctk.CTkButton(
            footer,
            text="完成",
            width=110,
            command=self._on_close,
        )
        self.btn_close.pack(side="right")

        self._apply_fonts()

    def _step_font_size(self, target: str, delta: int) -> None:
        _, cur_size = get_ui_font_config(target=target)
        new_size = max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, cur_size + delta))
        if new_size != cur_size:
            update_ui_font_config(target=target, size=new_size)

    def _on_reset_defaults(self) -> None:
        update_ui_font_config(
            target="global",
            family=DEFAULT_GLOBAL_FONT_FAMILY,
            size=DEFAULT_GLOBAL_FONT_SIZE,
        )
        update_ui_font_config(
            target="chat",
            family=DEFAULT_CHAT_FONT_FAMILY,
            size=DEFAULT_CHAT_FONT_SIZE,
        )

    def _sync_controls_from_config(self) -> None:
        g_fam, g_size = get_ui_font_config(target="global")
        c_fam, c_size = get_ui_font_config(target="chat")

        self.global_family_var.set(g_fam)
        self.lbl_global_size.configure(text=f"{g_size} pt")

        self.chat_family_var.set(c_fam)
        self.lbl_chat_size.configure(text=f"{c_size} pt")

    def _apply_fonts(self) -> None:
        if not self.winfo_exists():
            return
        self._sync_controls_from_config()

        font_sec = make_font(0, bold=True, target="global")
        font_std = make_font(0, target="global")
        font_small = make_font(-1, target="global")
        font_chat = make_font(0, target="chat")

        self.lbl_global_sec.configure(font=font_sec)
        self.lbl_chat_sec.configure(font=font_sec)
        self.lbl_global_fam.configure(font=font_std)
        self.lbl_chat_fam.configure(font=font_std)
        self.lbl_global_size.configure(font=font_std)
        self.lbl_chat_size.configure(font=font_std)
        self.lbl_preview_title.configure(font=font_small)

        self.menu_global_family.configure(font=font_small, dropdown_font=font_small)
        self.menu_chat_family.configure(font=font_small, dropdown_font=font_small)

        for btn in (
            self.btn_g_dec,
            self.btn_g_inc,
            self.btn_c_dec,
            self.btn_c_inc,
            self.btn_reset,
            self.btn_close,
        ):
            btn.configure(font=font_std)

        self.txt_preview.configure(font=font_chat)

    def _on_close(self) -> None:
        unregister_font_listener(self._apply_fonts)
        self.destroy()