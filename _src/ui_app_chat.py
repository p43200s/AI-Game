from typing import Callable
import customtkinter as ctk

from ui_theme import make_font


class AppChatArea(ctk.CTkFrame):
    """主視窗中欄：純淨故事發展區、重骰/撤回快捷操作列與對話輸入列（無斜線指令攔截）"""

    def __init__(
        self,
        master: ctk.CTk,
        on_send: Callable[[str], None],
        on_stop: Callable[[], None],
        on_retry: Callable[[], None],
        on_undo: Callable[[], None],
    ) -> None:
        super().__init__(master)
        self._on_send = on_send
        self._on_stop = on_stop
        self._on_retry = on_retry
        self._on_undo = on_undo

        self._build_ui()
        self.apply_fonts()

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # 1. 頂部故事區標題列
        header_bar = ctk.CTkFrame(self, fg_color="transparent")
        header_bar.grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 2))
        header_bar.grid_columnconfigure(0, weight=1)

        self.lbl_header = ctk.CTkLabel(header_bar, text="故事發展區", anchor="w")
        self.lbl_header.grid(row=0, column=0, sticky="w")

        self.lbl_mode_hint = ctk.CTkLabel(
            header_bar,
            text="",
            anchor="e",
            text_color="#F0B429",
        )
        self.lbl_mode_hint.grid(row=0, column=1, sticky="e")

        # 2. 中央純淨對話與旁白顯示區（套用 chat 專屬字型）
        self.chat_box = ctk.CTkTextbox(self, wrap="word", state="disabled")
        self.chat_box.grid(row=1, column=0, sticky="nsew", padx=8, pady=(2, 4))

        # 3. 底部快捷操作列 + 輸入列容器
        bottom_panel = ctk.CTkFrame(self)
        bottom_panel.grid(row=2, column=0, sticky="ew", padx=8, pady=(4, 8))
        bottom_panel.grid_columnconfigure(0, weight=1)

        # 3a. 快捷操作列：[重骰] [撤回]
        quick_bar = ctk.CTkFrame(bottom_panel, fg_color="transparent")
        quick_bar.grid(row=0, column=0, sticky="ew", padx=8, pady=(6, 2))

        self.btn_retry = ctk.CTkButton(
            quick_bar,
            text="重骰",
            width=76,
            height=28,
            fg_color="gray28",
            hover_color="gray38",
            state="disabled",
            command=self._on_retry,
        )
        self.btn_retry.pack(side="left", padx=(0, 6))

        self.btn_undo = ctk.CTkButton(
            quick_bar,
            text="撤回",
            width=76,
            height=28,
            fg_color="gray28",
            hover_color="gray38",
            state="disabled",
            command=self._on_undo,
        )
        self.btn_undo.pack(side="left")

        self.lbl_tip = ctk.CTkLabel(
            quick_bar,
            text="提示：使用 *星號* 描寫動作，直接輸入對話送出",
            anchor="e",
            text_color="gray65",
        )
        self.lbl_tip.pack(side="right")

        # 3b. 輸入對話框與送出按鈕
        input_row = ctk.CTkFrame(bottom_panel, fg_color="transparent")
        input_row.grid(row=1, column=0, sticky="ew", padx=8, pady=(4, 8))
        input_row.grid_columnconfigure(0, weight=1)

        self.entry_input = ctk.CTkEntry(
            input_row,
            height=36,
            placeholder_text="請先在左欄點擊「開始劇本」或「讀取進度」...",
        )
        self.entry_input.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.entry_input.bind("<Return>", lambda _e: self._handle_send_click())

        self.btn_send = ctk.CTkButton(
            input_row,
            text="送出",
            width=88,
            height=36,
            command=self._handle_send_click,
            state="disabled",
        )
        self.btn_send.grid(row=0, column=1)

    def apply_fonts(self) -> None:
        font_sec = make_font(-1, bold=True, target="global")
        font_ui = make_font(-1, target="global")
        font_small = make_font(-2, target="global")
        font_chat = make_font(0, target="chat")
        font_input = make_font(0, target="global")

        self.lbl_header.configure(font=font_sec)
        self.lbl_mode_hint.configure(font=font_small)
        self.lbl_tip.configure(font=font_small)

        self.btn_retry.configure(font=font_ui)
        self.btn_undo.configure(font=font_ui)
        self.btn_send.configure(font=font_ui)

        self.chat_box.configure(font=font_chat)
        self.entry_input.configure(font=font_input)

    def set_mode_hint(self, text: str) -> None:
        self.lbl_mode_hint.configure(text=text)

    def append_text(self, text: str) -> None:
        self.chat_box.configure(state="normal")
        self.chat_box.insert("end", text)
        self.chat_box.see("end")
        self.chat_box.configure(state="disabled")

    def clear_text(self) -> None:
        self.chat_box.configure(state="normal")
        self.chat_box.delete("1.0", "end")
        self.chat_box.configure(state="disabled")

    def set_input_placeholder(self, text: str) -> None:
        self.entry_input.configure(placeholder_text=text)

    def focus_input(self) -> None:
        self.entry_input.focus_set()

    def set_busy_state(
        self,
        busy: bool,
        has_active_session: bool,
        can_retry: bool = False,
        can_undo: bool = False,
    ) -> None:
        if busy:
            self.btn_send.configure(text="停止", state="normal", command=self._on_stop)
            self.btn_retry.configure(state="disabled")
            self.btn_undo.configure(state="disabled")
            self.entry_input.configure(state="disabled")
        else:
            self.entry_input.configure(state="normal" if has_active_session else "disabled")
            self.btn_send.configure(
                text="送出",
                state="normal" if has_active_session else "disabled",
                command=self._handle_send_click,
            )
            self.btn_retry.configure(state="normal" if (has_active_session and can_retry) else "disabled")
            self.btn_undo.configure(state="normal" if (has_active_session and can_undo) else "disabled")

    def _handle_send_click(self) -> None:
        text = self.entry_input.get().strip()
        if not text:
            return
        self.entry_input.delete(0, "end")
        self._on_send(text)