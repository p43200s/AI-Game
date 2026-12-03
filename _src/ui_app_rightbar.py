from pathlib import Path
import tkinter as tk
from typing import Callable
import customtkinter as ctk

from ui_theme import make_font

NO_PLAYER_CARD_LABEL = "不套用角色卡（自訂名稱）"
AVATAR_SIZE = 96


def _load_scaled_photo_image(png_path: Path | None, target_size: int = AVATAR_SIZE) -> tk.PhotoImage | None:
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
            scaled = raw_img.subsample(factor, factor)
            return scaled
        if max_dim < target_size // 2:
            factor = max(1, round(target_size / max_dim))
            scaled = raw_img.zoom(factor, factor)
            return scaled
        return raw_img
    except Exception:
        return None


class AppRightbar(ctk.CTkFrame):
    """主視窗右欄：玩家角色配置、劇本角色 (NPC) 配置、開局下拉鎖定、頭像與詳情檢視、未來擴充預留區"""

    def __init__(
        self,
        master: ctk.CTk,
        on_player_changed: Callable[[str], None],
        on_npc_changed: Callable[[str], None],
        on_rename_player: Callable[[], None],
        on_view_character: Callable[[dict], None],
    ) -> None:
        super().__init__(master, width=260)
        self.grid_propagate(False)

        self._on_player_changed = on_player_changed
        self._on_npc_changed = on_npc_changed
        self._on_rename_player = on_rename_player
        self._on_view_character = on_view_character

        self._player_char_data: dict | None = None
        self._npc_char_data: dict | None = None
        self._player_photo_ref: tk.PhotoImage | None = None
        self._npc_photo_ref: tk.PhotoImage | None = None
        self._session_locked: bool = False

        self._build_ui()
        self.apply_fonts()

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)  # 下半部預留擴充區填滿剩餘高度

        # === 1. 玩家角色區 ===
        self.player_card_frame = ctk.CTkFrame(self)
        self.player_card_frame.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 6))
        self.player_card_frame.grid_columnconfigure(0, weight=1)

        p_hdr = ctk.CTkFrame(self.player_card_frame, fg_color="transparent")
        p_hdr.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))
        p_hdr.grid_columnconfigure(0, weight=1)

        self.lbl_player_sec = ctk.CTkLabel(p_hdr, text="玩家角色", anchor="w")
        self.lbl_player_sec.grid(row=0, column=0, sticky="w")

        self.btn_rename_player = ctk.CTkButton(
            p_hdr,
            text="編輯名稱",
            width=68,
            height=24,
            fg_color="gray30",
            hover_color="gray40",
            command=self._on_rename_player,
        )
        self.btn_rename_player.grid(row=0, column=1, sticky="e")

        self.player_var = ctk.StringVar(value=NO_PLAYER_CARD_LABEL)
        self.player_menu = ctk.CTkOptionMenu(
            self.player_card_frame,
            variable=self.player_var,
            values=[NO_PLAYER_CARD_LABEL],
            command=self._on_player_changed,
        )
        self.player_menu.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 6))

        # 玩家頭像容器 (96x96)
        self.player_avatar_box = ctk.CTkFrame(
            self.player_card_frame, width=AVATAR_SIZE, height=AVATAR_SIZE, fg_color="gray20"
        )
        self.player_avatar_box.grid(row=2, column=0, pady=(2, 6))
        self.player_avatar_box.grid_propagate(False)

        self.lbl_player_avatar = tk.Label(
            self.player_avatar_box,
            text="無頭像",
            bg="#2B3A4A",
            fg="#DCE4EE",
            cursor="hand2",
        )
        self.lbl_player_avatar.place(relx=0.5, rely=0.5, anchor="center", width=AVATAR_SIZE, height=AVATAR_SIZE)
        self.lbl_player_avatar.bind("<Button-1>", lambda _e: self._handle_view_player())

        self.btn_player_detail = ctk.CTkButton(
            self.player_card_frame,
            text="旅人（檢視詳情）",
            height=28,
            fg_color="#2B5B84",
            hover_color="#1E4363",
            command=self._handle_view_player,
        )
        self.btn_player_detail.grid(row=3, column=0, sticky="ew", padx=8, pady=(0, 8))

        # === 2. 劇本角色區 (NPC) ===
        self.npc_card_frame = ctk.CTkFrame(self)
        self.npc_card_frame.grid(row=1, column=0, sticky="ew", padx=10, pady=(2, 6))
        self.npc_card_frame.grid_columnconfigure(0, weight=1)

        self.lbl_npc_sec = ctk.CTkLabel(self.npc_card_frame, text="劇本角色 (NPC)", anchor="w")
        self.lbl_npc_sec.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))

        self.npc_var = ctk.StringVar(value="載入中...")
        self.npc_menu = ctk.CTkOptionMenu(
            self.npc_card_frame,
            variable=self.npc_var,
            values=["載入中..."],
            command=self._on_npc_changed,
        )
        self.npc_menu.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 6))

        # NPC 頭像容器 (96x96)
        self.npc_avatar_box = ctk.CTkFrame(
            self.npc_card_frame, width=AVATAR_SIZE, height=AVATAR_SIZE, fg_color="gray20"
        )
        self.npc_avatar_box.grid(row=2, column=0, pady=(2, 6))
        self.npc_avatar_box.grid_propagate(False)

        self.lbl_npc_avatar = tk.Label(
            self.npc_avatar_box,
            text="無頭像",
            bg="#2B3A4A",
            fg="#DCE4EE",
            cursor="hand2",
        )
        self.lbl_npc_avatar.place(relx=0.5, rely=0.5, anchor="center", width=AVATAR_SIZE, height=AVATAR_SIZE)
        self.lbl_npc_avatar.bind("<Button-1>", lambda _e: self._handle_view_npc())

        self.btn_npc_detail = ctk.CTkButton(
            self.npc_card_frame,
            text="未選擇角色",
            height=28,
            fg_color="#2B5B84",
            hover_color="#1E4363",
            command=self._handle_view_npc,
        )
        self.btn_npc_detail.grid(row=3, column=0, sticky="ew", padx=8, pady=(0, 8))

        # === 3. 預留未來擴充區 ===
        self.ext_frame = ctk.CTkFrame(self)
        self.ext_frame.grid(row=2, column=0, sticky="nsew", padx=10, pady=(2, 10))
        self.ext_frame.grid_columnconfigure(0, weight=1)
        self.ext_frame.grid_rowconfigure(1, weight=1)

        self.lbl_ext_title = ctk.CTkLabel(
            self.ext_frame,
            text="狀態與事件資訊（預留擴充區）",
            anchor="w",
        )
        self.lbl_ext_title.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))

        self.lbl_ext_placeholder = ctk.CTkLabel(
            self.ext_frame,
            text="此區塊預留給未來版本掛載：\n• 角色好感度與關係數值\n• 背包道具與持有金錢\n• 劇本事件與任務進度",
            anchor="nw",
            justify="left",
            text_color="gray60",
        )
        self.lbl_ext_placeholder.grid(row=1, column=0, sticky="nsew", padx=10, pady=(2, 8))

    def set_player_options(self, labels: list[str], selected: str) -> None:
        self.player_menu.configure(values=labels)
        self.player_var.set(selected)

    def set_npc_options(self, labels: list[str], selected: str, enabled: bool = True) -> None:
        self.npc_menu.configure(values=labels)
        self.npc_var.set(selected)
        if not self._session_locked:
            self.npc_menu.configure(state="normal" if enabled else "disabled")

    def update_player_display(
        self,
        player_name: str,
        player_char: dict | None,
        png_path: Path | None,
    ) -> None:
        self._player_char_data = player_char
        photo = _load_scaled_photo_image(png_path, AVATAR_SIZE)
        self._player_photo_ref = photo

        if photo is not None:
            self.lbl_player_avatar.configure(image=photo, text="")
        else:
            initial = (player_name.strip()[:1] if player_name.strip() else "玩")
            self.lbl_player_avatar.configure(image="", text=initial)

        if player_char:
            self.btn_rename_player.configure(state="disabled")
            self.btn_player_detail.configure(
                text=f"{player_name}（查看詳情）",
                state="normal",
            )
        else:
            self.btn_rename_player.configure(state="normal")
            self.btn_player_detail.configure(
                text=f"{player_name}（自訂名稱）",
                state="normal",
            )

    def update_npc_display(
        self,
        npc_char: dict | None,
        png_path: Path | None,
    ) -> None:
        self._npc_char_data = npc_char
        photo = _load_scaled_photo_image(png_path, AVATAR_SIZE)
        self._npc_photo_ref = photo

        if not npc_char:
            self.lbl_npc_avatar.configure(image="", text="無")
            self.btn_npc_detail.configure(text="無可用角色", state="disabled")
            return

        npc_name = str(npc_char.get("name", "未命名角色"))
        if photo is not None:
            self.lbl_npc_avatar.configure(image=photo, text="")
        else:
            initial = npc_name.strip()[:1] if npc_name.strip() else "角"
            self.lbl_npc_avatar.configure(image="", text=initial)

        self.btn_npc_detail.configure(text=f"{npc_name}（查看詳情）", state="normal")

    def set_session_locked(self, locked: bool) -> None:
        """開局鎖定機制：一旦開始劇本或讀取存檔，鎖定玩家與 NPC 下拉選單確保人設一致"""
        self._session_locked = locked
        state = "disabled" if locked else "normal"
        self.player_menu.configure(state=state)
        self.npc_menu.configure(state=state)
        if locked or self._player_char_data is not None:
            self.btn_rename_player.configure(state="disabled")
        else:
            self.btn_rename_player.configure(state="normal")

    def set_busy_state(self, busy: bool) -> None:
        if busy:
            self.player_menu.configure(state="disabled")
            self.npc_menu.configure(state="disabled")
            self.btn_rename_player.configure(state="disabled")
        else:
            self.set_session_locked(self._session_locked)

    def _handle_view_player(self) -> None:
        if self._player_char_data:
            self._on_view_character(self._player_char_data)
        else:
            # 未套用角色卡時，傳入精簡自訂玩家資訊字典供唯讀彈窗或提示使用
            custom_name = self.btn_player_detail.cget("text").replace("（自訂名稱）", "")
            self._on_view_character({
                "id": "custom_player",
                "name": custom_name,
                "_is_custom_player": True,
            })

    def _handle_view_npc(self) -> None:
        if self._npc_char_data:
            self._on_view_character(self._npc_char_data)

    def apply_fonts(self) -> None:
        font_sec = make_font(-1, bold=True)
        font_ui = make_font(-1)
        font_small = make_font(-2)
        font_avatar = make_font(6, bold=True)

        self.lbl_player_sec.configure(font=font_sec)
        self.lbl_npc_sec.configure(font=font_sec)
        self.lbl_ext_title.configure(font=font_sec)
        self.lbl_ext_placeholder.configure(font=font_small)

        self.player_menu.configure(font=font_ui, dropdown_font=font_ui)
        self.npc_menu.configure(font=font_ui, dropdown_font=font_ui)

        self.btn_rename_player.configure(font=font_small)
        self.btn_player_detail.configure(font=font_ui)
        self.btn_npc_detail.configure(font=font_ui)

        self.lbl_player_avatar.configure(font=font_avatar)
        self.lbl_npc_avatar.configure(font=font_avatar)