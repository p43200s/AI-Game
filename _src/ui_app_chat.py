from typing import Callable
import customtkinter as ctk

from ui_theme import make_font


class AppChatArea(ctk.CTkFrame):
    """主視窗右側主互動區：狀態列、對話視窗、輸入列"""

    def __init__(
        self,
        master: ctk.CTk,
        on_send: Callable[[str], None],
        on_stop: Callable[[], None],
    ) -> None:
        super().__init__(master)
        self._on_send = on_send
        self._on_stop = on_stop

        self._build_ui()
        self.apply_fonts()

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # 1. 頂部狀態列
        self.status_bar = ctk.CTkFrame(self)
        self.status_bar.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))
        self.lbl_status = ctk.CTkLabel(self.status_bar, text="", anchor="w")
        self.lbl_status.pack(fill="x", padx=8, pady=4)

        # 2. 中央對話顯示區
        self.chat_box = ctk.CTkTextbox(self, wrap="word", state="disabled")
        self.chat_box.grid(row=1, column=0, sticky="nsew", padx=8, pady=4)

        # 3. 底部輸入與發送區
        self.input_frame = ctk.CTkFrame(self)
        self.input_frame.grid(row=2, column=0, sticky="ew", padx=8, pady=(4, 8))
        self.input_frame.grid_columnconfigure(0, weight=1)

        self.entry_input = ctk.CTkEntry(
            self.input_frame, placeholder_text="請先在左側點擊「開始 / 載入角色對話」..."
        )
        self.entry_input.grid(row=0, column=0, sticky="ew", padx=(8, 6), pady=8)
        self.entry_input.bind("<Return>", lambda _e: self._handle_send_click())

        self.btn_send = ctk.CTkButton(
            self.input_frame,
            text="發送",
            width=90,
            command=self._handle_send_click,
            state="disabled"
        )
        self.btn_send.grid(row=0, column=1, padx=(0, 8), pady=8)

    def apply_fonts(self) -> None:
        font_status = make_font(-1)
        font_chat = make_font(0)
        font_input = make_font(0)

        self.lbl_status.configure(font=font_status)
        self.chat_box.configure(font=font_chat)
        self.entry_input.configure(font=font_input)
        self.btn_send.configure(font=font_input)

    def set_status(self, text: str) -> None:
        self.lbl_status.configure(text=text)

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

    def set_busy_state(self, busy: bool, has_char: bool) -> None:
        if busy:
            self.btn_send.configure(text="停止", state="normal", command=self._on_stop)
        else:
            self.btn_send.configure(
                text="發送",
                state="normal" if has_char else "disabled",
                command=self._handle_send_click
            )

    def _handle_send_click(self) -> None:
        text = self.entry_input.get().strip()
        if not text:
            return
        self.entry_input.delete(0, "end")
        self._on_send(text)