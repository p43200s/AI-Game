import threading
from typing import Callable
import customtkinter as ctk

from eng_server import (
    is_server_running,
    get_engine_status,
    get_model_status,
    ensure_llama_server_ready,
    stop_llama_server,
)
from ui_theme import make_font


class AppBottombar(ctk.CTkFrame):
    """主視窗下欄：橫跨底部，即時顯示推論引擎與模型狀態，提供非同步啟動/關閉引擎切換按鈕"""

    def __init__(
        self,
        master: ctk.CTk,
        on_engine_state_changed: Callable[[bool, str], None] | None = None,
    ) -> None:
        super().__init__(master, height=42)
        self.grid_propagate(False)

        self._on_engine_state_changed = on_engine_state_changed
        self._engine_transitioning: bool = False

        self._build_ui()
        self.apply_fonts()
        self.refresh_status()

    def _build_ui(self) -> None:
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # 狀態指示燈點
        self.lbl_indicator = ctk.CTkLabel(self, text="●", width=22, text_color="#8E9BA8")
        self.lbl_indicator.grid(row=0, column=0, padx=(10, 2), pady=4)

        # 左側即時狀態文字（get_engine_status + get_model_status）
        self.lbl_status = ctk.CTkLabel(
            self,
            text="正在讀取推論引擎狀態...",
            anchor="w",
        )
        self.lbl_status.grid(row=0, column=1, sticky="ew", padx=(2, 10), pady=4)

        # 右側手動啟動/關閉引擎按鈕
        self.btn_toggle_engine = ctk.CTkButton(
            self,
            text="啟動引擎",
            width=116,
            height=28,
            fg_color="#2E7D32",
            hover_color="#1B5E20",
            command=self._on_toggle_clicked,
        )
        self.btn_toggle_engine.grid(row=0, column=2, padx=(4, 10), pady=4)

    def apply_fonts(self) -> None:
        font_status = make_font(-1)
        font_btn = make_font(-1, bold=True)
        self.lbl_indicator.configure(font=font_btn)
        self.lbl_status.configure(font=font_status)
        self.btn_toggle_engine.configure(font=font_btn)

    def set_transient_message(self, message: str) -> None:
        """在啟動載入模型過程中顯示即時進度訊息"""
        self.lbl_indicator.configure(text_color="#F0B429")
        self.lbl_status.configure(text=message)

    def refresh_status(self) -> None:
        """從 eng_server 讀取最新引擎與模型狀態並同步更新按鈕外觀"""
        if self._engine_transitioning:
            return

        running = is_server_running()
        status_text = f"{get_engine_status()}  |  {get_model_status()}"
        self.lbl_status.configure(text=status_text)

        if running:
            self.lbl_indicator.configure(text_color="#4CAF50")
            self.btn_toggle_engine.configure(
                text="關閉引擎",
                state="normal",
                fg_color="#8B2E2E",
                hover_color="#6B2020",
            )
        else:
            self.lbl_indicator.configure(text_color="#8E9BA8")
            self.btn_toggle_engine.configure(
                text="啟動引擎",
                state="normal",
                fg_color="#2E7D32",
                hover_color="#1B5E20",
            )

    def start_engine_async(self, reason_prefix: str = "") -> None:
        """在背景執行緒啟動推論引擎並即時更新狀態列"""
        if self._engine_transitioning or is_server_running():
            self.refresh_status()
            return

        self._engine_transitioning = True
        self.btn_toggle_engine.configure(text="啟動中...", state="disabled")
        if reason_prefix:
            self.set_transient_message(reason_prefix)

        def worker() -> None:
            ok, msg = ensure_llama_server_ready(
                on_status=lambda s: self.after(
                    0,
                    lambda m=s: self.set_transient_message(f"{reason_prefix}{m}" if reason_prefix else m),
                )
            )
            self.after(0, lambda: self._on_start_finished(ok, msg))

        threading.Thread(target=worker, daemon=True).start()

    def _on_start_finished(self, ok: bool, msg: str) -> None:
        self._engine_transitioning = False
        self.refresh_status()
        if self._on_engine_state_changed:
            self._on_engine_state_changed(ok, msg)

    def stop_engine_async(self) -> None:
        """在背景執行緒關閉推論引擎並釋放記憶體"""
        if self._engine_transitioning:
            return

        self._engine_transitioning = True
        self.btn_toggle_engine.configure(text="關閉中...", state="disabled")
        self.set_transient_message("正在關閉背景推論引擎...")

        def worker() -> None:
            ok, msg = stop_llama_server()
            self.after(0, lambda: self._on_stop_finished(ok, msg))

        threading.Thread(target=worker, daemon=True).start()

    def _on_stop_finished(self, ok: bool, msg: str) -> None:
        self._engine_transitioning = False
        self.refresh_status()
        if self._on_engine_state_changed:
            self._on_engine_state_changed(ok, msg)

    def _on_toggle_clicked(self) -> None:
        if self._engine_transitioning:
            return
        if is_server_running():
            self.stop_engine_async()
        else:
            self.start_engine_async()